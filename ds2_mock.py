from __future__ import annotations

import json
import secrets
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from typing import Iterator
from urllib.parse import unquote, urlsplit
from uuid import uuid4

from ds2_connector import MANAGEMENT_CONTEXT, PULL, ConnectorConfig, Document

BASE = "/api/mgmt/v4"
EXAMPLE_ROWS = [
    {"timestamp": f"2026-12-03T{hour:02}:00:00+01:00", "pm25_ug_m3": pm25, "pm10_ug_m3": pm10}
    for hour, pm25, pm10 in [(7, 12, 18), (8, 16, 24), (9, 22, 30), (10, 18, 27)]
]
ASSETS = {
    "murska-sobota-air": (
        "Murska Sobota air quality", "Slovenia · hourly PM2.5 and PM10 particulate readings", EXAMPLE_ROWS,
    ),
    "cluj-bike-stations": (
        "Cluj-Napoca bike stations", "Romania · bicycle availability snapshots at an example station",
        [{"timestamp": "2026-12-03T09:00:00+02:00", "available_bikes": 8},
         {"timestamp": "2026-12-03T10:00:00+02:00", "available_bikes": 5}],
    ),
    "greece-soil-moisture": (
        "Greek farm soil moisture", "Precision agriculture · soil moisture observations for irrigation planning",
        [{"timestamp": "2026-12-03T09:00:00+02:00", "moisture_pct": 27},
         {"timestamp": "2026-12-03T10:00:00+02:00", "moisture_pct": 25}],
    ),
}


