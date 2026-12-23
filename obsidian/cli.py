"""OBSIDIAN command line interface."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import config, service
from .config import APP_NAME, VERSION, integrations_status
from .report import render_markdown
from .store import Store
from .util import format_age, format_count, format_duration


def _setup_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def _print_json(data: Any) -> None:
    sys.stdout.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def _human_summary(a: dict[str, Any], out_path: str | None = None) -> None:
    v, ch, focal, comp, bp = a["verdict"], a["channel"], a["focal"], a["competitors"], a["blueprint"]
    s = a["scores"]
    print("")
    print(f"  {APP_NAME}  //  {a['id']}")
    print("  " + "â”€" * 64)
    print(f"  CHANNEL   {ch['title']}  ({ch.get('handle') or 'no handle'})")
    print(f"            {format_count(ch.get('subscribers'))} subscribers  |  {ch.get('url')}")
    print(f"  FOCAL     {focal['title']}")
    print(f"            {format_count(focal.get('views'))} views  |  {format_age(focal.get('age_days'))}  |  "
          f"{format_duration(focal.get('duration_sec'))}  |  {'Short' if focal.get('is_short') else 'Long-form'}")
    print("")
    print(f"  VERDICT   {v['headline']}")
    print(f"  DEMAND {v['demand_score']}/100 ({v['demand_level']})   OPPORTUNITY {v['opportunity_score']}/100   CONFIDENCE {v['confidence_score']}/100")
    print("")
    print("  WHY")
    for r in v["reasons"]:
        mark = {"positive": "+", "negative": "-", "neutral": "*"}.get(r["kind"], "*")
        print(f"   {mark} {r['title']}")
        print(f"     {r['detail']}")
    print("")
    print(f"  COMPETITORS  query: \"{comp.get('search_query')}\"")
    print(f"               {comp.get('freshness_label')}")
    if comp.get("fresh_median_views") is not None:
        print(f"               Fresh relevant median: {format_count(comp.get('fresh_median_views'))} views")
    for item in (comp.get("top") or [])[:4]:
        rel = "direct" if item.get("direct") else "adjacent" if item.get("adjacent") else "weak"
        print(f"               - [{rel}] {item.get('title')} â€” {item.get('channel')} â€” {format_count(item.get('views'))} views â€” {format_age(item.get('age_days'))}")
    print("")
    print(f"  STRUCTURE   {bp['format']['label']}  |  archetype: {bp['hook']['primary']}  |  suggested original runtime: {bp['duration']['suggested_label']}")
    print(f"              {bp['hook']['logic']}")
    print("  ORIGINAL CONCEPTS")
    for i, c in enumerate(bp.get("concepts", [])[:3], 1):
        print(f"   {i}. {c['title']}")
        print(f"      {c['angle']}")
    print("")
    print("  NEXT")
    for step in v.get("next_actions", []):
        print(f"   â†’ {step}")
    print("")
    print("  Guardrail: structure transfer only. Never reuse source footage, audio, voice, thumbnail or script.")
    if out_path:
        print(f"  Markdown report: {out_path}")
    print(f"  Dashboard: run `python -m obsidian serve` and open the analysis {a['id']}.")
    print("")


def cmd_analyze(args: argparse.Namespace) -> int:
    def progress(stage: str, pct: int) -> None:
        if not args.quiet:
            end = "\n" if args.json else "\r"
            sys.stderr.write(f"[{pct:3d}%] {stage:<52}{end}")
            sys.stderr.flush()

    try:
        analysis = service.analyze_query(args.query, progress=progress, competitor_limit=args.limit)
    except Exception as exc:  # noqa: BLE001
        if not args.quiet:
            sys.stderr.write("\n")
        print(f"Analysis failed: {exc}", file=sys.stderr)
        return 2
    if not args.quiet and not args.json:
        sys.stderr.write(" " * 70 + "\r")
        sys.stderr.flush()
    elif not args.quiet:
        sys.stderr.write("\n")

    saved_id = None
    if not args.no_save:
        saved_id = Store().save_analysis(analysis)
    md_path = None
    if args.md:
        md_path = str(Path(args.md).expanduser().resolve())
        Path(md_path).write_text(render_markdown(analysis), encoding="utf-8")
    if args.json:
        _print_json(analysis)
    else:
        _human_summary(analysis, md_path)
        if saved_id:
            print(f"  Saved as {saved_id}.")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    from .server import serve

    serve(host=args.host, port=args.port, open_browser=args.open)
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    rows = Store().list_analyses(limit=args.limit)
    if args.json:
        _print_json(rows)
        return 0
    if not rows:
        print("No analyses yet. Run: python -m obsidian analyze \"<youtube url or channel name>\"")
        return 0
    print(f"{'ID':<15} {'VERDICT':<8} {'DEM':>4} {'OPP':>4} {'CONF':>4}  {'CHANNEL':<24} {'CREATED':<20} TITLE")
    for r in rows:
        print(f"{r['id']:<15} {r['code']:<8} {r['demand_score']:>4} {r['opportunity_score']:>4} {r['confidence_score']:>4}  "
              f"{(r['channel_title'] or '')[:24]:<24} {r['created_at'][:19]:<20} {(r['focal_title'] or '')[:60]}")
    return 0


def _load_or_fail(analysis_id: str) -> dict[str, Any] | None:
    a = Store().get_analysis(analysis_id)
    if not a:
        print(f"Analysis not found: {analysis_id}", file=sys.stderr)
    return a


def cmd_show(args: argparse.Namespace) -> int:
    a = _load_or_fail(args.id)
    if not a:
        return 2
    if args.json:
        _print_json(a)
    else:
        _human_summary(a)
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    a = _load_or_fail(args.id)
    if not a:
        return 2
    md = render_markdown(a)
    if args.out:
        path = Path(args.out).expanduser().resolve()
        path.write_text(md, encoding="utf-8")
        print(f"Report written: {path}")
    else:
        sys.stdout.write(md)
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    a = _load_or_fail(args.id)
    if not a:
        return 2
    path = Path(args.out).expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(a, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"JSON written: {path}")
    return 0


def cmd_build_site(args: argparse.Namespace) -> int:
    from .static_site import build_site

    result = build_site(args.out, repo=args.repo, pages_url=args.pages_url)
    if args.json:
        _print_json(result)
    else:
        print(f"Static dashboard built: {result['out']}")
        print(f"  Dossiers exported: {result['exported']}")
        print(f"  Public URL:        {result['pages_url']}")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    status = integrations_status()
    print(f"{APP_NAME} {VERSION} â€” environment check")
    print(f"  Python: {sys.version.split()[0]}")
    print(f"  Data dir: {config.data_dir()}")
    print(f"  Database: {config.db_path()}")
    print("")
    for key, value in status.items():
        dot = "OK " if value["connected"] else "-- "
        print(f"  {dot} {value['label']}: {value['detail']}")
    print("")
    print("  Note: secrets are read from environment variables or the local .env file and are never printed.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="obsidian", description="OBSIDIAN â€” demand analyst and original-video autopilot (Phase 1: Scout/Analyst/Blueprint)")
    p.add_argument("--version", action="version", version=f"{APP_NAME} {VERSION}")
    sub = p.add_subparsers(dest="command", required=True)

    a = sub.add_parser("analyze", help="Analyse a YouTube video, channel URL, @handle or channel name")
    a.add_argument("query", help="YouTube video/channel URL, @handle or channel name")
    a.add_argument("--limit", type=int, default=20, choices=range(5, 21), metavar="5-20", help="Competitor search results to inspect (default 20)")
    a.add_argument("--json", action="store_true", help="Print the full analysis as JSON")
    a.add_argument("--no-save", action="store_true", help="Do not save to the local database")
    a.add_argument("--md", metavar="FILE", help="Also write a Markdown report")
    a.add_argument("--quiet", action="store_true", help="Hide progress output")
    a.set_defaults(func=cmd_analyze)

    s = sub.add_parser("serve", help="Launch the local dashboard")
    s.add_argument("--host", default=None, help="Bind address (default: 127.0.0.1 locally, 0.0.0.0 when PORT is set)")
    s.add_argument("--port", type=int, default=None, help="Port (default: $PORT or 4317)")
    s.add_argument("--open", action="store_true", help="Open the dashboard in the default browser")
    s.set_defaults(func=cmd_serve)

    ls = sub.add_parser("list", help="List saved analyses")
    ls.add_argument("--limit", type=int, default=50)
    ls.add_argument("--json", action="store_true")
    ls.set_defaults(func=cmd_list)

    sh = sub.add_parser("show", help="Show a saved analysis")
    sh.add_argument("id")
    sh.add_argument("--json", action="store_true")
    sh.set_defaults(func=cmd_show)

    rp = sub.add_parser("report", help="Render a saved analysis as Markdown")
    rp.add_argument("id")
    rp.add_argument("--out", metavar="FILE", help="Write to a file instead of stdout")
    rp.set_defaults(func=cmd_report)

    ex = sub.add_parser("export", help="Export a saved analysis as JSON")
    ex.add_argument("id")
    ex.add_argument("--out", required=True, metavar="FILE")
    ex.set_defaults(func=cmd_export)

    bs = sub.add_parser("build-site", help="Build the static GitHub Pages dashboard from saved analyses")
    bs.add_argument("--out", default=str(config.ROOT / "docs"), metavar="DIR", help="Output folder (default: <project>/docs)")
    bs.add_argument("--repo", default=None, metavar="OWNER/NAME", help="GitHub repository for cloud scans (default: $OBSIDIAN_REPO or built-in)")
    bs.add_argument("--pages-url", default=None, metavar="URL", help="Public Pages URL written into the dashboard (default: $OBSIDIAN_PAGES_URL or derived)")
    bs.add_argument("--json", action="store_true")
    bs.set_defaults(func=cmd_build_site)

    d = sub.add_parser("doctor", help="Check local tools and connection status")
    d.set_defaults(func=cmd_doctor)
    return p


def main(argv: list[str] | None = None) -> int:
    _setup_console()
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "analyze":
        args.limit = max(5, min(20, int(args.limit)))
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
