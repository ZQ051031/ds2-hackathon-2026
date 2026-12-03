from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

EDC = "https://w3id.org/edc/v0.0.1/ns/"
MANAGEMENT_CONTEXT = "https://w3id.org/edc/connector/management/v2"
DCAT = "http://www.w3.org/ns/dcat#"
DCT = "http://purl.org/dc/terms/"
ODRL = "http://www.w3.org/ns/odrl/2/"
PULL = "HttpData-PULL"
PAGE_SIZE = 50
MAX_RESPONSE = 5 * 1024 * 1024
Document = dict[str, Any]


class DS2Error(Exception):
    pass


class HTTPFailure(DS2Error):
    def __init__(self, operation: str, status: int):
        super().__init__(f"{operation}: HTTP {status}")
        self.status = status


def settings_file(path: Path) -> dict[str, str]:
    settings = {}
    if path.exists():
        for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            key, separator, value = line.partition("=")
            key, value = key.strip(), value.strip()
            if not separator or not key.isidentifier():
                raise DS2Error(f"Invalid .env assignment on line {number}")
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                value = value[1:-1]
            settings[key] = value
    return settings


def validate_url(url: str, label: str, *, https: bool = True, base: bool = False) -> None:
    try:
        parts = urlsplit(url)
        _ = parts.port
    except ValueError:
        raise DS2Error(f"{label}: invalid URL") from None
    if (not parts.hostname or parts.scheme not in {"http", "https"}
            or parts.username is not None or parts.password is not None or parts.fragment
            or (base and parts.query)):
        raise DS2Error(f"{label}: expected an HTTP(S) URL without embedded credentials")
    if https and parts.scheme != "https" and parts.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise DS2Error(f"{label}: use HTTPS except for a loopback endpoint")


@dataclass(frozen=True)
class ConnectorConfig:
    management_url: str
    provider_dsp_url: str
    provider_id: str
    api_key: str = field(default="", repr=False)
    protocol: str = "dataspace-protocol-http:2025-1"
    edr_management_url: str = ""
    public_data_url: str = ""
    poll_timeout: float = 30.0
    poll_interval: float = 0.5
    max_pages: int = 20

    def __post_init__(self) -> None:
        validate_url(self.management_url, "DS2_MANAGEMENT_URL", base=True)
        # DSP calls originate within the connector, where private HTTP services are valid.
        validate_url(self.provider_dsp_url, "DS2_PROVIDER_DSP_URL", https=False)
        if not self.provider_id or not self.protocol:
            raise DS2Error("Provider ID and protocol must be set")
        if self.edr_management_url:
            validate_url(self.edr_management_url, "DS2_EDR_MANAGEMENT_URL", base=True)
            mgmt, edr = map(urlsplit, (self.management_url, self.edr_management_url))
            if (mgmt.scheme, mgmt.netloc) != (edr.scheme, edr.netloc):
                raise DS2Error("The EDR management base must use the same origin as the management base")
        if self.public_data_url:
            validate_url(self.public_data_url, "DS2_PUBLIC_DATA_URL")
        if (not math.isfinite(self.poll_timeout) or self.poll_timeout <= 0
                or not math.isfinite(self.poll_interval) or self.poll_interval <= 0 or self.max_pages <= 0):
            raise DS2Error("Polling settings and catalog page limit must be positive")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def http(
    operation: str, url: str, *, method: str = "GET", body: Document | None = None,
    headers: dict[str, str] | None = None, timeout: float = 10.0,
) -> tuple[bytes, str]:
    request_headers = dict(headers or {})
    if body is not None:
        request_headers["Content-Type"] = "application/json"
    try:
        request = Request(url, None if body is None else json.dumps(body).encode(),
                          request_headers, method=method)
        with build_opener(NoRedirect).open(request, timeout=timeout) as response:
            data = response.read(MAX_RESPONSE + 1)
            if len(data) > MAX_RESPONSE:
                raise DS2Error(f"{operation}: response exceeds the {MAX_RESPONSE} byte limit")
            return data, response.headers.get_content_type()
    except HTTPError as error:
        error.close()
        raise HTTPFailure(operation, error.code) from None
    except (URLError, OSError, ValueError):
        raise DS2Error(f"{operation}: request failed; check the endpoint and connectivity") from None


