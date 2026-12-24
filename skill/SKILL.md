---
name: obsidian-demand-intel
description: Validate YouTube demand for a video, Shorts, channel URL, @handle or channel name, then produce an original-video blueprint. Use when the user asks whether a video idea/channel/format has real demand, what competitors are doing with the same concept, or how to remake a viral format originally.
---

# OBSIDIAN — YouTube Demand Intelligence

Turn a YouTube video URL, Shorts URL, channel URL, `@handle` or channel name into a **GO / WATCH / NO-GO** verdict backed by public evidence plus a structure-preserving original blueprint.

## When to use

- "Is there real demand for this video / Shorts / channel concept?"
- "Who else is covering this concept right now, and are they getting views?"
- "How do I make an original video in this format without copying?"

Not for: downloading or editing third-party video/audio, script rewriting of copyrighted content, or income guarantees.

## Run it

Local (fast, private library, no queue):

```bash
python -m obsidian analyze "<YouTube URL | @handle | channel name>" --json
python -m obsidian serve          # dashboard at http://127.0.0.1:4317/
```

Public mirror (any device, GitHub sign-in required to queue a scan):

1. Open https://alfinirudayaraj-ux.github.io/obsidian/
2. Paste the query and press **Cloud scan**, then submit the prefilled GitHub issue (title = query).
3. The `Cloud scan` Actions workflow finishes in ~1–2 minutes, comments the verdict on the issue, closes it, and publishes the dossier.

## How to read the verdict

- **Demand (0–100):** 28% channel momentum + 27% outlier vs peer pace + 30% fresh competent traction + 15% freshness.
- **Opportunity (0–100):** 40% angle headroom (saturation) + 35% production feasibility + 25% originality headroom.
- **Confidence (0–100, capped at 92):** data coverage / freshness / competitor signal.
- **GO** = validated demand and a buildable gap. **WATCH** = signal exists but is thin, hard to differentiate or weak on fit. **NO-GO** = demand not validated — do not spend production time.
- Evidence rules: competitor traction threshold is 1,000 views; fresh window is 45 days; title overlap (Jaccard) ≥ 0.65 near-identical, ≥ 0.45 direct, ≥ 0.25 adjacent; focal-first spotlight then strongest outlier.

## Workflow

1. Resolve the exact input (video / Short / channel).
2. Run `analyze` with `--json` or use the dashboard dossier.
3. Report the verdict, scores, key reasons, risk flags, and the evidence table (never invent views or dates).
4. Pick one of the original concepts from the blueprint and write a **fresh** script from the beat sheet.
5. Re-scan after ~2 weeks (or if the focal video is older than 30 days).

## Hard guardrails

- **Original only.** Never copy or lightly edit another creator's footage, audio, voice music, thumbnail, title or script. Structure transfer (hook, pacing, beats, length, tone) only.
- **No income promises.** Monetisation requires YouTube Partner Program / AdSense; OBSIDIAN validates demand and does not guarantee views, virality or revenue.
- **Public data limits.** Watch time, retention, CTR, traffic sources and subscriber attribution require the channel owner's YouTube Analytics OAuth. Say so instead of guessing.
- **No fake data.** If a fetch fails or a metric is unavailable, report it plainly.
- **Secrets.** Use official OAuth / API keys from environment variables or `.env`; never ask for passwords; never print keys.
- **Public scans.** Any scan queued on the public mirror is visible in the GitHub issue and on the public dashboard — do not put private notes there.
- **Attribution.** When reporting cloud results, link to the published dossier (`https://alfinirudayaraj-ux.github.io/obsidian/#/analysis/<id>`).
