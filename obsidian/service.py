"""Analysis orchestration: resolve → collect → validate competitors → blueprint → verdict."""

from __future__ import annotations

import time
import uuid
from typing import Any, Callable

from . import analytics, blueprint, webdata
from .util import now_iso

ProgressFn = Callable[[str, int], None]


def _noop(_stage: str, _percent: int) -> None:
    pass


def _public_video(v: dict[str, Any], focal_id: str | None = None) -> dict[str, Any]:
    keep = (
        "id", "title", "url", "thumbnail", "format", "is_short", "views", "age_days", "age_text",
        "duration_sec", "duration_text", "outlier_multiple", "outlier_basis", "baseline_value",
        "baseline_unit", "percentile", "views_per_day", "patterns", "selection_reason",
    )
    out = {k: v.get(k) for k in keep if k in v}
    out["is_focal"] = bool(focal_id and v.get("id") == focal_id)
    out["matched"] = bool(focal_id and v.get("id") == focal_id)
    return out


def analyze_query(query: str, progress: ProgressFn | None = None, competitor_limit: int = 20) -> dict[str, Any]:
    """Run the full deterministic demand analysis. No LLM tokens are used."""
    progress = progress or _noop
    started = time.time()
    raw = (query or "").strip()
    progress("Resolving input", 5)
    resolved = webdata.resolve_input(raw)
    resolved_type = resolved["type"]

    progress("Reading channel and recent uploads", 18)
    if resolved_type == "video":
        video_input = webdata.fetch_video(resolved["video_id"])
        channel_url = video_input.get("channel_url") or resolved["url"]
        was_short_url = "/shorts/" in raw.lower()
        if was_short_url:
            video_input["is_short"] = True
            video_input["format"] = "short"
        profile = webdata.fetch_channel(channel_url, tabs=("videos", "shorts"))
        longs, shorts, _stats = analytics.enrich_videos(profile.get("videos", []), profile.get("shorts", []))
        merged, longs, shorts = analytics.merge_video_input(video_input, longs, shorts, was_short_url=was_short_url)
        # Recompute stats/enrichment with exact metadata merged in.
        longs, shorts, stats = analytics.enrich_videos(longs, shorts)
        merged = next((v for v in (longs + shorts) if v["id"] == merged["id"]), merged)
        if merged.get("is_short") and video_input.get("is_short"):
            merged["is_short"] = True
            merged["format"] = "short"
        focal = analytics.select_focal(longs, shorts, stats, exact_video=merged)
        focal["selection_reason"] = "Exact video supplied by you; enriched with channel context."
        context_videos = longs + shorts + [merged]
    else:
        progress("Reading channel and recent uploads", 18)
        profile = webdata.fetch_channel(resolved["url"], tabs=("videos", "shorts"))
        longs, shorts, stats = analytics.enrich_videos(profile.get("videos", []), profile.get("shorts", []))
        focal = analytics.select_focal(longs, shorts, stats)
        context_videos = longs + shorts

    progress("Building channel snapshot", 30)
    channel = {
        "id": profile.get("id") or "",
        "title": profile.get("title") or focal.get("channel_title") or "Unknown channel",
        "handle": profile.get("handle") or "",
        "url": profile.get("channel_url") or profile.get("url") or focal.get("channel_url") or "",
        "avatar": profile.get("avatar") or "",
        "description": (profile.get("description") or "")[:600],
        "subscribers": profile.get("subscribers"),
        "video_count": profile.get("video_count"),
        "stats": {
            k: stats.get(k)
            for k in (
                "long_sample", "short_sample", "median_views", "recent_median_views", "older_median_views",
                "momentum_ratio", "momentum_score", "momentum_reliable", "shorts_median_views",
                "median_gap_days", "uploads_per_week",
            )
        },
        "top_long": [_public_video(v) for v in (stats.get("top_long") or [])[:3]],
        "top_shorts": [_public_video(v) for v in (stats.get("top_shorts") or [])[:3]],
    }

    is_short_focal = bool(focal.get("is_short"))
    progress("Scanning fresh competitors for the core concept", 46)
    competitors = analytics.analyze_competitors(
        focal,
        channel,
        lambda q, lim: webdata.search_competitors(q, lim, short_mode=is_short_focal),
        limit=competitor_limit,
        enrich_fn=webdata.fetch_video if is_short_focal else None,
    )

    progress("Extracting structural DNA", 68)
    bp_sample = (shorts if focal.get("is_short") else longs) or longs or shorts
    if not any(v.get("id") == focal.get("id") for v in bp_sample):
        bp_sample = [focal] + bp_sample
    bp = blueprint.build_blueprint(channel, focal, bp_sample, competitors)

    progress("Scoring demand, opportunity and confidence", 82)
    scored = analytics.score_analysis(channel, stats, focal, longs, shorts, competitors)

    progress("Writing verdict and report data", 92)
    # Recent sample for the UI: latest long uploads + latest Shorts, focal merged in.
    seen: set[str] = set()
    sample_videos: list[dict[str, Any]] = []
    for v in [focal] + longs[:15] + shorts[:12] + context_videos[:10]:
        if v.get("id") in seen:
            continue
        seen.add(v["id"])
        sample_videos.append(_public_video(v, focal.get("id")))
        if len(sample_videos) >= 20:
            break

    methodology = {
        "sources": [
            "Public YouTube channel video tab (latest ~30 uploads, where available)",
            "Public YouTube channel Shorts tab (latest ~30 Shorts, where available)",
            "Public watch page for the focal video (if a video URL or channel spotlight was analysed)",
            f"Public YouTube search for the core concept, top {competitor_limit} results",
        ],
        "limitations": [
            "Public metrics only. Watch time, retention, impressions, CTR, traffic sources, subscriber attribution and revenue require the channel owner's YouTube Analytics OAuth connection.",
            "Channel listings cover the latest uploads only; older uploads are outside the baseline.",
            "YouTube search results can vary by region, language and time; the competitor scan is a point-in-time sample from one query built from the focal title.",
            "Title/keyword overlap measures concept-level copycat pressure, not exact script reuse. Script similarity needs transcript acquisition and semantic comparison as a separate deep step.",
            "Shorts upload dates, durations and view velocity are often unavailable from listings; confidence is reduced when they are missing.",
            "Scores are transparent heuristics designed for decision support. They do not guarantee views, virality, monetisation or revenue.",
            "Freshness window for competitor validation is 45 days.",
        ],
        "fetched_at": now_iso(),
        "scan_duration_ms": int((time.time() - started) * 1000),
    }

    analysis = {
        "id": "an_" + uuid.uuid4().hex[:10],
        "created_at": now_iso(),
        "input": {
            "query": raw,
            "resolved_type": resolved_type,
            "resolved_url": resolved.get("url"),
            "resolved_title": resolved.get("resolved_title") or channel.get("title"),
        },
        "channel": channel,
        "focal": _public_video(focal, focal.get("id")),
        "focal_debug": {
            "baseline_median_views": focal.get("baseline_median_views"),
            "selection_reason": focal.get("selection_reason"),
            "channel_id": focal.get("channel_id"),
        },
        "videos": sample_videos,
        "competitors": competitors,
        "blueprint": bp,
        "scores": scored["scores"],
        "verdict": scored["verdict"],
        "meta": {
            **scored["meta"],
            "flow": "Scout → Analyst → Blueprint",
        },
        "methodology": methodology,
    }
    progress("Analysis complete", 100)
    return analysis
