# DS2 Friday runbook — 4 December 2026

**Event:** Friday, 4 December, 10:00–18:30 CET (**4 Dec 17:00 to 5 Dec 01:30 CST, UTC+8**). The [official hackathon page](https://www.dataspace2.eu/ds2hackathon) gives the event hours and a **four-minute demo slot in front of the jury**. It does not identify a separate submission deadline, submission portal, video file format, or upload/deployment procedure. Confirm those with the organizers; do not assume the event end is the submission cutoff.

**Score:** The page says “Usefulness for the DS2 use cases: 40,” “Demo (the video): 40,” and “Technical quality: 20.” It lists up to **15 extra** for use of DS2: **5 for the chart uploaded to the Marketplace**, and **10 more if the agent works once deployed**. Explaining two pilots side by side is part of the jury plan below; the public page does **not** publish a separate two-pilot bonus or its point value. Prioritize the real-data explanation and demo over optional deployment if time is short.

The page lists Greece (crop yield, irrigation, soil sensors), Slovenia (air quality and traffic in Murska Sobota), and Romania (public transport, parking, and bike stations in Cluj-Napoca). The steps below use Slovenia and Romania, subject to available offers.

**Stop before step 1 until sandbox access arrives.** The public docs do not give the sandbox’s exact address, login method, or pilot data formats. Small configuration or schema adjustments may be needed after the first smoke test. The commands are for the participant to run later; they have not been run against the sandbox.

## Ordered steps once access arrives

### 1. Fill the configuration — Technical quality (20)

From the repository root, create a private `.env` if absent and edit it locally:

```sh
test -f .env || (umask 077; cp .env.example .env)
${EDITOR:-vi} .env
```

Set `DS2_MODE=live`, the full consumer `DS2_MANAGEMENT_URL`, `DS2_PROVIDER_DSP_URL`, `DS2_PROVIDER_ID`, and `DS2_API_KEY` if organizers confirm management API key auth. Follow the [README](README.md#connect-the-live-sandbox) for protocol, EDR, and data endpoint settings if required. A portal password is not a management API key. If onboarding supplies only a portal login, ask the organizers how to access the consumer API and which provider endpoints/IDs to use. Process environment variables override the file; run from a shell without conflicting overrides. Do not commit or record the configuration.

### 2. Check the live catalog and select two assets — Technical quality (20), Usefulness (40)

```sh
python -m pilot_lens check
python -m pilot_lens catalog
```

Verify the banner says `Mode: live`, then look for `Catalog request OK` and eligible HTTP pull offers. The check only covers the first catalog page; it does not prove data access. If both pilots are in the same provider catalog, use `.env` for both. If they are served by different providers, prepare a second private config **outside the repository** using the same template and the organizers’ second-provider details:

```sh
SI_CONFIG=.env
RO_CONFIG=.env
# For a separate Romanian provider, set RO_CONFIG to the path of its private config.
python -m pilot_lens --env-file "$RO_CONFIG" check
python -m pilot_lens --env-file "$RO_CONFIG" catalog

SI_QUESTION='How did the air readings change in Murska Sobota?'
RO_QUESTION='How did bike availability change in Cluj-Napoca?'
read -r -p 'Slovenia asset ID: ' SI_ASSET_ID
read -r -p 'Slovenia offer ID: ' SI_OFFER_ID
read -r -p 'Romania asset ID: ' RO_ASSET_ID
read -r -p 'Romania offer ID: ' RO_OFFER_ID
```

Use an interactive Bash shell for the `read` commands. Enter the exact asset and offer IDs from each catalog and adjust the questions to what the selected feeds measure.

### 3. Preview the real offer before accepting — Technical quality (20)

```sh
python -m pilot_lens --env-file "$SI_CONFIG" ask "$SI_QUESTION" --dataset "$SI_ASSET_ID" --offer "$SI_OFFER_ID"
```

Check the exact selected asset, offer ID, advertised terms, and `Preview only`. Do not pass `--accept-offer` at this stage. Confirm the terms permit the intended use and recording; if they do not, choose an eligible offer or omit that material.

### 4. Accept the real offer, then verify the second pilot — Usefulness (40), Technical quality (20), Demo (40)

```sh
python -m pilot_lens --env-file "$SI_CONFIG" ask "$SI_QUESTION" --dataset "$SI_ASSET_ID" --offer "$SI_OFFER_ID" --accept-offer

python -m pilot_lens --env-file "$RO_CONFIG" ask "$RO_QUESTION" --dataset "$RO_ASSET_ID" --offer "$RO_OFFER_ID"
# Review the Romanian offer and proceed only if you can comply with its terms.
python -m pilot_lens --env-file "$RO_CONFIG" ask "$RO_QUESTION" --dataset "$RO_ASSET_ID" --offer "$RO_OFFER_ID" --accept-offer
```

Look for `Contract: FINALIZED`, `Transfer: STARTED`, and `Data pull:` followed by a usable briefing. If negotiation fails or the payload cannot be summarized, confirm permissions, endpoint, and format with the organizers before changing anything. Note the source, metric, unit, time window, and number of usable observations per pilot. Prepare two plain-language takeaways side by side. Compare what each feed tells its audience; don’t combine incompatible values or compare two stations as if they were one.

### 5. Upload a chart to the Marketplace — Optional +5

**Manual, organizer-dependent.** This repository does not include a deployment chart or upload tool. The public event page does not specify the required package, upload URL or permissions. Confirm the expected chart format and access, package the agent without credentials using the organizer’s template, then upload via the organizer-provided Marketplace workflow. Save the listing/version or confirmation as evidence. The [public IDT docs](https://ds2-eu.github.io/documentation/modules/IDT/#description) describe the general module-descriptor/Helm workflow; they are not sandbox deployment instructions. Skip this bonus if the needed template, permissions, or time are unavailable.

### 6. Deploy and show that it works — Optional +10

**Manual, organizer-dependent.** Deploy the uploaded package to the organizer-assigned runtime, using its secret/config mechanism for live connector settings. The event page does not identify the target runtime, verification criteria beyond “works once deployed,” or a deployment command. Once deployed, verify from inside the running workload, not from the local checkout. If a shell is available in that runtime, use the same CLI with runtime-provided values and the already reviewed asset and offer:

```sh
python -m pilot_lens --mode live check
python -m pilot_lens --mode live ask "$SI_QUESTION" --dataset "$SI_ASSET_ID" --offer "$SI_OFFER_ID" --accept-offer
```

If the assigned runtime has no shell, use the organizer-provided mechanism to invoke the same operations. Save permitted evidence of successful live data access from the deployed version. A successful chart upload or a running container alone does not demonstrate that the agent works.

### 7. Record the demo and rehearse the jury slot — Demo (40), Usefulness (40)

**Manual.** Follow the timed [demo script](DEMO_SCRIPT.md). Show the real connector trace and the side-by-side findings; show only outcomes verified in steps 4–6. Record the screen and narration yourself after confirming the organizer’s format, access, and video rules. Hide credentials and restricted output. If a live request stalls during the pitch, switch to a permitted, clearly labeled capture from the verified live run. If live access never works, label any mock as synthetic; do not claim a live result.

### 8. Submit and verify receipt — All scored categories

**Manual.** Use only the channel and deadline confirmed by the organizers; the public page does not give a submission URL or upload command. Prepare the repository URL, demo video, and any required entry details. Include a Marketplace listing and deployed-run evidence only if verified and requested. Confirm that the video link is accessible to the jury, submit once, and save the receipt or confirmation.
