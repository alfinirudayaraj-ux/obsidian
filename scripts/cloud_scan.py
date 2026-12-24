"""Run one OBSIDIAN scan inside GitHub Actions and rebuild the static site.

Triggered by the ``Cloud scan`` workflow when the repository owner opens an
issue whose title is a YouTube URL, @handle or channel name (or via manual
``workflow_dispatch`` with a ``query`` input).

Writes ``cloud_result/comment.md`` and ``cloud_result/status.txt`` so the
workflow can comment on / close the issue, and exposes ``status`` and
``analysis_id`` as step outputs.
"""

from __future__ import annotations

import os
import re
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from obsidian import service  # noqa: E402
from obsidian.static_site import DEFAULT_PAGES_URL, DEFAULT_REPO, build_site, import_site_analyses  # noqa: E402
from obsidian.store import Store  # noqa: E402
from obsidian.util import format_age, format_count, format_duration  # noqa: E402

OUT = ROOT / "cloud_result"


def clean_query(raw: str) -> str:
    text = (raw or "").strip()
    text = re.sub(r"^\s*(?:scan|obsidian|analyse|analyze)\s*[:\-\u2013\u2014]\s*", "", text, flags=re.I)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:400]


def git_output(key: str, value: str) -> None:
    target = os.environ.get("GITHUB_OUTPUT")
    if not target:
        return
    with open(target, "a", encoding="utf-8") as fh:
        fh.write(f"{key}={value}\n")


def write_comment(text: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "comment.md").write_text(text, encoding="utf-8")


def write_status(status: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "status.txt").write_text(status, encoding="utf-8")
    git_output("status", status)


def main() -> int:
    repo = (os.environ.get("OBSIDIAN_REPO") or DEFAULT_REPO).strip().strip("/")
    pages = (os.environ.get("OBSIDIAN_PAGES_URL") or DEFAULT_PAGES_URL).strip()
    if not pages.endswith("/"):
        pages += "/"
    query = clean_query(os.environ.get("QUERY", ""))

    try:
        if not query:
            raise ValueError(
                "No query was found. Put a YouTube video/Shorts/channel URL, an @handle or a channel name "
                "in the issue title, then open a new scan issue."
            )
        if len(query) > 240:
            raise ValueError("Query is too long (keep it under 240 characters — use a URL or @handle).")

        store = Store()
        restored = import_site_analyses(store, ROOT / "docs")
        if restored:
            print(f"Restored {restored} published dossier(s) from docs/data/ into the cloud library.")
        analysis = service.analyze_query(query)
        store.save_analysis(analysis)
        build_site(ROOT / "docs", repo=repo, pages_url=pages, store=store)

        v = analysis["verdict"]
        ch = analysis["channel"]
        focal = analysis["focal"]
        link = f"{pages}#/analysis/{analysis['id']}"
        comment = "\n".join(
            [
                f"### {v['headline']}",
                "",
                f"**Channel:** {ch.get('title', 'Unknown')} · {format_count(ch.get('subscribers'))} subscribers",
                f"**Focal:** {focal.get('title', '—')} · {format_count(focal.get('views'))} views · "
                f"{format_age(focal.get('age_days'))} · {format_duration(focal.get('duration_sec'))}",
                "",
                f"**Demand {v['demand_score']}/100** · **Opportunity {v['opportunity_score']}/100** · "
                f"**Confidence {v['confidence_score']}/100**",
                "",
                f"{v.get('summary', '')}",
                "",
                "**Next moves**",
                *[f"- {step}" for step in (v.get("next_actions") or [])[:4]],
                "",
                f"Full dossier on the dashboard (live ~1 minute after this comment): {link}",
                "",
                "_Structure transfer only — OBSIDIAN never reuses another creator's footage, audio, voice, thumbnail or script. "
                "Scores are decision-support heuristics from public data, not a guarantee of views or revenue._",
            ]
        )
        write_comment(comment)
        write_status("ok")
        git_output("analysis_id", analysis["id"])
        print(f"Scan complete: {analysis['id']} — {v['code']} — {v['headline']}")
        return 0
    except Exception as exc:  # noqa: BLE001 - report every failure back to the issue
        message = str(exc) or exc.__class__.__name__
        write_comment(
            "\n".join(
                [
                    "### OBSIDIAN cloud scan failed",
                    "",
                    f"Query: `{query or '(empty)'}`",
                    "",
                    "```",
                    message[:800],
                    "```",
                    "",
                    "Open a new issue with a corrected YouTube video / Shorts / channel URL, @handle or channel name "
                    "in the title. You can also run the **Cloud scan** workflow manually from the Actions tab.",
                ]
            )
        )
        write_status("error")
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
