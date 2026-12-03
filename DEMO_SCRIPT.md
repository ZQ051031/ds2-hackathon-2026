# Pilot Lens — four-minute real-data jury demo

**Before the timer — live data required.** Follow the [Friday runbook](FRIDAY_RUNBOOK.md) to verify both offers, confirm their terms allow recording the evidence, and pull real records from both pilots. The examples below are the Slovenia air-quality and Romania bike-station pilots. If the live catalog offers other metrics, change the question and narration to match. Prepare two terminal panes and a side-by-side slide, and check that no credentials or restricted data are visible. Fill bracketed text only from verified results; these are cues, not sample numbers.

### 0:00–0:45 — Start with two questions

**On screen:** Title and two audience questions: “How did the air readings change in Murska Sobota?” and “How did bike availability change in Cluj-Napoca?”

**Say:** “A resident and a cyclist shouldn’t need to decipher sensor feeds to find out what changed. I built Pilot Lens to take a plain-language question, find a DS2 data offer and explain the observations it actually retrieved. I’ll use the same workflow for two pilots and show what each answer can and can’t tell us.”

### 0:45–1:25 — Discover the source and preview the offer

**On screen — live sandbox required:** Show the discovered Slovenia and Romania catalog entries. Run the Slovenia preview below; point to the asset, its offer, and `Preview only`. Terms should already have been reviewed for both offers during rehearsal.

```sh
python -m pilot_lens --env-file "$SI_CONFIG" ask "$SI_QUESTION" --dataset "$SI_ASSET_ID" --offer "$SI_OFFER_ID"
```

**Say:** “I’ve pinned an asset and offer from the live catalog for each question. This step shows the provider’s terms and stops without creating an agreement. Only an explicit acceptance lets the agent go on to pull the data.”

### 1:25–2:35 — Accept and explain the Slovenia reading

**On screen — live data required:** Run the accepted Slovenia pull. Point to `FINALIZED`, `STARTED`, and `Data pull`, then to the source, timestamp window and briefing. If the request stalls, switch to a permitted capture from rehearsal and label it as previously retrieved real data.

```sh
python -m pilot_lens --env-file "$SI_CONFIG" ask "$SI_QUESTION" --dataset "$SI_ASSET_ID" --offer "$SI_OFFER_ID" --accept-offer
```

**Say:** “The connector finalized an agreement, started the transfer, and gave the agent scoped access to the data. For [verified location and time window], [metric and unit] had [plain-language finding supported by the output] across [number of valid observations]. This describes the returned readings. It doesn’t tell me whether the air is safe or what tomorrow will look like.”

### 2:35–3:20 — Pull Romania and compare the two pilots

**On screen — live data required:** Run the Romania pull in the second pane, or show a permitted capture of its verified real-data run if timing is tight. Then show Slovenia and Romania side by side, each with the source/location, its own time window and unit, sample count, and one plain-language takeaway.

```sh
python -m pilot_lens --env-file "$RO_CONFIG" ask "$RO_QUESTION" --dataset "$RO_ASSET_ID" --offer "$RO_OFFER_ID" --accept-offer
```

**Say:** “The Cluj feed reported [verified mobility finding, with station or coverage if known]. On the left, the air readings answer a resident’s question about observed pollution. On the right, the mobility records answer a cyclist’s question about observed availability. I’m comparing what people can learn from the two feeds, not comparing their numbers or claiming one caused the other.”

### 3:20–4:00 — Close with the evidence and its limits

**On screen:** Keep the two source-labeled takeaways visible; if Marketplace upload or a deployed run succeeded, show only verified evidence of that result.

**Say:** “Pilot Lens makes the records useful without hiding where they came from. You can see which offer was accepted and what the provider returned. The two feeds measure different things, and neither reading is a forecast. The same DS2 workflow turns each into an answer a person can use.”

**Fallback:** If only one pilot is verified, show that one and state that the second could not be verified. If neither is verified, label any mock rehearsal as synthetic and do not present it as a real-data run. Do not offer to record or share outputs that the provider’s terms do not permit.
