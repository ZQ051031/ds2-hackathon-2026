# Pilot Lens

Pilot Lens turns a question about DS2 pilot data into a short, traceable briefing. Its first audience is a resident of Murska Sobota, Slovenia, who wants to understand how particulate readings changed, not download a feed or interpret a time series. It also discovers other HTTP-pull datasets advertised by the configured provider. The offline demo includes synthetic examples inspired by the Romanian mobility and Greek precision-agriculture pilots.

## Run the offline demo

Python 3.11+ is sufficient; the CLI has no runtime dependencies. Run these from the repository root:

```sh
python -m pilot_lens --mode mock check
python -m pilot_lens --mode mock catalog
python -m pilot_lens --mode mock ask "What changed in Murska Sobota air quality?"
python -m pilot_lens --mode mock ask "What changed at the Cluj bike stations?"
```

Mock mode starts an ephemeral loopback HTTP connector inside the CLI. It performs actual HTTP requests for discovery, negotiation, transfer, EDR lookup, and authenticated data pull. It does **not** contact the DS2 sandbox or serve real pilot records. The default planner is deterministic and offline; leave the optional model settings blank to keep it that way.

## Connect the live sandbox

**Sandbox credentials have not been provided, so the live sandbox has not been tested.** Once onboarding details arrive:

1. Copy `.env.example` to `.env`. Set `DS2_MODE=live`. Fill in:

   | Setting | Value from onboarding |
   | --- | --- |
   | `DS2_MANAGEMENT_URL` | Full versioned **consumer** management base; the public DS2 example ends in `/api/mgmt/v4`. |
   | `DS2_API_KEY` | Consumer management API key for `X-Api-Key`, if required by the sandbox. Do not substitute a portal password. |
   | `DS2_PROVIDER_DSP_URL` | **Provider** DSP endpoint as seen from the consumer, including its protocol path. |
   | `DS2_PROVIDER_ID` | Provider participant identifier (for example, the provider DID). |
   | `DS2_PROTOCOL` | Default `dataspace-protocol-http:2025-1`; use the protocol assigned by onboarding. |

   Environment variables override `.env` values. The file accepts one literal `KEY=value` per line. Never commit it.

2. Run `python -m pilot_lens check` to smoke-test the first catalog page; then run `python -m pilot_lens catalog` to inspect the available datasets and offer IDs. If the email only supplies a portal username and password, ask the organizers for the consumer management API access details and provider identifiers instead of guessing.
3. Preview the offer before creating an agreement, then explicitly run the pull:

   ```sh
   python -m pilot_lens ask "What changed in Murska Sobota air quality?" --dataset "$ASSET_ID" --offer "$OFFER_ID"
   python -m pilot_lens ask "What changed in Murska Sobota air quality?" --dataset "$ASSET_ID" --offer "$OFFER_ID" --accept-offer
   ```

   Set `ASSET_ID` and `OFFER_ID` to the exact catalog values. The first command prints the advertised terms without negotiating. Check that the second command finalizes an agreement, starts an HTTP pull, and reports observations from the real provider. Only accept terms you can comply with.

   If the organizers specify a separate versioned EDR management path (the public worked example also shows v3), set `DS2_EDR_MANAGEMENT_URL` to that base on the same origin. If the returned EDR endpoint is internal to the connector network, set `DS2_PUBLIC_DATA_URL` only to the external equivalent from the organizers. The EDR authorization is sent to that destination verbatim. No redirects are followed.

### How the integration maps to the public DS2 docs

The [official DS2 Connector guide](https://ds2-eu.github.io/documentation/guides/ds2connector/) is linked via [DS2 deliverables](https://www.dataspace2.eu/deliverables) and the [IDT module docs](https://ds2-eu.github.io/documentation/modules/IDT/). The guide describes querying a provider through the consumer control plane, using the catalog's policy offer and waiting for a finalized agreement. Its “Run the Pull Transfer” section has no instructions, so the HTTP details below follow the [DS2 Minimum Viable Dataspace public request collection](https://github.com/ds2-eu/MinimumViableDataspace/tree/e6d98957a082fe40911e00dd7e767587274aace4/Requests) and its [worked pull walkthrough](https://github.com/ds2-eu/MinimumViableDataspace/blob/e6d98957a082fe40911e00dd7e767587274aace4/README.md#5-run-the-demo).

| Stage | Public management/API call | What Pilot Lens uses |
| --- | --- | --- |
| Discover | `POST /catalog/request` | Query provider via the consumer; page through the DCAT datasets, ODRL offers and distribution formats. |
| Negotiate | `POST /contractnegotiations`, `GET /contractnegotiations/{id}` | Use the advertised offer ID, target asset and terms; wait for `FINALIZED` and read `contractAgreementId`. |
| Transfer | `POST /transferprocesses`, `GET /transferprocesses/{id}` | Request `HttpData-PULL` with an `HttpProxy` destination and agreement ID; wait for `STARTED`. |
| Resolve access | `GET /edrs/{transferId}/dataaddress` | Use the known transfer ID to retrieve the EDR endpoint and authorization; no need to list unrelated EDRs. |
| Pull data | `GET` the endpoint from the EDR | Use only the EDR `Authorization` value, without adding a `Bearer` prefix. |

The first four stages are relative to the configured management base; use `X-Api-Key` only for these requests. The by-ID status routes are published in EDC's [negotiation](https://github.com/eclipse-edc/Connector/blob/main/extensions/control-plane/api/management-api/contract-negotiation-api/src/main/java/org/eclipse/edc/connector/controlplane/api/management/contractnegotiation/v4/ContractNegotiationApiV4Controller.java) and [transfer](https://github.com/eclipse-edc/Connector/blob/main/extensions/control-plane/api/management-api/transfer-process-api/src/main/java/org/eclipse/edc/connector/controlplane/api/management/transferprocess/v4/TransferProcessApiV4Controller.java) APIs. The connector handles participant identity and policy enforcement. This agent queries a configured provider; it does not assume a sandbox-wide federated catalog. The public docs do not specify the hackathon's consumer API, provider identifiers, authentication setup, or actual pilot response schemas.

### Planning and evidence

By default, the agent ranks HTTP-pull datasets by question matches in their catalog metadata. It refuses to guess when there is no match or a tie; use `--dataset` to disambiguate. Use `--offer` when multiple offers exist. The result reports source, observation count, recognized timestamps, numeric range/mean and first-vs-last values when timestamps support that comparison.

The data reader supports JSON records, common array wrappers, GeoJSON feature properties, and CSV. It does not infer timezones, align stations, convert units, forecast, or issue health or irrigation advice. A response larger than 5 MiB is rejected, and asynchronous stages have bounded polling. If pilot data needs dataset-specific query parameters or decoding, confirm its contract and schema during the live smoke test.

Optional model selection: set `DS2_LLM_URL` to an OpenAI-compatible chat-completions URL and set `DS2_LLM_MODEL` and, if needed, `DS2_LLM_API_KEY`. It receives the question and eligible catalog metadata, never the fetched observations, connector key, or EDR token. Enable it only when sending catalog metadata to that endpoint is permitted. The output must be a valid catalog ID; it cannot construct requests, accept terms, or change the connector flow.

## Tests

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The suite runs without a sandbox, model account, or internet connection after installing pytest. For the live event, use the [Friday runbook](FRIDAY_RUNBOOK.md) and the [four-minute real-data pitch](DEMO_SCRIPT.md).
