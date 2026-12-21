"""Human-readable Markdown report for an analysis."""

from __future__ import annotations

from typing import Any

from .util import format_age, format_count, format_duration


def _md(text: Any) -> str:
    return str(text or "").replace("|", "\\|").replace("\n", " ").strip()


def render_markdown(analysis: dict[str, Any]) -> str:
    v = analysis.get("verdict", {})
    ch = analysis.get("channel", {})
    focal = analysis.get("focal", {})
    comp = analysis.get("competitors", {})
    bp = analysis.get("blueprint", {})
    scores = analysis.get("scores", {})
    lines: list[str] = []
    add = lines.append

    add(f"# OBSIDIAN Demand Report — {ch.get('title', 'Unknown channel')}")
    add("")
    add(f"**Input:** `{_md(analysis.get('input', {}).get('query'))}`  ")
    add(f"**Generated:** {analysis.get('created_at', '')}  ")
    add(f"**Method:** {analysis.get('meta', {}).get('methodology', '')}")
    add("")
    add(f"## {_md(v.get('headline') or v.get('code'))}")
    add("")
    add(f"- **Demand:** {v.get('demand_score', '—')}/100 ({v.get('demand_level', '—')})")
    add(f"- **Opportunity:** {v.get('opportunity_score', '—')}/100")
    add(f"- **Confidence:** {v.get('confidence_score', '—')}/100")
    add(f"- **Recommended action:** {_md(v.get('action', ''))}")
    add("")
    add(_md(v.get("summary", "")))
    add("")

    add("## Why this verdict")
    add("")
    for reason in v.get("reasons", []):
        icon = {"positive": "+", "negative": "−", "neutral": "•"}.get(reason.get("kind"), "•")
        add(f"- **{icon} {_md(reason.get('title'))}** — {_md(reason.get('detail'))}")
    add("")
    if v.get("risk_flags"):
        add("### Risk flags")
        add("")
        for flag in v["risk_flags"]:
            add(f"- {_md(flag)}")
        add("")

    add("## Channel snapshot")
    add("")
    add(f"- **Channel:** {_md(ch.get('title'))} ({_md(ch.get('handle'))}) — {ch.get('url', '')}")
    add(f"- **Subscribers:** {format_count(ch.get('subscribers'))}")
    add(f"- **Videos on channel:** {format_count(ch.get('video_count'))}")
    add(f"- **Long-form sample:** {ch.get('stats', {}).get('long_sample', 0)} uploads; median {format_count(ch.get('stats', {}).get('median_views'))} views")
    add(f"- **Shorts sample:** {ch.get('stats', {}).get('short_sample', 0)} uploads; median {format_count(ch.get('stats', {}).get('shorts_median_views'))} views")
    if ch.get("stats", {}).get("momentum_ratio") is not None:
        add(f"- **Momentum (recent vs previous block):** {ch['stats']['momentum_ratio']:.2f}×")
    if ch.get("stats", {}).get("median_gap_days"):
        add(f"- **Upload cadence:** about one upload every {ch['stats']['median_gap_days']:.1f} days")
    add("")

    add("## Focal video")
    add("")
    add(f"- **Title:** [{_md(focal.get('title'))}]({focal.get('url', '')})")
    add(f"- **Format:** {'Short / vertical' if focal.get('is_short') else 'Long-form horizontal'}")
    add(f"- **Views:** {format_count(focal.get('views'))}")
    add(f"- **Age:** {format_age(focal.get('age_days'))}")
    add(f"- **Duration:** {format_duration(focal.get('duration_sec'))}")
    add(f"- **Outlier multiple vs peer median:** {focal.get('outlier_multiple', '—')}×")
    if focal.get("views_per_day") is not None:
        add(f"- **Velocity:** about {format_count(focal.get('views_per_day'))} views/day")
    add(f"- **Selected because:** {_md(focal.get('selection_reason'))}")
    add(f"- **Detected hook patterns:** {', '.join(focal.get('patterns') or []) or '—'}")
    add("")

    add("## Score breakdown")
    add("")
    for key, label in (("demand", "Demand"), ("opportunity", "Opportunity"), ("confidence", "Confidence")):
        section = scores.get(key, {})
        add(f"### {label}: {section.get('score', '—')}/100")
        add("")
        add("| Component | Score | Weight | Evidence |")
        add("|---|---:|---:|---|")
        for c in section.get("components", []):
            add(f"| {_md(c.get('label'))} | {c.get('score')} | {int(round(c.get('weight', 0) * 100))}% | {_md(c.get('detail'))} |")
        add("")

    add("## Competitor analysis")
    add("")
    add(f"- **Search query used:** `{_md(comp.get('search_query'))}` (public YouTube search, top {comp.get('search_result_count', 0)} results)")
    add(f"- **Summary:** {_md(comp.get('freshness_label'))}")
    add(f"- **Fresh relevant uploads with traction (≤{comp.get('window_days')} days):** {comp.get('fresh_traction_count', 0)} (from {comp.get('fresh_count', 0)} fresh relevant titles; traction threshold {format_count(comp.get('traction_min_views') or 1000)} views)")
    add(f"- **Fresh direct title overlaps with traction:** {comp.get('fresh_direct_traction_count', 0)}")
    add(f"- **Near-identical fresh titles (with traction / total):** {comp.get('near_identical_fresh_traction', 0)} / {comp.get('near_identical_fresh', 0)}")
    add(f"- **Top-3 average views of fresh uploads with traction:** {format_count(comp.get('fresh_top3_avg_views'))}")
    add(f"- **Median views of all fresh relevant uploads (incl. tiny copies):** {format_count(comp.get('fresh_median_views'))}")
    add(f"- **Script-reuse check:** {_md(comp.get('script_reuse', {}).get('note'))}")
    add("")
    if comp.get("top"):
        add("| Competitor video | Channel | Views | Age | Title overlap | Relevance |")
        add("|---|---|---:|---:|---:|---|")
        for item in comp["top"]:
            rel = "direct" if item.get("direct") else "adjacent" if item.get("adjacent") else "weak"
            add(
                f"| [{_md(item.get('title'))}]({item.get('url', '')}) | {_md(item.get('channel'))} | "
                f"{format_count(item.get('views'))} | {format_age(item.get('age_days'))} | "
                f"{int(round((item.get('similarity') or 0) * 100))}% | {rel} |"
            )
        add("")

    add("## Structural blueprint (originality-first)")
    add("")
    add(f"- **Format class:** {bp.get('format', {}).get('label', '—')}")
    add(f"- **Suggested original runtime:** {bp.get('duration', {}).get('suggested_label', '—')} (source runtime {bp.get('duration', {}).get('focal_label', '—')}; channel median {bp.get('duration', {}).get('channel_median_label', '—')})")
    add(f"- **Dominant archetype:** {bp.get('hook', {}).get('primary', '—')}")
    add(f"- **Archetype logic:** {_md(bp.get('hook', {}).get('logic'))}")
    add(f"- **Title signature:** {_md(bp.get('hook', {}).get('title_signature'))}")
    add(f"- **Cadence:** {_md(bp.get('cadence', {}).get('label'))}")
    add("")
    add("### Inferred beat sheet")
    add("")
    add("| Time | Beat | Job | Original execution |")
    add("|---|---|---|---|")
    for beat in bp.get("beats", []):
        add(f"| {_md(beat.get('range'))} | {_md(beat.get('name'))} | {_md(beat.get('job'))} | {_md(beat.get('original_execution'))} |")
    add("")
    add("### Original concept directions")
    add("")
    for i, c in enumerate(bp.get("concepts", []), 1):
        add(f"**{i}. {_md(c.get('title'))}**")
        add("")
        add(f"- **Angle:** {_md(c.get('angle'))}")
        add(f"- **Why it can work:** {_md(c.get('why_it_can_work'))}")
        add(f"- **Production path:** {_md(c.get('production_path'))}")
        add(f"- **Originality rule:** {_md(c.get('originality_note'))}")
        add("")
    add("### Guardrails")
    add("")
    for g in bp.get("rights_guardrails", []):
        add(f"- {_md(g)}")
    add("")

    add("## Limitations")
    add("")
    for lim in analysis.get("methodology", {}).get("limitations", []):
        add(f"- {_md(lim)}")
    add("")
    add("## Next actions")
    add("")
    for a in v.get("next_actions", []):
        add(f"- {_md(a)}")
    add("")
    return "\n".join(lines)
