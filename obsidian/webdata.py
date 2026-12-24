"""Public YouTube data collector.

Reads public channel/video pages and search result pages without an API key.
No third-party video or audio is downloaded here: metadata only.
An official YouTube Data API adapter can replace this collector later without
changing the analysis layer.
"""

from __future__ import annotations

import re
import urllib.parse
from datetime import datetime, timezone
from typing import Any

from .util import (
    FetchError,
    clean_text,
    extract_json_object,
    http_get_text,
    node_text,
    now_utc,
    parse_age_days,
    parse_count,
    parse_duration_sec,
    parse_iso_age_days,
    parse_label_counts,
    walk,
)


class UnsupportedInput(ValueError):
    """The supplied query is not a supported YouTube URL, handle or channel name."""


_VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
_DURATION_TEXT_RE = re.compile(r"^\d{1,2}:\d{2}(?::\d{2})?$")
_CHANNEL_ID_RE = re.compile(r"^UC[A-Za-z0-9_-]{20,24}$")
_RESERVED_FIRST = {"watch", "shorts", "results", "feed", "playlist", "hashtag", "live", "embed"}


def _thumb(video_id: str) -> str:
    return f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"


def _is_youtube_host(host: str) -> bool:
    return host in {"youtube.com", "youtu.be", "youtube-nocookie.com"}


def _parse_video_id(url: str) -> str | None:
    try:
        parsed = urllib.parse.urlparse(url if "://" in url else "https://" + url)
    except ValueError:
        return None
    host = parsed.netloc.lower().replace("www.", "").replace("m.", "")
    if not _is_youtube_host(host):
        return None
    if host == "youtu.be":
        vid = parsed.path.strip("/").split("/")[0]
        return vid if _VIDEO_ID_RE.match(vid) else None
    parts = [p for p in parsed.path.split("/") if p]
    if not parts:
        return None
    if parts[0] == "watch":
        vid = (urllib.parse.parse_qs(parsed.query).get("v") or [""])[0]
        return vid if _VIDEO_ID_RE.match(vid) else None
    if parts[0] in {"shorts", "live", "embed", "v"} and len(parts) >= 2:
        return parts[1] if _VIDEO_ID_RE.match(parts[1]) else None
    return None


def _channel_base_from_url(url: str) -> str | None:
    candidate = url.strip()
    if not candidate.startswith("http"):
        candidate = "https://" + candidate.lstrip("/")
    try:
        parsed = urllib.parse.urlparse(candidate)
    except ValueError:
        return None
    host = parsed.netloc.lower().replace("www.", "").replace("m.", "")
    if host != "youtube.com":
        return None
    parts = [p for p in parsed.path.split("/") if p]
    if not parts:
        return None
    first = parts[0]
    if first.startswith("@"):
        return f"https://www.youtube.com/{first}"
    if first in {"channel", "c", "user"} and len(parts) >= 2:
        return f"https://www.youtube.com/{first}/{parts[1]}"
    if first not in _RESERVED_FIRST and len(parts) == 1 and not _VIDEO_ID_RE.match(first):
        # Legacy custom channel URL, e.g. youtube.com/SomeOldChannel
        return f"https://www.youtube.com/{first}"
    return None


def normalize_channel_url(url: str) -> str:
    base = _channel_base_from_url(url)
    if not base:
        raise UnsupportedInput(f"Not a recognisable YouTube channel URL: {url}")
    return base


def resolve_input(query: str) -> dict[str, Any]:
    """Resolve a video URL, channel URL/handle, channel ID or channel name."""
    raw = clean_text(query)
    if not raw:
        raise UnsupportedInput("Provide a YouTube video URL, channel URL, @handle or channel name.")
    vid = _parse_video_id(raw)
    if vid:
        return {"type": "video", "video_id": vid, "url": f"https://www.youtube.com/watch?v={vid}", "query": raw}
    channel_url = _channel_base_from_url(raw)
    if channel_url:
        return {"type": "channel", "url": channel_url, "query": raw}
    if raw.startswith("@"):
        return {"type": "channel", "url": f"https://www.youtube.com/{raw.split()[0]}", "query": raw}
    if _CHANNEL_ID_RE.match(raw):
        return {"type": "channel", "url": f"https://www.youtube.com/channel/{raw}", "query": raw}
    if raw.startswith("http://") or raw.startswith("https://") or "youtube.com" in raw.lower() or "youtu.be" in raw.lower():
        raise UnsupportedInput(f"Unsupported YouTube URL: {raw}")
    # Plain channel name: use YouTube's channel-filtered public search.
    hit = search_channel(raw)
    if hit:
        return {
            "type": "channel",
            "url": hit["url"],
            "query": raw,
            "resolved_from": "channel_search",
            "resolved_title": hit.get("title"),
        }
    raise UnsupportedInput(f"Could not resolve a YouTube channel for: {raw}")