@contextmanager
def mock_connector(*, deny_negotiation: bool = False) -> Iterator[ConnectorConfig]:
    api_key = secrets.token_urlsafe()
    provider_id = "did:web:provider.example.invalid:pilot"
    transfers: dict[str, Document] = {}
    negotiations: dict[str, Document] = {}
    agreement_assets: dict[str, str] = {}
    tokens: dict[str, str] = {}
    provider_url = "https://provider.example.invalid/api/dsp/2025-1"
    protocol = "dataspace-protocol-http:2025-1"
    offer_ids = {f"mock-offer:{asset}": asset for asset in ASSETS}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def reply(self, status: int, payload: Document | list) -> None:
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def management_auth(self) -> bool:
            if self.headers.get("X-Api-Key") == api_key:
                return True
            self.reply(401, {"error": "bad management key"})
            return False

        def do_POST(self):
            path = urlsplit(self.path).path
            if not self.management_auth():
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 100_000:
                    raise ValueError
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise ValueError
            except (ValueError, UnicodeError):
                return self.reply(400, {"error": "expected a bounded JSON object"})
            if (body.get("@context") != [MANAGEMENT_CONTEXT]
                    or body.get("protocol") != protocol or body.get("counterPartyAddress") != provider_url):
                return self.reply(400, {"error": "bad context, protocol, or provider address"})
            if path == BASE + "/catalog/request":
                if body.get("@type") != "CatalogRequest" or body.get("counterPartyId") != provider_id:
                    return self.reply(400, {"error": "bad catalog request"})
                page = body.get("querySpec")
                if not isinstance(page, dict):
                    return self.reply(400, {"error": "missing query spec"})
                limit, offset = page.get("limit"), page.get("offset")
                if type(limit) is not int or type(offset) is not int or limit < 1 or offset < 0:
                    return self.reply(400, {"error": "bad pagination"})
                dataset = [
                    {"@id": asset, "@type": "dcat:Dataset", "name": title, "description": description,
                     "odrl:hasPolicy": {"@id": f"mock-offer:{asset}", "@type": "odrl:Offer",
                                        "odrl:permission": [], "odrl:prohibition": [], "odrl:obligation": []},
                     "dcat:distribution": {"dct:format": {"@id": PULL}}}
                    for asset, (title, description, _) in list(ASSETS.items())[offset:offset + limit]
                ]
                return self.reply(200, {"@id": "mock-catalog", "@type": "dcat:Catalog", "dcat:dataset": dataset})
            if path == BASE + "/contractnegotiations":
                policy = body.get("policy")
                if (body.get("@type") != "ContractRequest" or body.get("counterPartyId") != provider_id
                        or not isinstance(policy, dict) or policy.get("@type") != "Offer"
                        or policy.get("assigner") != provider_id or body.get("callbackAddresses") != []
                        or any(policy.get(key) != [] for key in ("permission", "prohibition", "obligation"))):
                    return self.reply(400, {"error": "bad negotiation request"})
                asset = offer_ids.get(policy.get("@id"))
                if asset is None or asset != policy.get("target"):
                    return self.reply(400, {"error": "policy does not match asset"})
                operation, agreement = str(uuid4()), str(uuid4())
                negotiations[operation] = {"@id": operation, "state": "REQUESTED", "assetId": asset,
                                           "pendingAgreement": agreement}
                return self.reply(200, {"@id": operation})
            if path == BASE + "/transferprocesses":
                asset = agreement_assets.get(body.get("contractId"))
                if (body.get("@type") != "TransferRequest" or asset is None or asset != body.get("assetId")
                        or body.get("connectorId") != provider_id or body.get("transferType") != PULL
                        or body.get("dataDestination") != {"@type": "DataAddress", "type": "HttpProxy"}):
                    return self.reply(400, {"error": "bad agreement or transfer request"})
                operation = str(uuid4())
                transfers[operation] = {"@id": operation, "state": "REQUESTED", "assetId": asset, "edrReads": 0}
                return self.reply(200, {"@id": operation})
            return self.reply(404, {"error": "not found"})

        def do_GET(self):
            path = unquote(urlsplit(self.path).path)
            if path == "/api/public":
                asset = tokens.get(self.headers.get("Authorization"))
                if asset is None or self.headers.get("X-Api-Key") is not None:
                    return self.reply(401, {"error": "expected only the data-plane token"})
                return self.reply(200, {"observations": ASSETS[asset][2]})
            if not self.management_auth():
                return
            if not path.startswith(BASE + "/"):
                return self.reply(404, {"error": "not found"})
            route = path[len(BASE) + 1:].split("/")
            if len(route) == 2:
                collection, operation = route
                if collection == "contractnegotiations" and operation in negotiations:
                    meta = negotiations[operation]
                    if meta["state"] == "REQUESTED":
                        meta["state"] = "TERMINATED" if deny_negotiation else "FINALIZED"
                        if not deny_negotiation:
                            agreement = meta["pendingAgreement"]
                            agreement_assets[agreement] = meta["assetId"]
                            meta["contractAgreementId"] = agreement
                        return self.reply(200, {"@id": operation, "state": "REQUESTED"})
                    return self.reply(200, {k: v for k, v in meta.items() if k != "pendingAgreement"})
                if collection == "transferprocesses" and operation in transfers:
                    meta = transfers[operation]
                    state = meta["state"]
                    meta["state"] = "STARTED"
                    return self.reply(200, {"@id": operation, "state": state})
            if len(route) == 3 and route[0] == "edrs" and route[2] == "dataaddress":
                meta = transfers.get(route[1])
                if meta and meta["state"] == "STARTED":
                    meta["edrReads"] += 1
                    if meta["edrReads"] > 1:
                        token = secrets.token_urlsafe()
                        tokens[token] = meta["assetId"]
                        return self.reply(200, {"endpoint": origin + "/api/public", "authorization": token})
            return self.reply(404, {"error": "not found"})

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        origin = f"http://127.0.0.1:{server.server_port}"
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        worker.start()
        try:
            yield ConnectorConfig(origin + BASE, provider_url, provider_id, api_key=api_key, poll_interval=0.02)
        finally:
            server.shutdown()
            worker.join()
