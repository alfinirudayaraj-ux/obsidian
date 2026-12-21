"""Demand, competition, opportunity and confidence scoring.

The scoring is deterministic and evidence-led. Scores are heuristics designed
to force an explicit, inspectable decision — not a promise of virality or revenue.
"""

from __future__ import annotations

import math
import re
from typing import Any, Callable

from .blueprint import detect_patterns
from .util import (
    clamp,
    core_query,
    format_age,
    format_count,
    format_duration,
    jaccard,
    log2_safe,
    log10_safe,
    median,
    now_iso,
    percentile_rank,
    safe_ratio,
    token_set,
)

FRESH_WINDOW_DAYS = 45

HIGH_BUDGET_RE = re.compile(
    r"\$\s?\d|\b\d[\d,.]*\s*(?:million|billion|k|dollars?)\b|"
    r"\b(giveaway|island|mansion|private jet|yacht|helicopter|100 people|1000 people|"
    r"world'?s largest|custom[\s-]built|lamborghini|supercar|f1|gives? away|gave away)\b",
    re.I,
)
COMPLEXITY_CUES = [
    "cash/prize or giveaway language",
    "large-scale or luxury production cue",
    "multi-location / high-crew implication",
]


def _clean_video(v: dict[str, Any]) -> dict[str, Any]:
    out = dict(v)
    out.setdefault("is_short", out.get("format") == "short")
    out.setdefault("format", "short" if out.get("is_short") else "long")
    if out.get("age_days") is not None and not out.get("age_text"):
        out["age_text"] = format_age(out["age_days"])
    if out.get("duration_sec") is not None and not out.get("duration_text"):
        out["duration_text"] = format_duration(out["duration_sec"])
    out["patterns"] = [p["name"] for p in detect_patterns(out.get("title", ""))]
    out["outlier_multiple"] = None
    return out


def _views(v: dict[str, Any]) -> int | None:
    val = v.get("views")
    return int(val) if isinstance(val, (int, float)) else None


def _eligible(v: dict[str, Any]) -> bool:
    return not v.get("is_live") and _views(v) is not None


def _outlier_against_peers(v: dict[str, Any], peers: list[dict[str, Any]]) -> tuple[float | None, float | None, str]:
    """Compare a video with peers.

    When the focal has a known age, compare views/day (pace) against dated peers,
    because a 4-day-old upload cannot fairly be compared with a 6-month-old
    upload's cumulative views. Otherwise fall back to cumulative views.
    """
    views = _views(v)
    if views is None:
        return None, None, "none"
    age = v.get("age_days")
    if age is not None:
        peer_rates = [
            _views(p) / max(float(p["age_days"]), 0.25)
            for p in peers
            if _eligible(p) and p.get("age_days") is not None
        ]
        if len(peer_rates) >= 2:
            base_rate = median(peer_rates)
            if base_rate and base_rate > 0:
                return round((views / max(float(age), 0.25)) / base_rate, 3), base_rate, "velocity"
    peer_views = [_views(p) for p in peers if _eligible(p)]
    base_views = median(peer_views) if peer_views else None
    if base_views and base_views > 0:
        return round(views / base_views, 3), base_views, "cumulative"
    return None, None, "none"


def channel_stats(longs: list[dict[str, Any]], shorts: list[dict[str, Any]]) -> dict[str, Any]:
    longs_ok = [v for v in longs if _eligible(v)]
    shorts_ok = [v for v in shorts if _eligible(v)]
    long_views = [_views(v) for v in longs_ok]
    short_views = [_views(v) for v in shorts_ok]
    long_median = median(long_views)
    short_median = median(short_views)

    recent = longs_ok[:5]
    older = longs_ok[5:20]
    recent_med = median([_views(v) for v in recent])
    older_med = median([_views(v) for v in older])
    momentum_ratio = safe_ratio(recent_med, older_med)
    momentum_reliable = len(longs_ok) >= 8 and older_med is not None and older_med > 0
    if momentum_ratio is not None and momentum_ratio > 0:
        momentum_score = clamp(50.0 + 22.0 * log2_safe(momentum_ratio), 10, 100)
    else:
        momentum_score = 50.0

    # Cadence from upload ages (newest-first list).
    ages = [v["age_days"] for v in longs_ok if v.get("age_days") is not None]
    # Ages are days-ago, so newer uploads have smaller values.
    gaps = [round(ages[i + 1] - ages[i], 2) for i in range(len(ages) - 1) if ages[i + 1] - ages[i] > 0.01]
    gap = median(gaps[:14]) if gaps else None
    uploads_per_week = round(7.0 / gap, 2) if gap and gap > 0 else None

    top_long = sorted(longs_ok, key=lambda v: -(_views(v) or 0))[:3]
    top_short = sorted(shorts_ok, key=lambda v: -(_views(v) or 0))[:3]

    return {
        "long_sample": len(longs_ok),
        "short_sample": len(shorts_ok),
        "median_views": long_median,
        "recent_median_views": recent_med,
        "older_median_views": older_med,
        "momentum_ratio": round(momentum_ratio, 3) if momentum_ratio is not None else None,
        "momentum_score": round(momentum_score, 1),
        "momentum_reliable": momentum_reliable,
        "shorts_median_views": short_median,
        "median_gap_days": gap,
        "uploads_per_week": uploads_per_week,
        "top_long": top_long,
        "top_shorts": top_short,
    }