# --------------------------------------------------------------------------------------
# Parsing helpers
# --------------------------------------------------------------------------------------


def _metadata_row_parts(metadata_view_model: dict[str, Any]) -> list[list[dict[str, Any]]]:
    rows = []
    for row in metadata_view_model.get("metadataRows", []) or []:
        parts = row.get("metadataParts", []) or []
        if parts:
            rows.append(parts)
    return rows


def _part_text(part: dict[str, Any]) -> str:
    return node_text(part.get("text")) or clean_text(part.get("accessibilityLabel"))


def _parse_lockup_video(lv: dict[str, Any]) -> dict[str, Any] | None:
    """Parse the modern lockupViewModel used on channel video tabs."""
    content_id = lv.get("contentId") or ""
    md = lv.get("metadata", {}).get("lockupMetadataViewModel", {}) or {}
    title = clean_text(node_text(md.get("title")))
    if not title or not _VIDEO_ID_RE.match(content_id):
        return None
    rows = _metadata_row_parts(md.get("metadata", {}).get("contentMetadataViewModel", {}) or {})
    views = None
    age_text = ""
    age_days = None
    flat_parts = [p for row in rows for p in row]
    for part in flat_parts:
        label = clean_text(part.get("accessibilityLabel"))
        text = _part_text(part)
        if views is None and ("view" in label.lower() or "watching" in label.lower()):
            views = parse_count(label or text)
        if age_days is None and "ago" in (label + " " + text).lower():
            age_days = parse_age_days(label or text)
            age_text = text or label
    if views is None and flat_parts:
        views = parse_count(_part_text(flat_parts[0]))
    if age_days is None and len(flat_parts) >= 2:
        age_text = age_text or _part_text(flat_parts[1])
        age_days = parse_age_days(age_text)
    duration_text = ""
    for badge in walk(lv.get("contentImage", {}), "thumbnailBadgeViewModel"):
        text = clean_text(badge.get("text"))
        if _DURATION_TEXT_RE.match(text) or text.upper() == "LIVE":
            duration_text = text
            break
    if not duration_text:
        for badge in walk(lv.get("contentImage", {}), "thumbnailOverlayTimeStatusRenderer"):
            text = node_text(badge.get("text"))
            if _DURATION_TEXT_RE.match(text) or text.upper() == "LIVE":
                duration_text = text
                break
    duration_sec = parse_duration_sec(duration_text) if duration_text else None
    return {
        "id": content_id,
        "title": title,
        "url": f"https://www.youtube.com/watch?v={content_id}",
        "thumbnail": _thumb(content_id),
        "format": "long",
        "is_short": False,
        "views": views,
        "age_days": age_days,
        "age_text": age_text,
        "duration_sec": duration_sec,
        "duration_text": duration_text,
        "is_live": duration_text.upper() == "LIVE",
    }


def _parse_video_renderer(v: dict[str, Any]) -> dict[str, Any] | None:
    """Fallback for classic videoRenderer items (search pages, older channel pages)."""
    content_id = v.get("videoId") or ""
    title = node_text(v.get("title"))
    if not title or not _VIDEO_ID_RE.match(content_id):
        return None
    views_text = node_text(v.get("viewCountText"))
    age_text = node_text(v.get("publishedTimeText"))
    duration_text = node_text(v.get("lengthText"))
    thumbnails = (v.get("thumbnail") or {}).get("thumbnails") or []
    thumb = thumbnails[-1].get("url") if thumbnails else _thumb(content_id)
    return {
        "id": content_id,
        "title": title,
        "url": f"https://www.youtube.com/watch?v={content_id}",
        "thumbnail": thumb,
        "format": "long",
        "is_short": False,
        "views": parse_count(views_text),
        "age_days": parse_age_days(age_text),
        "age_text": age_text,
        "duration_sec": parse_duration_sec(duration_text),
        "duration_text": duration_text,
        "is_live": duration_text.upper() == "LIVE",
    }


