import json
from dataclasses import replace

import pytest

from ds2_agent import LLMPlanner, select_dataset, summarize
from ds2_connector import DCAT, DCT, EDC, ODRL, Connector, DS2Error, HTTPFailure, decode_json, parse_catalog
from ds2_mock import ASSETS, mock_connector
from pilot_lens import main


def test_expanded_catalog():
    assets = parse_catalog({DCAT + "dataset": [{
        "@id": "example",
        DCT + "title": [{"@value": "Air readings", "@language": "en"}],
        ODRL + "hasPolicy": [{"@id": "offer-1", ODRL + "permission": [{"action": "use"}]}],
        DCAT + "distribution": [{DCT + "format": [{"@id": EDC + "HttpData-PULL"}]}],
    }]})
    asset, = assets
    assert (asset.id, asset.title, asset.pullable) == ("example", "Air readings", True)
    assert asset.offers[0].terms["permission"] == [{"action": "use"}]


def test_offer_terms_forwarded_without_rewriting(monkeypatch):
    obligation = {"odrl:action": {"@id": "use"}, "odrl:constraint": {"odrl:rightOperand": "processing"}}
    asset, = parse_catalog({"dataset": {"@id": "example", "hasPolicy": {"@id": "accepted", "obligation": obligation},
                                       "distribution": {"format": "HttpData-PULL"}}})
    with mock_connector() as config:
        connector = Connector(config)
        sent = []

        def management(operation, path, body=None, **kwargs):
            if body:
                sent.append(body)
                return {"@id": "negotiation"}
            return {"state": "FINALIZED", "contractAgreementId": "agreement"}

        monkeypatch.setattr(connector, "_management", management)
        assert connector.negotiate(asset, asset.offers[0]) == ("negotiation", "agreement")
        assert sent[0]["policy"]["obligation"] == obligation
        assert sent[0]["policy"]["target"] == asset.id


def test_unknown_goal_does_not_negotiate():
    with mock_connector() as config:
        with pytest.raises(DS2Error, match="No matching"):
            select_dataset("monetary policy in Japan", Connector(config).catalog())


def test_live_style_pull_against_mock():
    with mock_connector() as config:
        connector = Connector(config)
        datasets = connector.catalog()
        assert len(datasets) == 3
        asset = select_dataset("How did pollution change in Murska Sobota?", datasets)
        _, agreement = connector.negotiate(asset, asset.offers[0])
        transfer = connector.transfer(asset, agreement)
        payload, media_type = connector.fetch(transfer)
        assert media_type == "application/json"
        assert decode_json(payload, "test") == {"observations": ASSETS["murska-sobota-air"][2]}


def test_wrong_management_key_is_rejected():
    with mock_connector() as config:
        with pytest.raises(HTTPFailure, match="HTTP 401"):
            Connector(replace(config, api_key="")).catalog()


def test_terminated_negotiation_stops_the_flow():
    with mock_connector(deny_negotiation=True) as config:
        connector = Connector(config)
        asset = connector.catalog()[0]
        with pytest.raises(DS2Error, match="contract negotiation: TERMINATED"):
            connector.negotiate(asset, asset.offers[0])


def test_csv_summary_uses_chronological_order():
    with mock_connector() as config:
        asset = Connector(config).catalog()[0]
    csv = (b"timestamp,pm10_ug_m3\n2026-12-03T08:00:00Z,30\n2026-12-03T07:00:00Z,10\n"
           b"2026-12-03T09:00:00Z,\n")
    briefing = "\n".join(summarize("PM10 levels?", asset, csv, "text/csv"))
    assert "PM10 (µg/m³): ranged from 10 to 30; average 20 (2/3 rows)" in briefing
    assert "latest value, 30, was higher than the first, 10" in briefing


def test_empty_observations_are_not_interpreted():
    with mock_connector() as config:
        asset = Connector(config).catalog()[0]
    assert summarize("What happened?", asset, b"[]", "application/json") == [
        "The source returned no observations. There is nothing to infer from this pull."
    ]


def test_optional_planner_only_accepts_an_advertised_dataset(monkeypatch):
    with mock_connector() as config:
        catalog = Connector(config).catalog()

    def response(content):
        def request(*args, **kwargs):
            message = json.loads(kwargs["body"]["messages"][1]["content"])
            assert message["catalog"][0].keys() == {"id", "title", "description"}
            assert message["question"] == "what about bikes?"
            return json.dumps({"choices": [{"message": {"content": content}}]}).encode(), "application/json"
        return request

    planner = LLMPlanner("https://planner.example.invalid/v1/chat/completions", "fixture")
    monkeypatch.setattr("ds2_agent.http", response("cluj-bike-stations"))
    assert planner.select("what about bikes?", catalog).id == "cluj-bike-stations"
    monkeypatch.setattr("ds2_agent.http", response("not-an-offer"))
    with pytest.raises(DS2Error, match="did not select an advertised dataset"):
        planner.select("what about bikes?", catalog)


def test_cli_mock_end_to_end(capsys, tmp_path, monkeypatch):
    monkeypatch.delenv("DS2_LLM_URL", raising=False)
    assert main(["--env-file", str(tmp_path / ".env"), "--mode", "mock",
                 "ask", "What changed in Murska Sobota air quality?"]) == 0
    output = capsys.readouterr().out
    for line in ("synthetic pilot data", "discovered 3 dataset(s)", "Selected: Murska Sobota air quality",
                 "Contract: FINALIZED", "Transfer: STARTED", "Data pull:", "PM2.5 (µg/m³): ranged from 12 to 22"):
        assert line in output


def test_live_preview_does_not_create_contract(capsys, tmp_path, monkeypatch):
    with mock_connector() as config:
        monkeypatch.setenv("DS2_MANAGEMENT_URL", config.management_url)
        monkeypatch.setenv("DS2_PROVIDER_DSP_URL", config.provider_dsp_url)
        monkeypatch.setenv("DS2_PROVIDER_ID", config.provider_id)
        monkeypatch.setenv("DS2_API_KEY", config.api_key)
        monkeypatch.setenv("DS2_PROTOCOL", config.protocol)
        assert main(["--env-file", str(tmp_path / ".env"), "--mode", "live", "ask", "bike",
                     "--dataset", "cluj-bike-stations"]) == 0
    output = capsys.readouterr().out
    assert "Preview only" in output and "Advertised terms" in output
    assert "Contract:" not in output and "Data pull:" not in output