def _spotlight_score(v: dict[str, Any]) -> float:
    views = _views(v) or 0
    age = v.get("age_days")
    if age is None:
        return float(log10_safe(max(views, 1))) * 0.55
    decay = 1.0 / (1.0 + max(0.0, age) / 30.0)
    return float(log10_safe(max(views, 1))) * decay


def enrich_videos(longs: list[dict[str, Any]], shorts: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    longs_c = [_clean_video(v) for v in longs]
    shorts_c = [_clean_video(v) for v in shorts]
    for group in (longs_c, shorts_c):
        views_all = [_views(v) for v in group if _eligible(v)]
        for i, v in enumerate(group):
            if not _eligible(v):
                v["outlier_basis"] = "none"
                continue
            peers = group[:i] + group[i + 1:]
            mult, base, basis = _outlier_against_peers(v, peers)
            v["outlier_multiple"] = mult
            v["baseline_value"] = round(base, 2) if base is not None else None
            v["baseline_unit"] = "views/day" if basis == "velocity" else ("views" if basis == "cumulative" else None)
            v["outlier_basis"] = basis
            v["percentile"] = percentile_rank(views_all, _views(v))
    stats = channel_stats(longs_c, shorts_c)
    return longs_c, shorts_c, stats


def merge_video_input(video_input: dict[str, Any], longs: list[dict[str, Any]], shorts: list[dict[str, Any]], was_short_url: bool = False) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """Merge exact watch-page metadata with channel listing data."""
    all_listed = longs + shorts
    listing = next((v for v in all_listed if v["id"] == video_input["id"]), None)
    merged = dict(video_input)
    if listing:
        merged["age_days"] = listing.get("age_days") if listing.get("age_days") is not None else merged.get("age_days")
        merged["age_text"] = listing.get("age_text") or ""
        merged["duration_sec"] = merged.get("duration_sec") or listing.get("duration_sec")
        merged["views"] = merged.get("views") if merged.get("views") is not None else listing.get("views")
        merged["thumbnail"] = merged.get("thumbnail") or listing.get("thumbnail")
        merged["is_short"] = bool(merged.get("is_short") or listing.get("is_short"))
    if was_short_url:
        merged["is_short"] = True
    merged["format"] = "short" if merged.get("is_short") else "long"
    merged = _clean_video(merged)
    if not merged.get("age_text"):
        merged["age_text"] = format_age(merged.get("age_days"))

    # Replace matching item in the lists so downstream sample data uses exact watch metadata.
    def _replace(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out, replaced = [], False
        for v in items:
            if v["id"] == merged["id"] and not replaced:
                combined = {**v, **{k: val for k, val in merged.items() if val is not None and val != ""}}
                combined["is_short"] = merged["is_short"]
                combined["format"] = merged["format"]
                combined = _clean_video(combined)
                out.append(combined)
                replaced = True
            else:
                out.append(v)
        if not replaced:
            # Keep newest-first order where possible: prepend exact focal if it is outside the latest listing.
            out.insert(0, merged)
        return out

    if merged["is_short"]:
        shorts = _replace(shorts)
    else:
        longs = _replace(longs)
    return merged, longs, shorts


def select_focal(
    longs: list[dict[str, Any]],
    shorts: list[dict[str, Any]],
    stats: dict[str, Any],
    exact_video: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Pick the video the demand call is about.

    For a video URL the exact video is used. For a channel, pick the strongest
    recent "spotlight" upload from the latest 8 long videos (or latest Shorts
    if the channel has no long videos).
    """
    if exact_video is not None:
        focal = dict(exact_video)
        focal["is_short"] = bool(focal.get("is_short") or focal.get("format") == "short")
        focal["format"] = "short" if focal["is_short"] else "long"
        focal["selection_reason"] = "Exact video supplied by you."
    else:
        pool = [v for v in longs if _eligible(v)][:8]
        if not pool:
            pool = [v for v in shorts if _eligible(v)][:8]
        if not pool:
            raise ValueError("No public videos with view counts were found on this channel.")
        best = max(pool, key=_spotlight_score)
        focal = dict(best)
        if len(pool) > 1 and focal.get("age_days") is None:
            focal["selection_reason"] = "Most-viewed recent Short; Shorts upload dates are not shown in channel listings."
        else:
            focal["selection_reason"] = "Auto-selected spotlight from the latest uploads: view scale weighted by a 30-day recency decay."

    # Baseline excludes the focal video itself.
    group = shorts if focal.get("is_short") else longs
    peers = [v for v in group if _eligible(v) and v["id"] != focal["id"]]
    if len(peers) < 2:
        peers = peers + [v for v in (longs if not focal.get("is_short") else shorts) if _eligible(v) and v["id"] != focal["id"]]
    baseline = median([_views(v) for v in peers if _eligible(v)]) if peers else None
    same_group_views = [_views(v) for v in group if _eligible(v)]
    focal_views = _views(focal)

    mult, base_value, basis = _outlier_against_peers(focal, peers)
    focal["outlier_multiple"] = mult
    focal["outlier_basis"] = basis
    focal["baseline_value"] = round(base_value, 2) if base_value is not None else None
    focal["baseline_unit"] = "views/day" if basis == "velocity" else ("views" if basis == "cumulative" else None)
    focal["percentile"] = percentile_rank(same_group_views, focal_views)
    age = focal.get("age_days")
    focal["views_per_day"] = (
        round(focal_views / max(float(age), 0.25), 1)
        if focal_views is not None and age is not None
        else None
    )
    focal["baseline_median_views"] = baseline
    focal["peer_count"] = len(peers)
    if focal.get("format") == "short":
        focal["is_short"] = True
    if not focal.get("duration_text") and focal.get("duration_sec") is not None:
        focal["duration_text"] = format_duration(focal["duration_sec"])
    if not focal.get("age_text"):
        focal["age_text"] = format_age(age)
    focal["patterns"] = [p["name"] for p in detect_patterns(focal.get("title", ""))]
    return focal


MEANINGFUL_MIN_VIEWS = 1000


def _top3_average(views: list[int]) -> float | None:
    top = sorted((v for v in views if v is not None), reverse=True)[:3]
    return sum(top) / len(top) if top else None


def _competitor_validation_score(
    fresh_relevant: list[dict[str, Any]],
    fresh_traction: list[dict[str, Any]],
    relevant: list[dict[str, Any]],
) -> tuple[float, float | None, str]:
    if fresh_traction:
        views = [r["views"] for r in fresh_traction if r.get("views") is not None]
        top3_avg = _top3_average(views)
        view_signal = clamp((log10_safe(top3_avg) - 3.0) / 3.0 * 100.0, 0, 100) if top3_avg else 0.0
        count_signal = min(100.0, 25.0 * len(fresh_traction))
        score = clamp(0.75 * view_signal + 0.25 * count_signal, 0, 100)
        detail = (
            f"{len(fresh_traction)} fresh relevant upload(s) have traction (≥{format_count(MEANINGFUL_MIN_VIEWS)} views); "
            f"top-3 average {format_count(top3_avg)} views."
        )
        return round(score, 1), top3_avg, detail
    if fresh_relevant:
        views = [r["views"] for r in fresh_relevant if r.get("views") is not None]
        top3_avg = _top3_average(views)
        med = median(views) or 0
        view_signal = clamp((log10_safe(max(med, 1)) - 3.0) / 3.0 * 100.0, 0, 25)
        detail = (
            f"{len(fresh_relevant)} fresh relevant upload(s) found, but none reached {format_count(MEANINGFUL_MIN_VIEWS)} views — weak validation."
        )
        return round(view_signal, 1), top3_avg, detail
    if relevant:
        return 32.0, None, "Related videos exist but none are fresh (within 45 days), so current demand is unconfirmed."
    return 22.0, None, "No relevant competitor uploads were found in the top search results."


def _enrich_short_result(item: dict[str, Any], enrich_fn: Callable[[str], dict[str, Any] | None]) -> dict[str, Any]:
    """Fetch watch-page metadata for a relevant Short found via search (no date in search)."""
    try:
        meta = enrich_fn(item["id"])
    except Exception:  # noqa: BLE001 - enrichment is best-effort
        return item
    if not meta:
        return item
    out = dict(item)
    for key in ("age_days", "age_text", "channel", "channel_title", "channel_id", "channel_url", "views", "duration_sec", "duration_text"):
        if meta.get(key) not in (None, "") and not out.get(key):
            out[key] = meta[key]
    if meta.get("age_days") is not None:
        out["age_days"] = meta["age_days"]
        out["age_text"] = meta.get("age_text") or ""
    out["is_short"] = True
    out["format"] = "short"
    out["enriched"] = True
    return out


def analyze_competitors(
    focal: dict[str, Any],
    channel: dict[str, Any],
    search_fn: Callable[[str, int], list[dict[str, Any]]],
    limit: int = 20,
    enrich_fn: Callable[[str], dict[str, Any] | None] | None = None,
    max_enrich: int = 8,
) -> dict[str, Any]:
    """Search the concept and measure fresh, relevant competitor activity."""
    query = core_query(focal.get("title", ""), channel.get("title", ""))
    results: list[dict[str, Any]] = []
    error = None
    try:
        results = search_fn(query, limit) or []
    except Exception as exc:  # noqa: BLE001 - search failure must not crash the whole analysis
        error = str(exc)

    focal_tokens = token_set(focal.get("title", ""))
    channel_id = channel.get("id") or ""
    focal_channel_id = focal.get("channel_id") or channel_id

    # Shorts search results have no channel id or upload date. Enrich plausible
    # matches from their watch pages in parallel before judging freshness.
    if enrich_fn is not None:
        candidates = [
            (i, r) for i, r in enumerate(results)
            if r.get("id") and r.get("age_days") is None and not r.get("channel_id")
            and (r.get("views") or 0) >= MEANINGFUL_MIN_VIEWS
            and jaccard(focal_tokens, token_set(r.get("title", ""))) >= 0.25
            and r.get("id") != focal.get("id")
        ][:max_enrich]
        if candidates:
            from concurrent.futures import ThreadPoolExecutor

            def _fetch(vid: str) -> dict[str, Any] | None:
                try:
                    return enrich_fn(vid)
                except Exception:  # noqa: BLE001 - enrichment is best-effort
                    return None

            with ThreadPoolExecutor(max_workers=min(4, len(candidates))) as pool:
                metas = list(pool.map(lambda pair: _fetch(pair[1]["id"]), candidates))
            for (i, r), meta in zip(candidates, metas):
                if not meta:
                    continue
                out = dict(r)
                for key in ("age_days", "age_text", "channel", "channel_title", "channel_id", "channel_url", "views", "duration_sec", "duration_text"):
                    if meta.get(key) not in (None, "") and not out.get(key):
                        out[key] = meta[key]
                if meta.get("age_days") is not None:
                    out["age_days"] = meta["age_days"]
                    out["age_text"] = meta.get("age_text") or ""
                out["is_short"] = True
                out["format"] = "short"
                out["enriched"] = True
                results[i] = out

    scored: list[dict[str, Any]] = []
    for r in results:
        vid = r.get("id")
        if not vid or vid == focal.get("id"):
            continue
        if focal_channel_id and r.get("channel_id") and r["channel_id"] == focal_channel_id:
            continue
        sim = round(jaccard(focal_tokens, token_set(r.get("title", ""))), 3)
        age = r.get("age_days")
        fresh = age is not None and age <= FRESH_WINDOW_DAYS
        direct = sim >= 0.45
        adjacent = 0.25 <= sim < 0.45
        traction = (r.get("views") or 0) >= MEANINGFUL_MIN_VIEWS
        item = {
            **r,
            "similarity": sim,
            "direct": direct,
            "adjacent": adjacent,
            "relevant": direct or adjacent,
            "fresh": fresh,
            "traction": traction,
            "near_identical": sim >= 0.65,
            "overlap_ratio": round(sim, 2),
        }
        scored.append(item)

    relevant = [x for x in scored if x["relevant"]]
    fresh = [x for x in scored if x["fresh"]]
    fresh_relevant = [x for x in relevant if x["fresh"]]
    fresh_direct = [x for x in fresh_relevant if x["direct"]]
    # Only uploads that actually found an audience count as demand validation.
    # Tiny copycat/spam uploads still show copycat pressure, but are treated as noise.
    fresh_traction = [x for x in fresh_relevant if x["traction"]]
    fresh_direct_traction = [x for x in fresh_traction if x["direct"]]
    near_identical_all = [x for x in fresh if x["near_identical"]]
    near_identical_traction = [x for x in fresh_traction if x["near_identical"]]
    junk_near = len(near_identical_all) - len(near_identical_traction)

    validation_score, fresh_top3_avg, validation_detail = _competitor_validation_score(
        fresh_relevant, fresh_traction, relevant
    )
    if fresh_traction:
        tail = f", including {len(near_identical_traction)} near-identical title(s)" if near_identical_traction else ""
        freshness_label = (
            f"{len(fresh_traction)} fresh relevant upload(s) with traction (≥{format_count(MEANINGFUL_MIN_VIEWS)} views){tail} "
            f"in the last {FRESH_WINDOW_DAYS} days."
        )
    elif fresh_relevant:
        freshness_label = (
            f"{len(fresh_relevant)} fresh relevant upload(s) in the last {FRESH_WINDOW_DAYS} days, none above {format_count(MEANINGFUL_MIN_VIEWS)} views."
        )
    elif relevant:
        freshness_label = "Relevant uploads exist, but none are from the last 45 days."
    else:
        freshness_label = "No relevant competitor uploads in the top search results."

    def sort_key(x: dict[str, Any]) -> tuple:
        return (
            0 if x["relevant"] else 1,
            0 if x["fresh"] else 1,
            0 if x["traction"] else 1,
            -(x.get("views") or 0),
            -x["similarity"],
        )

    top = sorted(scored, key=sort_key)[:8]
    fresh_views = [x["views"] for x in fresh_relevant if x.get("views") is not None]
    fresh_traction_views = [x["views"] for x in fresh_traction if x.get("views") is not None]
    recent_relevant = sorted(fresh_relevant, key=lambda x: (0 if x["traction"] else 1, -(x.get("views") or 0), -x["similarity"]))[:10]

    return {
        "available": error is None,
        "error": error,
        "window_days": FRESH_WINDOW_DAYS,
        "traction_min_views": MEANINGFUL_MIN_VIEWS,
        "search_query": query,
        "search_result_count": len(results),
        "relevant_count": len(relevant),
        "direct_count": sum(1 for x in relevant if x["direct"]),
        "adjacent_count": sum(1 for x in relevant if x["adjacent"]),
        "fresh_count": len(fresh_relevant),
        "fresh_direct_count": len(fresh_direct),
        "fresh_traction_count": len(fresh_traction),
        "fresh_direct_traction_count": len(fresh_direct_traction),
        "near_identical_fresh": len(near_identical_all),
        "near_identical_fresh_traction": len(near_identical_traction),
        "junk_near_identical_fresh": junk_near,
        "fresh_median_views": median(fresh_views),
        "fresh_top3_avg_views": fresh_top3_avg,
        "fresh_total_views": sum(fresh_views) if fresh_views else None,
        "fresh_traction_total_views": sum(fresh_traction_views) if fresh_traction_views else None,
        "validation_score": validation_score,
        "validation_detail": validation_detail,
        "freshness_label": freshness_label,
        "top": top,
        "recent_relevant": recent_relevant,
        "script_reuse": {
            "available": False,
            "note": (
                "This metadata-only scan measures topic, title and concept overlap — a leading indicator of copycat activity. "
                "It cannot prove that competitors reused the same script. Transcript/semantic similarity is a separate deep-analysis step."
            ),
        },
    }


def _recency_component(age: float | None) -> tuple[float, str]:
    if age is None:
        return 50.0, "Upload age is not available from the listing, so recency is scored neutrally."
    if age <= 7:
        return 100.0, f"Focal upload is very fresh ({format_age(age)})."
    if age <= 14:
        return 88.0, f"Focal upload is fresh ({format_age(age)})."
    if age <= 30:
        return 72.0, f"Focal upload is still recent ({format_age(age)})."
    if age <= 45:
        return 58.0, f"Focal upload is at the edge of the 45-day freshness window ({format_age(age)})."
    if age <= 90:
        return 42.0, f"Focal upload is ageing ({format_age(age)}); demand may be past its peak."
    if age <= 180:
        return 28.0, f"Focal upload is old ({format_age(age)}); treat this as a format signal, not a live trend."
    return 12.0, f"Focal upload is very old ({format_age(age)}); only the format archetype is worth reusing, not the topic."


def _feasibility(focal: dict[str, Any], stats: dict[str, Any]) -> tuple[float, list[str], list[str]]:
    """Production feasibility for an independent creator, using format + title cues."""
    is_short = bool(focal.get("is_short"))
    dur = focal.get("duration_sec")
    if is_short:
        base = 90.0
        base_note = "Short-form format — cheap to produce and fast to iterate."
    elif dur is None:
        base = 62.0
        base_note = "Long-form runtime unknown; assume moderate production effort."
    elif dur <= 600:
        base = 86.0
        base_note = f"Long-form under 10 minutes ({format_duration(dur)}) — manageable production scope."
    elif dur <= 1200:
        base = 72.0
        base_note = f"Long-form at {format_duration(dur)} — a meaningful production commitment."
    elif dur <= 1800:
        base = 60.0
        base_note = f"Long-form at {format_duration(dur)} — a large production commitment."
    else:
        base = 46.0
        base_note = f"Long-form at {format_duration(dur)} — very high production effort."

    title = focal.get("title", "")
    cues = HIGH_BUDGET_RE.findall(title)
    cue_count = len(set(cues))
    penalty = min(45.0, 18.0 * cue_count)
    negatives: list[str] = []
    if cue_count:
        negatives.append(
            "The title signals a high-cost premise (cash/prize, luxury or large-scale production). A literal copy of that scale is not realistic for a new channel; the blueprint therefore proposes a smaller original format."
        )
    notes = [base_note]
    if cue_count:
        notes.append(f"High-budget title cue penalty: −{int(penalty)}.")
    return clamp(base - penalty, 5, 95), notes, negatives


def _blueprint_hint(focal: dict[str, Any], longs: list[dict[str, Any]]) -> dict[str, Any]:
    """Quick dominant archetype before full blueprint construction."""
    from .blueprint import _dominant_archetype  # local import avoids a public cycle

    return _dominant_archetype(longs or [focal], focal)


def score_analysis(
    channel: dict[str, Any],
    stats: dict[str, Any],
    focal: dict[str, Any],
    longs: list[dict[str, Any]],
    shorts: list[dict[str, Any]],
    competitors: dict[str, Any],
) -> dict[str, Any]:
    long_count = stats.get("long_sample", 0)
    short_count = stats.get("short_sample", 0)
    sample_count = max(long_count, short_count) if focal.get("is_short") else long_count

    # ---- Demand components -------------------------------------------------------------
    momentum_score = float(stats.get("momentum_score") or 50)
    ratio = stats.get("momentum_ratio")
    reliable = bool(stats.get("momentum_reliable"))
    if ratio is not None and reliable:
        momentum_detail = (
            f"Recent uploads median {format_count(stats.get('recent_median_views'))} vs "
            f"{format_count(stats.get('older_median_views'))} for the previous block ({ratio:.2f}×)."
        )
    elif ratio is not None and not reliable:
        momentum_detail = "Channel sample is too small to call momentum reliably; neutral placeholder used."
    else:
        momentum_detail = "Not enough dated uploads to compare recent and older performance; neutral placeholder used."

    outlier_mult = focal.get("outlier_multiple")
    outlier_basis = focal.get("outlier_basis")
    if outlier_mult is not None:
        outlier_score = clamp(50.0 + 22.0 * log2_safe(outlier_mult), 0, 100)
        if outlier_basis == "velocity":
            outlier_detail = (
                f"Focal is at {outlier_mult:.2f}× the recent peer pace: about {format_count(focal.get('views_per_day'))} "
                f"views/day vs a {format_count(focal.get('baseline_value'))} views/day peer median."
            )
            outlier_peer_label = "recent peer pace"
        else:
            outlier_detail = (
                f"Focal has {format_count(focal.get('views'))} views vs a peer median of "
                f"{format_count(focal.get('baseline_value') if focal.get('baseline_value') is not None else focal.get('baseline_median_views'))} "
                f"({outlier_mult:.2f}× cumulative views; peer upload ages unavailable)."
            )
            outlier_peer_label = "channel peer median"
    else:
        outlier_score = 50.0
        outlier_detail = "Not enough peer videos to compute an outlier multiple; neutral placeholder used."
        outlier_peer_label = "channel peer median"

    comp_score = float(competitors.get("validation_score") or 0)
    comp_detail = competitors.get("validation_detail") or "Competitor validation unavailable."

    rec_score, rec_detail = _recency_component(focal.get("age_days"))
    if not focal.get("is_short") and focal.get("views_per_day"):
        rec_detail += f" Current velocity: about {format_count(focal['views_per_day'])} views/day."

    demand_components = [
        {"key": "momentum", "label": "Channel momentum", "score": round(momentum_score, 1), "weight": 0.28, "detail": momentum_detail},
        {"key": "outlier", "label": "Outlier strength", "score": round(outlier_score, 1), "weight": 0.27, "detail": outlier_detail},
        {"key": "competitors", "label": "Competitor validation", "score": round(comp_score, 1), "weight": 0.30, "detail": comp_detail},
        {"key": "recency", "label": "Freshness", "score": round(rec_score, 1), "weight": 0.15, "detail": rec_detail},
    ]
    demand = round(sum(c["score"] * c["weight"] for c in demand_components), 1)

    # ---- Opportunity components --------------------------------------------------------
    # Only lookalikes that found an audience count as real saturation. Tiny copycat/spam
    # uploads are logged as noise with a much smaller penalty.
    near_ident = int(competitors.get("near_identical_fresh_traction") or 0)
    meaningful_direct = int(competitors.get("fresh_direct_traction_count") or 0)
    junk_near = int(competitors.get("junk_near_identical_fresh") or 0)
    saturation = clamp(
        95.0 * math.exp(-0.35 * near_ident)
        - 4.0 * max(0, meaningful_direct - near_ident)
        - min(10.0, 1.5 * junk_near),
        15,
        95,
    )
    sat_bits: list[str] = []
    if near_ident:
        sat_bits.append(f"{near_ident} near-identical fresh title(s) with traction are already circulating in the last {FRESH_WINDOW_DAYS} days.")
    else:
        sat_bits.append("No near-identical fresh title with real traction was found.")
    if meaningful_direct > near_ident:
        sat_bits.append(f"{meaningful_direct} fresh upload(s) overlap strongly on the same concept.")
    if junk_near:
        sat_bits.append(f"{junk_near} tiny lookalike upload(s) under {format_count(competitors.get('traction_min_views') or 1000)} views were treated as copycat noise, not demand.")
    if near_ident or meaningful_direct:
        sat_bits.append("A visibly different angle and title are mandatory.")
    saturation_detail = " ".join(sat_bits)

    feasibility, feas_notes, feas_negatives = _feasibility(focal, stats)
    hint_group = shorts if focal.get("is_short") else longs
    dominant = _blueprint_hint(focal, hint_group or longs or shorts)
    arch_key = dominant.get("key", "default")
    originality = clamp(90.0 - 8.0 * near_ident - 4.0 * meaningful_direct - min(8.0, 0.5 * junk_near), 15, 95)
    if arch_key in {"interactive", "curiosity", "howto", "list"}:
        originality = clamp(originality + 4.0, 15, 96)
        arch_note = f"The '{dominant.get('name')}' mechanic is format-level and easy to re-express with an original topic."
    elif arch_key in {"money", "stunt"}:
        arch_note = f"The '{dominant.get('name')}' mechanic is proven but execution-heavy; differentiate through constraints, not budget."
    else:
        arch_note = f"The '{dominant.get('name')}' mechanic can be re-expressed with a new subject and script."
    orig_detail = arch_note + (" Fewer copies means more room to own the angle." if near_ident < 2 else " Many copies mean you need a visibly different premise.")

    opportunity_components = [
        {"key": "saturation", "label": "Angle headroom (saturation)", "score": round(saturation, 1), "weight": 0.40, "detail": saturation_detail},
        {"key": "feasibility", "label": "Production feasibility", "score": round(feasibility, 1), "weight": 0.35, "detail": " ".join(feas_notes)},
        {"key": "originality", "label": "Originality headroom", "score": round(originality, 1), "weight": 0.25, "detail": orig_detail},
    ]
    opportunity = round(sum(c["score"] * c["weight"] for c in opportunity_components), 1)

    # ---- Confidence components ---------------------------------------------------------
    sample_conf = clamp(min(1.0, sample_count / 15.0) * 100.0, 20, 100)
    age_conf = 100.0 if focal.get("age_days") is not None else 35.0
    fresh_count = int(competitors.get("fresh_count") or 0)
    fresh_traction_count = int(competitors.get("fresh_traction_count") or 0)
    relevant_count = int(competitors.get("relevant_count") or 0)
    if competitors.get("error"):
        comp_conf = 10.0
        comp_conf_detail = "Competitor search failed; confidence is reduced."
    elif fresh_traction_count >= 2:
        comp_conf = 100.0
        comp_conf_detail = f"{fresh_traction_count} fresh relevant competitors with traction give a usable external demand signal."
    elif fresh_count > 0:
        comp_conf = 68.0
        comp_conf_detail = f"{fresh_count} fresh relevant upload(s) found, but few have traction; the fresh signal is thin."
    elif relevant_count > 0:
        comp_conf = 55.0
        comp_conf_detail = f"{relevant_count} relevant competitor(s) found, but none is fresh."
    elif competitors.get("search_result_count", 0) >= 5:
        comp_conf = 55.0
        comp_conf_detail = "Search worked and found no relevant fresh lookalikes — a clean but thin external signal."
    else:
        comp_conf = 30.0
        comp_conf_detail = "Very few search results, so the external signal is weak."
    checks = [
        focal.get("views") is not None,
        focal.get("duration_sec") is not None,
        focal.get("baseline_median_views") is not None,
        channel.get("subscribers") is not None,
    ]
    completeness = 25.0 * sum(1 for c in checks if c)
    confidence_components = [
        {"key": "sample", "label": "Channel sample size", "score": round(sample_conf, 1), "weight": 0.30, "detail": f"{sample_count} recent upload(s) with public view counts analysed."},
        {"key": "age", "label": "Upload age known", "score": round(age_conf, 1), "weight": 0.25, "detail": "Exact upload age available." if focal.get("age_days") is not None else "Upload date is hidden for this listing; recency and velocity are less certain."},
        {"key": "competitor_sample", "label": "Competitor sample", "score": round(comp_conf, 1), "weight": 0.25, "detail": comp_conf_detail},
        {"key": "completeness", "label": "Metric completeness", "score": round(completeness, 1), "weight": 0.20, "detail": f"{sum(1 for c in checks if c)} of 4 key inputs available (views, duration, peer baseline, subscriber count)."},
    ]
    # Public metadata alone can never be fully certain: cap confidence at 92/100.
    confidence = min(92.0, round(sum(c["score"] * c["weight"] for c in confidence_components), 1))

    # ---- Verdict -----------------------------------------------------------------------
    demand_i, opp_i, conf_i = int(round(demand)), int(round(opportunity)), int(round(confidence))
    demand_level = "Strong" if demand >= 65 else "Moderate" if demand >= 50 else "Weak"
    if demand >= 65 and opportunity >= 55 and confidence >= 50:
        code = "GO"
        headline = "GO — validated demand, buildable gap"
        action = "Approve an original remake"
        summary = (
            f"Demand is {demand_level.lower()} ({demand_i}/100): fresh competitor activity and the focal video's performance both point to a live audience. "
            f"Opportunity ({opp_i}/100) is workable if you follow the original blueprint and do not copy the source production."
        )
    elif demand >= 65 and opportunity < 55:
        code = "WATCH"
        headline = "WATCH — demand is real, but this format is hard to make yours"
        action = "Reduce scope before producing"
        summary = (
            f"Demand is strong ({demand_i}/100), but opportunity is only {opp_i}/100: the premise is costly, saturated or both. "
            "Use the blueprint's smaller original formats instead of attempting a literal reproduction."
        )
    elif confidence < 45 or (confidence < 55 and demand >= 50):
        code = "WATCH"
        headline = "WATCH — promising signal, evidence is still thin"
        action = "Re-scan with deeper data"
        summary = (
            f"Demand reads {demand_i}/100 but confidence is only {conf_i}/100. "
            "There is not enough fresh, complete evidence for a confident production decision yet; re-scan the channel in 2–3 days or supply a specific fresh video URL."
        )
    elif demand < 50:
        code = "NO-GO"
        headline = "NO-GO — demand is not validated right now"
        action = "Try a different concept"
        summary = (
            f"Demand is weak ({demand_i}/100): competitors are not validating this concept recently and/or the focal video is underperforming or stale. "
            "Do not spend production budget on this concept now."
        )
    else:
        code = "WATCH"
        headline = "WATCH — decent demand, weak opportunity fit"
        action = "Refine the angle"
        summary = (
            f"Demand is moderate ({demand_i}/100) but opportunity is {opp_i}/100. "
            "The concept may work with a narrower, cheaper and more original angle — or wait for stronger evidence."
        )

    # ---- Reasons -----------------------------------------------------------------------
    reasons: list[dict[str, str]] = []
    if fresh_traction_count >= 1:
        kind = "positive" if comp_score >= 55 else "neutral"
        reasons.append({
            "kind": kind,
            "title": f"Competitors are active: {fresh_traction_count} fresh upload(s) with traction",
            "detail": comp_detail,
        })
    elif fresh_count >= 1:
        reasons.append({
            "kind": "neutral",
            "title": f"{fresh_count} fresh lookalike upload(s) exist, but none has traction yet",
            "detail": comp_detail,
        })
    else:
        reasons.append({
            "kind": "negative",
            "title": "No fresh competitor validation found",
            "detail": competitors.get("freshness_label") or comp_detail,
        })
    if outlier_mult is not None:
        kind = "positive" if outlier_mult >= 1.5 else "negative" if outlier_mult < 0.85 else "neutral"
        reasons.append({
            "kind": kind,
            "title": f"Focal video is at {outlier_mult:.2f}× the {outlier_peer_label}",
            "detail": outlier_detail,
        })
    if ratio is not None and reliable:
        kind = "positive" if ratio >= 1.15 else "negative" if ratio <= 0.85 else "neutral"
        reasons.append({
            "kind": kind,
            "title": f"Recent uploads are at {ratio:.2f}× the previous block's median",
            "detail": momentum_detail,
        })
    else:
        reasons.append({"kind": "neutral", "title": "Channel momentum is inconclusive", "detail": momentum_detail})
    reasons.append({"kind": "positive" if rec_score >= 72 else "negative" if rec_score < 42 else "neutral", "title": f"Freshness: {format_age(focal.get('age_days'))}", "detail": rec_detail})
    if near_ident >= 2:
        reasons.append({"kind": "negative", "title": f"{near_ident} near-identical fresh titles with traction are already circulating", "detail": saturation_detail})
    elif near_ident == 1:
        reasons.append({"kind": "neutral", "title": "One near-identical fresh title with traction exists", "detail": saturation_detail})
    else:
        reasons.append({"kind": "positive", "title": "No near-identical fresh title with real traction", "detail": saturation_detail})
    reasons.append({
        "kind": "positive" if feasibility >= 70 else "negative" if feasibility < 45 else "neutral",
        "title": f"Production feasibility: {int(round(feasibility))}/100",
        "detail": " ".join(feas_notes) + ((" " + " ".join(feas_negatives)) if feas_negatives else ""),
    })
    reasons.append({
        "kind": "neutral",
        "title": f"Evidence confidence: {conf_i}/100",
        "detail": f"Based on {sample_count} channel upload(s) and {competitors.get('search_result_count', 0)} competitor search result(s). Public metrics only — no retention or private analytics.",
    })

    risk_flags: list[str] = []
    if near_ident >= 2:
        risk_flags.append("Several near-identical recent titles exist — your premise and title must be clearly different.")
    if high_budget_detected := bool(HIGH_BUDGET_RE.search(focal.get("title", ""))):
        risk_flags.append("The source premise signals high production cost; do not attempt a literal budget copy.")
    if focal.get("age_days") is None:
        risk_flags.append("Upload age could not be determined for this listing; freshness is estimated neutrally.")
    elif focal["age_days"] > 60:
        risk_flags.append("The focal video is no longer fresh; use its format as a structural signal, not as a live trend.")
    if focal.get("is_short") and focal.get("duration_sec") is None:
        risk_flags.append("Shorts duration is not shown in channel listings; runtime must be measured from the specific Short URL if needed.")
    risk_flags.append("Structure-only analysis: never reuse the source video's footage, audio, voice, thumbnail, branding or script.")

    if code == "GO":
        next_actions = [
            "Open the structural blueprint and choose one original concept.",
            "Write a fresh script from the beat sheet — not from the source transcript.",
            "Produce a 35–55s or 7–9 minute original cut according to the suggested runtime.",
            "Run an originality check before publishing.",
        ]
    elif code == "WATCH":
        if demand >= 65 and opportunity < 55:
            next_actions = [
                "Demand is real, but do not clone the source premise, title or production scale.",
                "Use one of the reduced-scope original concepts in the blueprint and change the angle visibly.",
                "Re-check competitive titles after choosing your new angle so the upload is distinct.",
            ]
        elif confidence < 55:
            next_actions = [
                "Re-scan this channel in 2–3 days, or submit a newer specific video URL.",
                "Supply the exact Short/video URL when listing data hides upload age or duration.",
                "Do not start full production until confidence improves.",
            ]
        else:
            next_actions = [
                "Refine the angle using the blueprint's original concepts.",
                "Choose a narrower, cheaper premise before committing production time.",
                "Re-scan if the focal video is older than 30 days.",
            ]
    else:
        next_actions = [
            "Do not produce this concept now.",
            "Submit a different channel or a fresher video URL.",
            "Look for a narrower concept with at least two fresh relevant competitor uploads.",
        ]

    return {
        "scores": {
            "demand": {"score": demand_i, "level": demand_level, "components": demand_components},
            "opportunity": {"score": opp_i, "components": opportunity_components},
            "confidence": {"score": conf_i, "components": confidence_components},
        },
        "verdict": {
            "code": code,
            "headline": headline,
            "action": action,
            "summary": summary,
            "demand_score": demand_i,
            "demand_level": demand_level,
            "opportunity_score": opp_i,
            "confidence_score": conf_i,
            "reasons": reasons,
            "risk_flags": risk_flags,
            "next_actions": next_actions,
        },
        "meta": {
            "fresh_window_days": FRESH_WINDOW_DAYS,
            "scoring": "demand = 28% momentum + 27% outlier + 30% competitor validation + 15% freshness; opportunity = 40% angle headroom + 35% feasibility + 25% originality; confidence = sample/age/competitor/completeness blend.",
            "generated_at": now_iso(),
            "methodology": "metadata-v1 (public channel pages, watch page, public search results; deterministic scoring; no LLM tokens used)",
        },
    }
