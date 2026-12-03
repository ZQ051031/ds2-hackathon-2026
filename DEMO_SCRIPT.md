# Pilot Lens — four-minute live demo

**Before the timer:** Open a terminal in the repo root with Python 3.11+. Keep optional model settings blank. Rehearse the mock commands once. The fixture readings are synthetic; do not describe them as live pilot measurements. If the sandbox has since been verified, run the live variant in the presenter notes instead and quote only the values actually returned.

### 0:00–0:45 — The problem

“If I live in Murska Sobota, I don’t want to learn the structure of a particulate sensor feed before I can ask a basic question: how did the readings change? The readings are useful, but getting from a data offer to an understandable answer takes work. I built Pilot Lens to take that work off the resident’s hands. They ask in ordinary language and get a short briefing that says what it looked at, what changed, and what the readings cannot tell us.”

### 0:45–1:25 — Discover the data

```sh
python -m pilot_lens --mode mock catalog
```

“This is an offline rehearsal with synthetic datasets inspired by the DS2 pilots. The command makes a real HTTP request to a local connector replica. The catalog separates an asset from its offer and tells me whether it supports HTTP pull. Here are Murska Sobota air quality, Cluj bike stations, and Greek farm soil moisture. The same client can target the sandbox by changing its configuration. It doesn’t guess where to find raw pilot data.”

### 1:25–2:35 — Ask the agent

```sh
python -m pilot_lens --mode mock ask "What changed in Murska Sobota air quality?"
```

“Watch the trace. It chooses the air quality asset and its advertised offer. Then it waits for the connector to finalize an agreement. Only after the transfer starts does it obtain the endpoint data reference and use the scoped authorization to pull the data. We see the negotiation, agreement, and transfer IDs, but not the credentials.

“In this fixture, there are four observations. PM2.5 ranged from 12 to 22 micrograms per cubic meter. The last value, 18, is higher than the first, 12, but below the peak. The report shows the timestamps and how many rows support each measurement. It does not claim that the air is safe or that the readings predict tomorrow.”

### 2:35–3:20 — Show that the question changes the route

```sh
python -m pilot_lens --mode mock ask "What changed at the Cluj bike stations?"
```

“I didn’t change the connector or write another query. A different question selects a different offer. In this fixture the recorded count falls from eight available bikes to five. That’s a useful description of two observations, not a guarantee about the next bike. If catalog metadata is ambiguous, Pilot Lens asks me to choose an asset; it doesn’t quietly use a random source.”

### 3:20–4:00 — Close on trust and usefulness

“The useful part isn’t hiding the dataspace. It’s making the steps visible without making the resident learn them. Pilot Lens uses the catalog, the offer, the agreement, and a scoped data pull. In live mode I can preview the offer before authorizing negotiation. The briefing stays tied to the records that actually came back. The same pattern can help a resident, a commuter, or a farm manager ask a simple question and understand what the data says—without overclaiming what it means.”

**Presenter notes:** Once the sandbox is configured and tested, show `python -m pilot_lens check` and run the README's preview and accepted pull commands using a verified real dataset. If credentials, offer permissions, or the feed are unavailable, use the clearly labeled mock demo. No video is required to use this script.
