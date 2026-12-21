"""Pure helpers: parsing, text similarity, dates, HTTP. No third-party dependencies."""

from __future__ import annotations

import gzip
import json
import math
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Iterable, Iterator


class FetchError(RuntimeError):
    """Raised when a public web request cannot be completed."""


DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Cookie": "CONSENT=YES+cb.20220419-08-p0.en+FX+410",
}


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def now_iso() -> str:
    return now_utc().isoformat(timespec="seconds")


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def clamp(value: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, value))


def median(values: Iterable[float]) -> float | None:
    seq = sorted(float(v) for v in values if v is not None)
    if not seq:
        return None
    mid = len(seq) // 2
    if len(seq) % 2:
        return seq[mid]
    return (seq[mid - 1] + seq[mid]) / 2


def mean(values: Iterable[float]) -> float | None:
    seq = [float(v) for v in values if v is not None]
    return sum(seq) / len(seq) if seq else None


def percentile_rank(values: Iterable[float], target: float | None) -> float | None:
    seq = [float(v) for v in values if v is not None]
    if not seq or target is None:
        return None
    below = sum(1 for v in seq if v <= target)
    return round(100.0 * below / len(seq), 1)


def safe_ratio(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator is None or denominator == 0:
        return None
    return float(numerator) / float(denominator)


def log2_safe(value: float | None) -> float:
    if value is None or value <= 0:
        return 0.0
    return math.log2(value)


def log10_safe(value: float | None) -> float:
    if value is None or value <= 0:
        return 0.0
    return math.log10(value)


# --------------------------------------------------------------------------------------
# Counts, ages, durations
# --------------------------------------------------------------------------------------

_COUNT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(k|m|b|t|thousand|million|billion|trillion)?", re.I)
_SUFFIX = {
    "k": 1_000,
    "thousand": 1_000,
    "m": 1_000_000,
    "million": 1_000_000,
    "b": 1_000_000_000,
    "billion": 1_000_000_000,
    "t": 1_000_000_000_000,
    "trillion": 1_000_000_000_000,
}


def parse_count(text: Any) -> int | None:
    """Parse human counts like '61M views', '1.2K', '532 million subscribers' or '61,482,515'."""
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return int(text)
    t = clean_text(text).replace(",", "")
    if not t:
        return None
    if re.search(r"\bno\s+(views|subscribers|videos)\b", t, re.I):
        return 0
    m = _COUNT_RE.search(t)
    if not m:
        return None
    number = float(m.group(1).replace(",", ""))
    suffix = (m.group(2) or "").lower()
    return int(round(number * _SUFFIX.get(suffix, 1)))


def parse_label_counts(text: Any) -> tuple[int | None, int | None]:
    """Extract (subscribers, videos) from accessibility labels such as
    '532 million subscribers, 1K videos' or '1.2M subscribers'."""
    t = clean_text(text)
    subs = vids = None
    ms = re.search(
        r"([\d.,]+\s*(?:k|m|b|t|thousand|million|billion|trillion)?)\s*subscribers?",
        t,
        re.I,
    )
    mv = re.search(
        r"([\d.,]+\s*(?:k|m|b|t|thousand|million|billion|trillion)?)\s*videos?",
        t,
        re.I,
    )
    if ms:
        subs = parse_count(ms.group(1))
    if mv:
        vids = parse_count(mv.group(1))
    return subs, vids


_AGE_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h|days?|d|weeks?|w|months?|mos?|mo|years?|yrs?|y)\s+ago",
    re.I,
)
_AGE_UNIT_DAYS = {
    "s": 1 / 86400,
    "sec": 1 / 86400,
    "second": 1 / 86400,
    "m": 1 / 1440,
    "min": 1 / 1440,
    "minute": 1 / 1440,
    "h": 1 / 24,
    "hr": 1 / 24,
    "hour": 1 / 24,
    "d": 1,
    "day": 1,
    "w": 7,
    "week": 7,
    "mo": 30.44,
    "mos": 30.44,
    "month": 30.44,
    "y": 365.25,
    "yr": 365.25,
    "year": 365.25,
}


def _age_unit_days(unit: str) -> float:
    u = unit.lower()
    if u.endswith("s") and u[:-1] in _AGE_UNIT_DAYS:
        u = u[:-1]
    return _AGE_UNIT_DAYS.get(u, 1.0)


def parse_age_days(text: Any) -> float | None:
    """Parse relative ages like '4d ago', 'Streamed 2 days ago', 'Premiered 1 month ago'."""
    t = clean_text(text)
    if not t:
        return None
    m = _AGE_RE.search(t)
    if not m:
        return None
    value = float(m.group(1))
    unit = _age_unit_days(m.group(2))
    return round(value * unit, 3)


def parse_iso_age_days(value: Any, now: datetime | None = None) -> float | None:
    """Parse an ISO date/datetime into an age in days."""
    if not value:
        return None
    t = clean_text(value)
    try:
        if t.endswith("Z"):
            t = t[:-1] + "+00:00"
        dt = datetime.fromisoformat(t)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    ref = now or now_utc()
    return round(max(0.0, (ref - dt.astimezone(timezone.utc)).total_seconds() / 86400.0), 3)


def parse_duration_sec(text: Any) -> int | None:
    """Parse '23:06', '1:02:03' or numeric seconds into seconds."""
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return int(text)
    t = clean_text(text)
    if not t:
        return None
    if re.fullmatch(r"\d+(\.\d+)?", t):
        return int(float(t))
    if not re.fullmatch(r"\d{1,2}(?::\d{1,2}){1,2}", t):
        return None
    parts = [int(p) for p in t.split(":")]
    seconds = 0
    for p in parts:
        seconds = seconds * 60 + p
    return seconds