def decode_json(data: bytes, operation: str) -> Any:
    try:
        return json.loads(data)
    except (ValueError, UnicodeError):
        raise DS2Error(f"{operation}: expected JSON") from None


def nodes(value: Any) -> list[Any]:
    return value if isinstance(value, list) else ([] if value is None else [value])


def prop(document: Document, name: str, *aliases: str) -> Any:
    for key in (name, *aliases, "edc:" + name, EDC + name):
        if key in document:
            return document[key]
    return None


def scalar(value: Any) -> str:
    for item in nodes(value):
        if isinstance(item, dict):
            item = item.get("@value", item.get("@id"))
        if isinstance(item, str) and item.strip():
            return item
    return ""


def required(document: Document, name: str, operation: str) -> str:
    value = scalar(prop(document, name))
    if not value:
        raise DS2Error(f"{operation}: response is missing {name}")
    return value


@dataclass(frozen=True)
class Offer:
    id: str
    terms: Document


@dataclass(frozen=True)
class Dataset:
    id: str
    title: str
    description: str
    offers: tuple[Offer, ...]
    formats: frozenset[str]

    @property
    def pullable(self) -> bool:
        return PULL in self.formats and bool(self.offers)


def parse_catalog(document: Document) -> list[Dataset]:
    datasets = []
    for row in nodes(prop(document, "dataset", "dcat:dataset", DCAT + "dataset")):
        if not isinstance(row, dict):
            raise DS2Error("catalog: malformed dataset")
        asset = required(row, "@id", "catalog dataset")
        offers = []
        for policy in nodes(prop(row, "hasPolicy", "odrl:hasPolicy", ODRL + "hasPolicy")):
            if isinstance(policy, dict) and scalar(policy.get("@id")):
                offers.append(Offer(scalar(policy["@id"]), {
                    name: prop(policy, name, "odrl:" + name, ODRL + name)
                    for name in ("permission", "prohibition", "obligation")
                }))
        formats = frozenset(
            scalar(prop(item, "format", "dct:format", DCT + "format")).removeprefix(EDC)
            for item in nodes(prop(row, "distribution", "dcat:distribution", DCAT + "distribution"))
            if isinstance(item, dict)
        )
        title = scalar(prop(row, "title", "dct:title", DCT + "title")) or scalar(prop(row, "name")) or asset
        description = scalar(prop(row, "description", "dct:description", DCT + "description"))
        datasets.append(Dataset(asset, title, description, tuple(offers), formats))
    return datasets


