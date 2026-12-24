# OBSIDIAN — YouTube Demand Intelligence

**Permanent public dashboard:** **https://alfinirudayaraj-ux.github.io/obsidian/**

Drop in a YouTube video URL, Shorts URL, channel URL, `@handle` or channel name and get a **GO / WATCH / NO-GO** verdict with evidence, competitor validation, structural DNA and an original-video blueprint.

- **Stack:** Python 3.12 stdlib only (SQLite, `http.server`, `urllib`, `concurrent.futures`) + vanilla HTML/CSS/JS dashboard. No CDN, no build step, no npm runtime.
- **Data source:** public YouTube pages (`ytInitialData`, `ytInitialPlayerResponse`) and public search — no API key required.
- **Zero LLM tokens per scan:** the analyst is deterministic.
- **No copying:** structure-preserving, fully original remakes only. It reverse-engineers format (hook, pacing, beats, cadence), never footage, audio, voice or script.
- **No income guarantee:** monetization needs the YouTube Partner Program / AdSense; this tool validates demand, it does not promise revenue.
- **No credentials required** for the current metadata-only analyst.

## Use the public dashboard (any device)

1. Open **https://alfinirudayaraj-ux.github.io/obsidian/**.
2. On **Command**, paste a video URL, Shorts URL, channel URL, `@handle` or channel name and press **Cloud scan**.
3. Sign in to GitHub as a collaborator on the repository and submit the prefilled issue (the query is the issue title).
4. The **Cloud scan** GitHub Actions workflow runs the analysis (~1–2 minutes), rebuilds the public dashboard, comments the verdict on the issue and closes it. The open dashboard picks up the new dossier automatically.

Notes:
- Anyone can browse the public library. Only the repository owner / collaborators (`OWNER`, `MEMBER`, `COLLABORATOR`) can queue scans, and every scan issue is public — don't put private notes in one.
- No issue needed: **Actions → Cloud scan → Run workflow** accepts a `query` input directly.
- GitHub Pages is static. The cloud library is rebuilt from the dossiers committed under `docs/data/` on every scan, so history persists in git even though the runner's SQLite is ephemeral.
- If YouTube bot-gates the video player on the runner IP, the collector falls back to public `ytInitialData` on the same watch page (title, views, publish date, owner, description).

## Run locally (private library, no queue)

```bash
python -m obsidian serve                 # http://127.0.0.1:4317/
python -m obsidian analyze "@MrBeast"
python -m obsidian analyze "https://www.youtube.com/shorts/_ZUqEla8nko" --json
```

Other commands: `list`, `show <id>`, `report <id>`, `export <id> --out file.json`, `build-site`, `doctor`. On Windows you can also use `obsidian.cmd` instead of `python -m obsidian`.

Tests (stdlib `unittest`, no network): `python -m unittest discover -s tests`

## How a scan works

| Stage | What it does |
|---|---|
| Resolve | Video / Shorts / channel URL, `@handle`, channel ID or channel name (via channel-filtered search) |
| Scout | Channel Videos + Shorts tabs, exact watch-page metadata for the focal video, upload cadence and momentum |
| Analyst | Competitor search built from the focal title; Jaccard title overlap (direct ≥ 0.45, adjacent ≥ 0.25, near-identical ≥ 0.65); fresh ≤ 45 days; traction ≥ 1,000 views |
| Scores | Demand = 28% momentum + 27% outlier + 30% competitor validation + 15% freshness · Opportunity = 40% saturation + 35% feasibility + 25% originality · Confidence capped at 92 |
| Blueprint | Beat sheet, hook archetype, runtime, format class and three original concept directions |

## How the public mirror is built

- `.github/workflows/scan.yml` — triggers on opening an issue (title = query) or `workflow_dispatch`; runs for the owner / members / collaborators only; commits rebuilt `docs/`, comments on the issue, closes it.
- `scripts/cloud_scan.py` — runs the analysis, saves it, rebuilds the static site, writes `cloud_result/comment.md`.
- `obsidian/static_site.py` — exports saved dossiers to the static mirror (`docs/index.html`, `docs/data/index.json`, `docs/data/a/<id>.json`, `docs/data/r/<id>.md`). The same dashboard client runs in cloud mode.
- `python -m obsidian build-site` — rebuild the mirror locally (defaults to `docs/`; `--repo`, `--pages-url` or `OBSIDIAN_REPO`, `OBSIDIAN_PAGES_URL` override the cloud defaults).

### Deploy your own copy

1. Push this repo to your GitHub account.
2. Set **Settings → Pages** to deploy from branch `main`, folder `/docs`.
3. Update the defaults in `obsidian/static_site.py` (`DEFAULT_REPO`, `DEFAULT_PAGES_URL`) or pass `--repo` / `--pages-url` to `build-site`.
4. The workflow uses the built-in `GITHUB_TOKEN`; no extra secrets are required.

An always-on server is also supported (`Dockerfile` and `render.yaml` included): `PORT=10000 OBSIDIAN_HOST=0.0.0.0 python -m obsidian serve`.

## Pipeline status

| Stage | Status |
|---|---|
| Scout, Analyst, Blueprint | online |
| Writer, Forge | next (not built yet) |
| Publisher, Learning | locked (need YouTube OAuth / API setup) |

## Important boundaries

- No copying or lightly editing third-party footage, audio, voice, script or thumbnails (copyright / YouTube reused-content risk). OBSIDIAN produces original remakes with the same structural format.
- Any account connection uses official OAuth / API keys, never passwords.
- Public metrics only: watch time, retention, impressions, CTR and subscriber attribution need the channel owner's YouTube Analytics OAuth.
- Scores are transparent heuristics for decision support, not a guarantee of views or revenue.

## Agent skill

`skill/SKILL.md` packages this workflow (verdict interpretation, guardrails, cloud-scan steps) so an AI agent can run and explain OBSIDIAN scans consistently.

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
  static_site.py     static GitHub Pages mirror builder
  server.py          JSON API + static dashboard server
  cli.py             analyze / serve / list / show / report / export / build-site / doctor
  web/               index.html, styles.css, app.js (black/silver dashboard)
scripts/cloud_scan.py  GitHub Actions scan runner
docs/                  generated public mirror (committed, served by GitHub Pages)
.github/workflows/     Cloud scan workflow
skill/SKILL.md         agent skill (guardrails + workflow)
tests/                 stdlib unittest suite
```