def format_duration(seconds: Any) -> str:
    if seconds is None:
        return "—"
    sec = max(0, int(round(float(seconds))))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def format_count(value: Any) -> str:
    if value is None:
        return "—"
    n = float(value)
    sign = "-" if n < 0 else ""
    n = abs(n)
    for threshold, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if n >= threshold:
            scaled = n / threshold
            text = f"{scaled:.1f}".rstrip("0").rstrip(".")
            return f"{sign}{text}{suffix}"
    return f"{sign}{int(round(n))}"


def format_age(age_days: float | None) -> str:
    if age_days is None:
        return "age unknown"
    if age_days < 1:
        hours = max(1, int(round(age_days * 24)))
        return f"{hours}h ago"
    if age_days < 30:
        return f"{age_days:.0f}d ago" if age_days >= 2 else "1d ago"
    if age_days < 365:
        return f"{age_days / 30.44:.1f}mo ago"
    return f"{age_days / 365.25:.1f}y ago"


# --------------------------------------------------------------------------------------
# Text tokens and similarity
# --------------------------------------------------------------------------------------

STOPWORDS = {
    "a", "an", "the", "of", "in", "on", "at", "to", "for", "from", "by", "with", "and",
    "or", "but", "is", "are", "was", "were", "be", "been", "being", "i", "me", "my",
    "we", "our", "you", "your", "he", "she", "it", "its", "they", "them", "their",
    "this", "that", "these", "those", "as", "if", "then", "than", "so", "just",
    "about", "into", "over", "after", "before", "up", "out", "off", "again", "more",
    "most", "very", "can", "will", "would", "could", "should", "do", "does", "did",
    "have", "has", "had", "not", "no", "am", "im", "ive", "id", "ill", "youre",
    "official", "shorts", "short", "subscribe", "episode", "full", "new", "video",
    "youtube", "feat", "ft", "vs", "versus",
}
# NOTE: "video" is intentionally not removed because "video games" is a core concept.
STOPWORDS.discard("video")

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)


def tokenize(text: Any, drop_stopwords: bool = True) -> list[str]:
    tokens = [t.lower() for t in _TOKEN_RE.findall(clean_text(text))]
    if drop_stopwords:
        tokens = [t for t in tokens if t not in STOPWORDS]
    return tokens


def token_set(text: Any) -> set[str]:
    return set(tokenize(text))


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def overlap_coefficient(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def core_query(title: str, channel_title: str = "", limit: int = 6) -> str:
    """Build a compact YouTube search query from a title, preserving word order."""
    channel_tokens = token_set(channel_title)
    tokens: list[str] = []
    for tok in tokenize(title):
        if tok in channel_tokens:
            continue
        if tok not in tokens:
            tokens.append(tok)
    if not tokens:
        tokens = tokenize(title, drop_stopwords=False)
    return " ".join(tokens[:limit]) or clean_text(title)


# --------------------------------------------------------------------------------------
# HTTP and YouTube page JSON helpers
# --------------------------------------------------------------------------------------


def http_get_text(url: str, timeout: float = 30.0, retries: int = 1, headers: dict | None = None) -> str:
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        req_headers = dict(DEFAULT_HEADERS)
        if headers:
            req_headers.update(headers)
        req = urllib.request.Request(url, headers=req_headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                if resp.headers.get("Content-Encoding", "").lower() == "gzip":
                    raw = gzip.decompress(raw)
                return raw.decode("utf-8", "replace")
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(1.0)
    raise FetchError(f"GET failed: {url} ({last_error})")


def http_get_json(url: str, timeout: float = 30.0, retries: int = 1, headers: dict | None = None) -> Any:
    body = http_get_text(url, timeout=timeout, retries=retries, headers=headers)
    return json.loads(body)


def extract_json_object(html: str, marker: str) -> Any | None:
    """Extract the JSON object that follows a JS marker using balanced decoding."""
    idx = html.find(marker)
    if idx < 0:
        return None
    start = html.find("{", idx + len(marker) - 1)
    if start < 0:
        return None
    try:
        obj, _end = json.JSONDecoder().raw_decode(html, start)
        return obj
    except (json.JSONDecodeError, ValueError):
        return None


def walk(obj: Any, key: str) -> Iterator[Any]:
    """Yield every value stored under `key` anywhere in a nested JSON structure."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                yield v
            yield from walk(v, key)
    elif isinstance(obj, list):
        for item in obj:
            yield from walk(item, key)


def node_text(node: Any) -> str:
    """Extract text from common YouTube text node shapes."""
    if node is None:
        return ""
    if isinstance(node, str):
        return clean_text(node)
    if isinstance(node, dict):
        if "simpleText" in node:
            return clean_text(node["simpleText"])
        if "content" in node and isinstance(node["content"], str):
            return clean_text(node["content"])
        if "runs" in node and isinstance(node["runs"], list):
            return clean_text("".join(r.get("text", "") for r in node["runs"] if isinstance(r, dict)))
        if "text" in node and isinstance(node["text"], str):
            return clean_text(node["text"])
    return ""


def parse_query_time(text: Any) -> dict[str, Any]:
    """Parse '4d ago' / '2 hours ago' into age + normalized display."""
    age = parse_age_days(text)
    return {"age_text": clean_text(text), "age_days": age}


def json_dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