class Connector:
    def __init__(self, config: ConnectorConfig):
        self.config = config

    def _management(
        self, operation: str, path: str, body: Document | None = None, *,
        base: str = "", timeout: float = 10.0,
    ) -> Document:
        key = self.config.api_key
        data, _ = http(operation, (base or self.config.management_url).rstrip("/") + path,
                       method="POST" if body is not None else "GET", body=body,
                       headers={"Accept": "application/json, application/ld+json",
                                **({"X-Api-Key": key} if key else {})}, timeout=timeout)
        result = decode_json(data, operation)
        if isinstance(result, list) and len(result) == 1:
            result = result[0]
        if not isinstance(result, dict):
            raise DS2Error(f"{operation}: expected a JSON-LD object")
        return result

    def _provider(self, kind: str) -> Document:
        config = self.config
        return {"@context": [MANAGEMENT_CONTEXT], "@type": kind,
                "counterPartyAddress": config.provider_dsp_url, "counterPartyId": config.provider_id,
                "protocol": config.protocol}

    def catalog(self, *, first_page_only: bool = False) -> list[Dataset]:
        datasets: dict[str, Dataset] = {}
        for page in range(1 if first_page_only else self.config.max_pages):
            result = self._management("catalog request", "/catalog/request", {
                **self._provider("CatalogRequest"),
                "querySpec": {"offset": PAGE_SIZE * page, "limit": PAGE_SIZE},
            })
            entries = parse_catalog(result)
            for entry in entries:
                datasets.setdefault(entry.id, entry)
            if first_page_only or len(entries) < PAGE_SIZE:
                return list(datasets.values())
        raise DS2Error("Catalog page limit reached; increase DS2_MAX_PAGES")

    def _poll(
        self, operation: str, request: Callable[[float], Document | None],
        accept: Callable[[Document], bool],
    ) -> Document:
        deadline = time.monotonic() + self.config.poll_timeout
        while (remaining := deadline - time.monotonic()) > 0:
            result = request(min(10.0, remaining))
            if result is not None and accept(result):
                return result
            time.sleep(max(0, min(self.config.poll_interval, deadline - time.monotonic())))
        raise DS2Error(f"{operation}: timed out after {self.config.poll_timeout:g}s")

    def _await_state(self, operation: str, collection: str, process: str, states: set[str]) -> Document:
        def accept(result: Document) -> bool:
            state = required(result, "state", operation)
            if state in {"TERMINATED", "DEPROVISIONED", "SUSPENDED"}:
                raise DS2Error(f"{operation}: {state} (check connector logs and offer requirements)")
            return state in states

        path = f"/{collection}/{quote(process, safe='')}"
        return self._poll(operation, lambda timeout: self._management(operation, path, timeout=timeout), accept)

    def negotiate(self, dataset: Dataset, offer: Offer) -> tuple[str, str]:
        if not dataset.pullable or offer not in dataset.offers:
            raise DS2Error("Negotiation requires an advertised pull offer for the selected dataset")
        response = self._management("initiate negotiation", "/contractnegotiations", {
            **self._provider("ContractRequest"),
            "policy": {
                "@context": {"odrl": ODRL},
                "@type": "Offer", "@id": offer.id, "target": dataset.id,
                "assigner": self.config.provider_id,
                **{name: terms if terms is not None else [] for name, terms in offer.terms.items()},
            },
            "callbackAddresses": [],
        })
        negotiation = required(response, "@id", "initiate negotiation")
        finalized = self._await_state("contract negotiation", "contractnegotiations", negotiation, {"FINALIZED"})
        return negotiation, required(finalized, "contractAgreementId", "contract negotiation")

    def transfer(self, dataset: Dataset, agreement: str) -> str:
        provider = self._provider("TransferRequest")
        provider["connectorId"] = provider.pop("counterPartyId")
        response = self._management("initiate transfer", "/transferprocesses", {
            **provider, "assetId": dataset.id, "contractId": agreement,
            "dataDestination": {"@type": "DataAddress", "type": "HttpProxy"},
            "transferType": PULL,
        })
        transfer = required(response, "@id", "initiate transfer")
        self._await_state("data transfer", "transferprocesses", transfer, {"STARTED"})
        return transfer

    def fetch(self, transfer: str) -> tuple[bytes, str]:
        path = f"/edrs/{quote(transfer, safe='')}/dataaddress"

        def get_address(timeout: float) -> Document | None:
            try:
                return self._management("fetch EDR", path, base=self.config.edr_management_url, timeout=timeout)
            except HTTPFailure as error:
                if error.status == 404:
                    return None
                raise

        address = self._poll("fetch EDR", get_address, lambda result: True)
        endpoint = self.config.public_data_url or required(address, "endpoint", "fetch EDR")
        validate_url(endpoint, "Data plane endpoint")
        authorization = required(address, "authorization", "fetch EDR")
        return http("pull data", endpoint, headers={
            "Accept": "application/json, text/csv", "Authorization": authorization,
        })
