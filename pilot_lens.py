from __future__ import annotations

import argparse
import json
import os
import sys
from contextlib import nullcontext
from pathlib import Path

from ds2_agent import LLMPlanner, select_dataset, summarize
from ds2_connector import Connector, ConnectorConfig, DS2Error, Dataset, Offer, settings_file
from ds2_mock import mock_connector


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description="Pilot Lens: turn DS2 pilot data into a plain-language briefing")
    cli.add_argument("--mode", choices=("mock", "live"), help="override DS2_MODE")
    cli.add_argument("--env-file", type=Path, default=Path(".env"), help="load settings from this file")
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="verify that the connector can retrieve a catalog page")
    commands.add_parser("catalog", help="list all discovered datasets and their offer IDs")
    ask = commands.add_parser("ask", help="choose a dataset and explain its observations")
    ask.add_argument("question", help="natural-language question")
    ask.add_argument("--dataset", help="override dataset selection with an exact asset ID")
    ask.add_argument("--offer", help="choose an exact offer ID when the dataset has several")
    ask.add_argument("--accept-offer", action="store_true", help="allow live negotiation and subsequent data pull")
    return cli


def live_config(env: dict[str, str]) -> ConnectorConfig:
    keys = ("DS2_MANAGEMENT_URL", "DS2_PROVIDER_DSP_URL", "DS2_PROVIDER_ID")
    missing = [key for key in keys if not env.get(key)]
    if missing:
        raise DS2Error("Missing live settings: " + ", ".join(missing) + "; start with .env.example")
    try:
        poll_timeout = float(env.get("DS2_POLL_TIMEOUT") or "30")
        max_pages = int(env.get("DS2_MAX_PAGES") or "20")
    except ValueError:
        raise DS2Error("DS2_POLL_TIMEOUT must be numeric and DS2_MAX_PAGES must be an integer") from None
    return ConnectorConfig(*(env[key] for key in keys), api_key=env.get("DS2_API_KEY", ""),
                           protocol=env.get("DS2_PROTOCOL") or "dataspace-protocol-http:2025-1",
                           edr_management_url=env.get("DS2_EDR_MANAGEMENT_URL", ""),
                           public_data_url=env.get("DS2_PUBLIC_DATA_URL", ""),
                           poll_timeout=poll_timeout, max_pages=max_pages)


def choose(args: argparse.Namespace, env: dict[str, str], datasets: list[Dataset]) -> tuple[Dataset, Offer]:
    if args.dataset is not None:
        dataset = next((entry for entry in datasets if entry.id == args.dataset), None)
        if dataset is None:
            raise DS2Error("Asset ID not found in the provider catalog")
    elif env.get("DS2_LLM_URL"):
        planner = LLMPlanner(env["DS2_LLM_URL"], env.get("DS2_LLM_MODEL", ""), env.get("DS2_LLM_API_KEY", ""))
        dataset = planner.select(args.question, datasets)
    else:
        dataset = select_dataset(args.question, datasets)
    if not dataset.pullable:
        raise DS2Error("The selected dataset does not advertise an HTTP pull offer")
    if args.offer is not None:
        offer = next((offer for offer in dataset.offers if offer.id == args.offer), None)
        if offer is None:
            raise DS2Error("Offer ID not found on the selected dataset")
    elif len(dataset.offers) != 1:
        raise DS2Error("This dataset has multiple offers; pass --offer with one of: "
                       + ", ".join(offer.id for offer in dataset.offers))
    else:
        offer = dataset.offers[0]
    return dataset, offer


def run(args: argparse.Namespace, env: dict[str, str]) -> None:
    mode = args.mode or env.get("DS2_MODE", "mock")
    if mode not in {"mock", "live"}:
        raise DS2Error("DS2_MODE must be 'mock' or 'live'")
    if args.command == "ask" and not args.question.strip():
        raise DS2Error("Enter a non-empty question")
    context = mock_connector() if mode == "mock" else nullcontext(live_config(env))
    with context as config:
        connector = Connector(config)
        print("Mode: mock — synthetic pilot data" if mode == "mock" else "Mode: live — configured DS2 connector")
        datasets = connector.catalog(first_page_only=args.command == "check")
        if args.command == "check":
            print(f"Catalog request OK: {len(datasets)} dataset(s) on the first page.")
            if not datasets:
                print("No visible datasets; confirm the provider and your catalog access.")
            return
        print(f"Catalog: discovered {len(datasets)} dataset(s).")
        if args.command == "catalog":
            for dataset in datasets:
                offers = ", ".join(offer.id for offer in dataset.offers) or "none"
                print(f"- {dataset.id} | {dataset.title} | {dataset.description}\n"
                      f"  HTTP pull: {'yes' if dataset.pullable else 'no'}; offers: {offers}")
            return
        dataset, offer = choose(args, env, datasets)
        print(f"Selected: {dataset.title} [{dataset.id}]")
        print(f"Offer: {offer.id}")
        if mode == "live" and not args.accept_offer:
            print("Advertised terms:", json.dumps(offer.terms, ensure_ascii=False, sort_keys=True))
            print("Preview only. Review the terms, then use --dataset, --offer and --accept-offer to proceed.")
            return
        negotiation, agreement = connector.negotiate(dataset, offer)
        print(f"Contract: FINALIZED (negotiation {negotiation}; agreement {agreement})")
        transfer = connector.transfer(dataset, agreement)
        print(f"Transfer: STARTED ({transfer}); requesting data using the EDR")
        payload, content_type = connector.fetch(transfer)
        print(f"Data pull: {len(payload)} bytes received ({content_type}).")
        print()
        for line in summarize(args.question, dataset, payload, content_type):
            print(line)


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        run(args, {**settings_file(args.env_file), **os.environ})
    except (DS2Error, OSError, UnicodeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