def _parse_shorts_lockup(sl: dict[str, Any]) -> dict[str, Any] | None:
    entity_id = clean_text(sl.get("entityId"))
    video_id = entity_id.rsplit("-", 1)[-1] if entity_id else ""
    if not _VIDEO_ID_RE.match(video_id):
        for tap in walk(sl.get("onTap", {}), "reelWatchEndpoint"):
            video_id = tap.get("videoId") or ""
            break
    if not _VIDEO_ID_RE.match(video_id):
        return None
    overlay = sl.get("overlayMetadata", {}) or {}
    title = clean_text(node_text(overlay.get("primaryText")))
    view_text = ""
    second = overlay.get("secondRow", {}) or {}
    for part in second.get("metadataParts", []) or []:
        view_text = _part_text(part)
        if view_text:
            break
    views = parse_count(view_text)
    if views is None:
        views = parse_count(clean_text(sl.get("accessibilityText")))
    thumb = f"https://i.ytimg.com/vi/{video_id}/frame0.jpg"
    for source in walk(sl.get("thumbnailViewModel", {}), "sources"):
        if isinstance(source, list) and source and isinstance(source[0], dict) and source[0].get("url"):
            thumb = source[0]["url"]
            break
    return {
        "id": video_id,
        "title": title or clean_text(sl.get("accessibilityText")).split(",")[0] or video_id,
        "url": f"https://www.youtube.com/shorts/{video_id}",
        "thumbnail": thumb,
        "format": "short",
        "is_short": True,
        "views": views,
        "age_days": None,
        "age_text": "",
        "duration_sec": None,
        "duration_text": "",
        "is_live": False,
    }


def _parse_channel_meta(initial: dict[str, Any]) -> dict[str, Any]:
    meta = initial.get("metadata", {}).get("channelMetadataRenderer", {}) or {}
    header = next(walk(initial, "pageHeaderViewModel"), None) or {}
    title = clean_text(meta.get("title"))
    handle = ""
    subscribers = None
    video_count = None
    description = clean_text(meta.get("description"))

    header_meta = header.get("metadata", {}).get("contentMetadataViewModel", {}) or {}
    header_rows = _metadata_row_parts(header_meta)
    flat_parts = [p for row in header_rows for p in row]
    for part in flat_parts:
        text = _part_text(part)
        label = clean_text(part.get("accessibilityLabel"))
        if not handle and text.startswith("@"):
            handle = text
        subs, vids = parse_label_counts(label or text)
        if subscribers is None and subs is not None:
            subscribers = subs
        if video_count is None and vids is not None:
            video_count = vids
        if "subscriber" in (label + " " + text).lower():
            subs2, vids2 = parse_label_counts((label + " " + text))
            subscribers = subscribers if subscribers is not None else subs2
            video_count = video_count if video_count is not None else vids2
    if not description:
        desc_node = header.get("description", {})
        for key in ("descriptionPreviewViewModel", "description"):
            if isinstance(desc_node, dict) and key in desc_node:
                description = clean_text(node_text(desc_node[key].get("description") if isinstance(desc_node[key], dict) else desc_node[key]))
    avatar = ""
    for source in walk(header.get("image", {}), "sources"):
        if isinstance(source, list) and source and isinstance(source[0], dict) and source[0].get("url"):
            avatar = source[0]["url"]
            break
    if not avatar:
        thumbs = (meta.get("avatar") or {}).get("thumbnails") or []
        if thumbs:
            avatar = thumbs[-1].get("url", "")
    vanity = clean_text(meta.get("vanityChannelUrl"))
    if not handle and vanity:
        m = re.search(r"@[\w.\-]+", vanity)
        handle = m.group(0) if m else ""
    return {
        "id": clean_text(meta.get("externalId")),
        "title": title or clean_text(header.get("title", {}).get("dynamicTextViewModel", {}).get("text", {}).get("content")),
        "handle": handle,
        "url": f"https://www.youtube.com/channel/{meta.get('externalId')}" if meta.get("externalId") else vanity,
        "vanity_url": vanity,
        "avatar": avatar,
        "description": description,
        "subscribers": subscribers,
        "video_count": video_count,
    }


