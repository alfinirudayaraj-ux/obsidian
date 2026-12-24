"""Static GitHub Pages build of the OBSIDIAN dashboard.

The local server runs the live analyser. The public mirror on GitHub Pages is
generated from the saved SQLite dossiers: every analysis is exported as JSON and
Markdown under ``docs/data/`` and the same dashboard client runs in cloud mode,
where new scans are requested through a GitHub issue and executed by the
``Cloud scan`` GitHub Actions workflow.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

from . import config
from .config import APP_NAME, VERSION
from .report import render_markdown
from .store import Store
from .util import now_iso

WEB_DIR = Path(__file__).resolve().parent / "web"
DEFAULT_REPO = "alfinirudayaraj-ux/obsidian"
DEFAULT_PAGES_URL = "https://alfinirudayaraj-ux.github.io/obsidian/"


def default_pages_url(repo: str) -> str:
    owner, _, name = repo.strip("/").partition("/")
    if not owner or not name:
        return DEFAULT_PAGES_URL
    return f"https://{owner.lower()}.github.io/{name}/"


def static_integrations() -> dict[str, dict[str, object]]:
    """Connection status shown on the public mirror (nothing machine-specific)."""
    return {
        "youtube_public_collector": {
            "connected": True,
            "label": "Public data collector (GitHub Actions)",
            "detail": "Cloud scans read public YouTube pages from a GitHub Actions runner.",
        },
        "github_scan_queue": {
            "connected": True,
            "label": "Cloud scan queue (GitHub Issues)",
            "detail": "Submit a scan issue with a YouTube URL, @handle or channel name; the dossier is published here.",
        },
        "youtube_oauth": {
            "connected": False,
            "label": "YouTube account (OAuth)",
            "detail": "Not configured on the cloud mirror — unlocks with the Publisher module.",
        },
        "arena": {
            "connected": False,
            "label": "Arena API (strategy / writing)",
            "detail": "Not configured. Optional — the analyst is deterministic and uses no LLM tokens.",
        },
    }


def _rewrite_index(html: str) -> str:
    """Make the dashboard shell work from a sub-path (user.github.io/repo/)."""
    html = html.replace('href="/styles.css"', 'href="styles.css"')
    html = html.replace(
        '<script src="/app.js"></script>',
        '<script src="static-config.js"></script>\n  <script src="app.js"></script>',
    )
    html = html.replace(
        '<span class="chip chip-live" title="Runs on 127.0.0.1 — no cloud dependency for analysis"><i class="dot"></i> Local engine</span>',
        '<span class="chip chip-live" title="Public GitHub Pages mirror — scans run on GitHub Actions"><i class="dot"></i> Cloud mirror</span>',
    )
    html = html.replace(
        "<span>OBSIDIAN runs locally on this machine.</span>",
        "<span>OBSIDIAN cloud mirror — scans run on GitHub Actions and publish here.</span>",
    )
    return html


def import_site_analyses(store: Store, out_dir: Path | str) -> int:
    """Load dossiers already published in a static mirror back into ``store``.

    GitHub Actions runners start with an empty SQLite database, so the cloud
    scan hydrates the store from the committed mirror (``docs/data/a/*.json``)
    before adding the new dossier and rebuilding. That keeps the public library
    cumulative across runs.
    """
    a_dir = Path(out_dir) / "data" / "a"
    if not a_dir.exists():
        return 0
    imported = 0
    for path in sorted(a_dir.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        analysis = payload.get("analysis") if isinstance(payload, dict) else None
        if not isinstance(analysis, dict) or not analysis.get("id"):
            continue
        if store.get_analysis(analysis["id"]):
            continue
        store.save_analysis(analysis)
        imported += 1
    return imported


def _prune(directory: Path, keep: set[str]) -> None:
    if not directory.exists():
        return
    for item in directory.iterdir():
        if item.is_file() and item.name not in keep:
            try:
                item.unlink()
            except OSError:
                pass


def build_site(
    out_dir: Path | str,
    repo: str | None = None,
    pages_url: str | None = None,
    store: Store | None = None,
) -> dict[str, Any]:
    """Generate the static dashboard into ``out_dir`` from saved analyses."""
    from .server import STAGES  # local import: avoids import cycles at module load

    store = store or Store()
    out = Path(out_dir)
    repo = (repo or os.environ.get("OBSIDIAN_REPO") or DEFAULT_REPO).strip().strip("/")
    url = (pages_url or os.environ.get("OBSIDIAN_PAGES_URL") or default_pages_url(repo)).strip()
    if not url.endswith("/"):
        url += "/"

    data_dir = out / "data"
    a_dir = data_dir / "a"
    r_dir = data_dir / "r"
    a_dir.mkdir(parents=True, exist_ok=True)
    r_dir.mkdir(parents=True, exist_ok=True)

    summaries = store.list_analyses(limit=500)
    keep_ids = {item["id"] for item in summaries}
    _prune(a_dir, {f"{i}.json" for i in keep_ids})
    _prune(r_dir, {f"{i}.md" for i in keep_ids})

    exported = 0
    for item in summaries:
        full = store.get_analysis(item["id"])
        if not full:
            continue
        (a_dir / f"{item['id']}.json").write_text(
            json.dumps({"ok": True, "analysis": full}, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        (r_dir / f"{item['id']}.md").write_text(render_markdown(full), encoding="utf-8")
        exported += 1

    built_at = now_iso()
    index = {
        "app": APP_NAME,
        "version": VERSION,
        "generated_at": built_at,
        "static": True,
        "repo": repo,
        "pages_url": url,
        "stats": store.stats(),
        "analyses": summaries,
        "stages": STAGES,
        "integrations": static_integrations(),
    }
    (data_dir / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )

    # Dashboard shell + client, rewritten for a project sub-path.
    (out / "index.html").write_text(
        _rewrite_index((WEB_DIR / "index.html").read_text(encoding="utf-8")), encoding="utf-8"
    )
    for name in ("styles.css", "app.js"):
        shutil.copyfile(WEB_DIR / name, out / name)
    static_cfg = {"repo": repo, "pagesUrl": url, "builtAt": built_at}
    (out / "static-config.js").write_text(
        "window.OBSIDIAN_STATIC = " + json.dumps(static_cfg, ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )
    # .nojekyll keeps GitHub Pages from running Jekyll over the generated files.
    (out / ".nojekyll").write_text("", encoding="utf-8")

    return {"out": str(out), "exported": exported, "repo": repo, "pages_url": url, "built_at": built_at}
