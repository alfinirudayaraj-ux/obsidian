# OBSIDIAN — Demand Intelligence

Fast, low-token, local-first YouTube demand analyst. Drop in a video URL, Short, channel URL, `@handle` or channel name and get back a **GO / WATCH / NO-GO** verdict with evidence, competitor validation, structural DNA and an original-video blueprint.

- **Stack:** Python 3.12 stdlib only (SQLite, `http.server`, `urllib`, `concurrent.futures`) + vanilla HTML/CSS/JS dashboard. No CDN, no build step, no npm runtime.
- **Data source:** public YouTube pages (`ytInitialData`, `ytInitialPlayerResponse`) and public search — no API key required for the current scout/analyst/blueprint slice.
- **No copying:** structure-preserving, fully original remakes only. It reverse-engineers format (hook, pacing, beats, cadence), never footage, audio, voice or script.
- **No income guarantee:** monetization needs YouTube Partner Program / AdSense; this tool finds and validates demand, it does not promise revenue.
- **No credentials required** for the current metadata-only analyst.

## Run locally

```bash
python -m obsidian serve            # http://127.0.0.1:4317/
python -m obsidian analyze "@MrBeast"
```

Other commands: `list`, `show <id>`, `report <id>`, `export <id> --out file.json`, `doctor`.

## Deploy to a permanent public URL

The server honours `PORT` and `OBSIDIAN_HOST`:

```bash
PORT=10000 OBSIDIAN_HOST=0.0.0.0 python -m obsidian serve
```

- **Render (free web service):** New → Blueprint → point at this repo; `render.yaml` is included.
- **Hugging Face Spaces (Docker):** create a Space from this repo; `Dockerfile` listens on `PORT` (default 7860).
- **Any Docker host / VPS:** `docker build -t obsidian . && docker run -p 4317:7860 obsidian`

Note: free tiers usually have an ephemeral filesystem, so analyses saved in `data/obsidian.db` can reset on redeploy or instance recycle. Attach a persistent disk / volume for durable storage. The dashboard binds `0.0.0.0` only when `PORT` is set or `--host` is passed, so local runs stay on `127.0.0.1`.

## Pipeline status

| Stage | Status |
|---|---|
| Scout, Analyst, Blueprint | online |
| Writer, Forge | next (not built yet) |
| Publisher, Learning | locked (need YouTube OAuth / API setup) |

## Important boundary

- It will not copy or lightly edit third-party footage, audio, voice, script or thumbnails (copyright / YouTube reused-content risk). It produces original remakes with the same structural format.
- Any account connection uses official OAuth / API keys, never passwords.

## Project layout

```
obsidian/            Python package
  util.py            parsers, HTTP, text helpers
  webdata.py         public YouTube collector + competitor search
  analytics.py       scoring, competitor validation, traction logic
  blueprint.py       structural DNA, beats, original concepts
  service.py         orchestration
  store.py           SQLite (analyses, jobs)
  report.py          Markdown report renderer
  server.py          JSON API + static dashboard server
  cli.py             analyze / serve / list / show / report / export / doctor
  web/               index.html, styles.css, app.js (black/silver dashboard)
```