def _parse_channel_tab(initial: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    videos: list[dict[str, Any]] = []
    seen: set[str] = set()
    for lv in walk(initial, "lockupViewModel"):
        if lv.get("contentType") not in (None, "LOCKUP_CONTENT_TYPE_VIDEO"):
            continue
        parsed = _parse_lockup_video(lv)
        if parsed and parsed["id"] not in seen:
            seen.add(parsed["id"])
            videos.append(parsed)
    if not videos:
        for vr in walk(initial, "videoRenderer"):
            parsed = _parse_video_renderer(vr)
            if parsed and parsed["id"] not in seen:
                seen.add(parsed["id"])
                videos.append(parsed)
    shorts: list[dict[str, Any]] = []
    seen_shorts: set[str] = set()
    for sl in walk(initial, "shortsLockupViewModel"):
        parsed = _parse_shorts_lockup(sl)
        if parsed and parsed["id"] not in seen_shorts:
            seen_shorts.add(parsed["id"])
            shorts.append(parsed)
    return videos, shorts


# --------------------------------------------------------------------------------------
# Public fetch methods
# --------------------------------------------------------------------------------------


def fetch_channel(channel_url: str, tabs: tuple[str, ...] = ("videos", "shorts")) -> dict[str, Any]:
    base = normalize_channel_url(channel_url)
    meta: dict[str, Any] = {}
    videos: list[dict[str, Any]] = []
    shorts: list[dict[str, Any]] = []
    errors: list[str] = []

    for tab in tabs:
        url = f"{base}/{tab}"
        try:
            html = http_get_text(url, timeout=30, retries=1)
        except FetchError as exc:
            errors.append(str(exc))
            continue
        initial = extract_json_object(html, "var ytInitialData =")
        if initial is None:
            errors.append(f"No ytInitialData on {url}")
            continue
        meta_candidate = _parse_channel_meta(initial)
        if not meta:
            meta = meta_candidate
        else:
            for key in ("subscribers", "video_count", "description", "avatar", "handle", "id", "title"):
                if meta.get(key) in (None, "") and meta_candidate.get(key) not in (None, ""):
                    meta[key] = meta_candidate[key]
        found_videos, found_shorts = _parse_channel_tab(initial)
        if found_videos and not videos:
            videos = found_videos
        if found_shorts and not shorts:
            shorts = found_shorts

    if not meta and not videos:
        raise FetchError(f"Could not read channel page: {base} ({'; '.join(errors) or 'empty page'})")

    meta.setdefault("id", "")
    meta.setdefault("title", "")
    meta.setdefault("handle", "")
    meta.setdefault("avatar", "")
    meta.setdefault("description", "")
    meta.setdefault("subscribers", None)
    meta.setdefault("video_count", None)
    if meta.get("vanity_url"):
        meta["url"] = meta["vanity_url"]
    elif not meta.get("url"):
        meta["url"] = base
    meta["channel_url"] = base
    meta["videos"] = videos
    meta["shorts"] = shorts
    meta["fetch_warnings"] = errors
    return meta


_DATE_LABEL_RE = re.compile(r"([A-Z][a-z]{2,8})\s+(\d{1,2}),?\s+(\d{4})")


def _age_from_date_label(text: str) -> tuple[float | None, str]:
    """Parse absolute YouTube date labels such as 'Dec 19, 2026' or 'Premiered Dec 19, 2026'."""
    t = clean_text(text)
    m = _DATE_LABEL_RE.search(t)
    if not m:
        return None, ""
    for fmt in ("%b %d %Y", "%B %d %Y"):
        try:
            dt = datetime.strptime(f"{m.group(1)} {m.group(2)} {m.group(3)}", fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        return round(max(0.0, (now_utc() - dt).total_seconds() / 86400.0), 3), dt.date().isoformat()
    return None, ""


def _video_from_player(video_id: str, url: str, player: dict[str, Any], html: str) -> dict[str, Any]:
    details = player.get("videoDetails", {}) or {}
    micro = (player.get("microformat", {}) or {}).get("playerMicroformatRenderer", {}) or {}
    publish_date = micro.get("publishDate") or micro.get("uploadDate")
    age_days = parse_iso_age_days(publish_date) if publish_date else None
    duration_sec = parse_duration_sec(details.get("lengthSeconds"))
    is_short = "/shorts/" in clean_text(micro.get("urlCanonical")) or (duration_sec is not None and duration_sec <= 180 and "/shorts/" in html[:200000])
    channel_id = clean_text(details.get("channelId") or micro.get("externalChannelId"))
    channel_url = f"https://www.youtube.com/channel/{channel_id}" if channel_id else ""
    return {
        "id": video_id,
        "title": clean_text(details.get("title")),
        "url": url,
        "thumbnail": _thumb(video_id),
        "format": "short" if is_short else "long",
        "is_short": is_short,
        "views": parse_count(details.get("viewCount")),
        "age_days": age_days,
        "age_text": "",
        "published_at": clean_text(publish_date),
        "duration_sec": duration_sec,
        "duration_text": "",
        "channel_id": channel_id,
        "channel_title": clean_text(details.get("author") or micro.get("ownerChannelName")),
        "channel_url": channel_url,
        "category": clean_text(micro.get("category")),
        "description": clean_text(details.get("shortDescription")),
        "is_live": bool(details.get("isLiveContent")),
    }


def _video_from_initial(video_id: str, url: str, initial: dict[str, Any], html: str) -> dict[str, Any] | None:
    """Build video metadata from ``ytInitialData`` when the player is bot-gated.

    GitHub Actions / datacenter IPs often receive ``LOGIN_REQUIRED`` (bot check)
    from the player endpoint while the public watch page still exposes title,
    views, publish date, owner and description in ``ytInitialData``.
    """
    primary = next(walk(initial, "videoPrimaryInfoRenderer"), None) or {}
    secondary = next(walk(initial, "videoSecondaryInfoRenderer"), None) or {}
    if not isinstance(primary, dict):
        primary = {}
    if not isinstance(secondary, dict):
        secondary = {}
    title = node_text(primary.get("title"))
    view_renderer = (primary.get("viewCount") or {}).get("videoViewCountRenderer", {}) if isinstance(primary.get("viewCount"), dict) else {}
    views_text = (
        node_text(view_renderer.get("viewCount"))
        or node_text(view_renderer.get("originalViewCount"))
        or node_text(view_renderer.get("shortViewCount"))
    )
    views = parse_count(views_text)
    date_text = node_text(primary.get("dateText"))
    rel_text = node_text(primary.get("relativeDateText"))
    age_days, published_at = _age_from_date_label(date_text)
    if age_days is None:
        age_days = parse_age_days(date_text) or parse_age_days(rel_text)
    if not title and views is None:
        return None

    owner = ((secondary.get("owner") or {}).get("videoOwnerRenderer") or {}) if isinstance(secondary.get("owner"), dict) else {}
    if not isinstance(owner, dict):
        owner = {}
    channel_title = node_text(owner.get("title"))
    channel_id = ""
    for endpoint in walk(owner.get("title", {}), "browseEndpoint"):
        if isinstance(endpoint, dict):
            channel_id = clean_text(endpoint.get("browseId"))
            if channel_id:
                break
    if not channel_id:
        for endpoint in walk(owner, "browseEndpoint"):
            if isinstance(endpoint, dict):
                channel_id = clean_text(endpoint.get("browseId"))
                if channel_id:
                    break
    if not channel_id and channel_title:
        hit = search_channel(channel_title)
        if hit:
            channel_id = hit.get("id") or ""
    channel_url = f"https://www.youtube.com/channel/{channel_id}" if channel_id else ""
    description = node_text(secondary.get("attributedDescription")) or node_text(secondary.get("description"))
    is_short = "/shorts/" in html[:200000]
    return {
        "id": video_id,
        "title": title or video_id,
        "url": url,
        "thumbnail": _thumb(video_id),
        "format": "short" if is_short else "long",
        "is_short": is_short,
        "views": views,
        "age_days": age_days,
        "age_text": "",
        "published_at": published_at or date_text,
        "duration_sec": None,
        "duration_text": "",
        "channel_id": channel_id,
        "channel_title": channel_title,
        "channel_url": channel_url,
        "category": "",
        "description": description,
        "is_live": False,
        "player_gated": True,
    }


def fetch_video(video_id: str) -> dict[str, Any]:
    """Fetch public metadata for a single video via its watch page."""
    if not _VIDEO_ID_RE.match(video_id or ""):
        raise UnsupportedInput(f"Invalid video id: {video_id}")
    url = f"https://www.youtube.com/watch?v={video_id}"
    html = http_get_text(url, timeout=30, retries=1)
    player = extract_json_object(html, "var ytInitialPlayerResponse =")
    initial = extract_json_object(html, "var ytInitialData =")
    playability = (player.get("playabilityStatus", {}) if isinstance(player, dict) else {}) or {}
    if isinstance(player, dict) and playability.get("status") in (None, "OK"):
        return _video_from_player(video_id, url, player, html)
    if isinstance(initial, dict):
        fallback = _video_from_initial(video_id, url, initial, html)
        if fallback:
            return fallback
    if not isinstance(player, dict) and not isinstance(initial, dict):
        raise FetchError(f"Could not read video page: {url}")
    reason = clean_text(playability.get("reason") or playability.get("status"))
    raise FetchError(f"Video is not publicly playable ({reason or 'no public metadata'}): {url}")


def _search_initial(query: str, sp: str) -> dict[str, Any]:
    params = urllib.parse.urlencode({"search_query": query, "sp": sp})
    url = f"https://www.youtube.com/results?{params}"
    html = http_get_text(url, timeout=30, retries=1)
    initial = extract_json_object(html, "var ytInitialData =")
    if not isinstance(initial, dict):
        raise FetchError("YouTube search page did not contain results data")
    return initial


def search_channel(query: str) -> dict[str, Any] | None:
    """Return the top channel search result for a plain-text channel name."""
    try:
        initial = _search_initial(query, "EgIQAg%3D%3D")
    except FetchError:
        return None
    for ch in walk(initial, "channelRenderer"):
        channel_id = clean_text(ch.get("channelId"))
        title = node_text(ch.get("title"))
        if not channel_id or not title:
            continue
        subs = parse_count(node_text(ch.get("subscriberCountText")))
        vids = parse_count(node_text(ch.get("videoCountText")))
        handle = ""
        for endpoint in walk(ch.get("subscriberCountText", {}), "canonicalBaseUrl"):
            if isinstance(endpoint, str) and endpoint.startswith("@"):
                handle = endpoint
                break
        if not handle:
            for endpoint in walk(ch, "canonicalBaseUrl"):
                if isinstance(endpoint, str) and endpoint.startswith("@"):
                    handle = endpoint
                    break
        return {
            "id": channel_id,
            "title": title,
            "handle": handle,
            "url": f"https://www.youtube.com/channel/{channel_id}",
            "vanity_url": f"https://www.youtube.com/{handle}" if handle else "",
            "subscribers": subs,
            "video_count": vids,
            "description": node_text(ch.get("descriptionSnippet")),
            "avatar": (
                ((ch.get("thumbnail") or {}).get("thumbnails") or [{}])[-1].get("url", "")
            ),
        }
    return None


def search_shorts(query: str, limit: int = 20) -> list[dict[str, Any]]:
    """Return Shorts search results (metadata only).

    Shorts search entries do not expose channel or upload date, so the analyst
    enriches only relevant Shorts from their public watch pages.
    """
    initial = _search_initial(query, "EgIYAQ%3D%3D")
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for sl in walk(initial, "shortsLockupViewModel"):
        parsed = _parse_shorts_lockup(sl)
        if not parsed or parsed["id"] in seen:
            continue
        seen.add(parsed["id"])
        results.append(parsed)
        if len(results) >= limit:
            break
    return results


def search_competitors(query: str, limit: int = 20, short_mode: bool = False) -> list[dict[str, Any]]:
    """Search long-form matches and, for Shorts focal videos, Shorts matches too."""
    results = search_videos(query, limit)
    if short_mode:
        seen = {r["id"] for r in results}
        for item in search_shorts(query, limit):
            if item["id"] not in seen:
                seen.add(item["id"])
                results.append(item)
    return results


def search_videos(query: str, limit: int = 20) -> list[dict[str, Any]]:
    """Return public search results (metadata only) for competitor validation."""
    initial = _search_initial(query, "EgIQAQ%3D%3D")
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for vr in walk(initial, "videoRenderer"):
        parsed = _parse_video_renderer(vr)
        if not parsed or parsed["id"] in seen:
            continue
        seen.add(parsed["id"])
        owner = vr.get("ownerText", {}) or {}
        runs = owner.get("runs") or []
        channel_name = clean_text(runs[0].get("text")) if runs else node_text(owner)
        channel_id = ""
        nav = (runs[0].get("navigationEndpoint") if runs else None) or {}
        channel_id = clean_text((nav.get("browseEndpoint") or {}).get("browseId"))
        channel_url = f"https://www.youtube.com/channel/{channel_id}" if channel_id else ""
        snippet = ""
        snippets = vr.get("detailedMetadataSnippets") or []
        if snippets:
            snippet = node_text((snippets[0].get("snippetText") or {}))
        parsed.update({
            "channel": channel_name,
            "channel_id": channel_id,
            "channel_url": channel_url,
            "description_snippet": snippet,
        })
        results.append(parsed)
        if len(results) >= limit:
            break
    return results
