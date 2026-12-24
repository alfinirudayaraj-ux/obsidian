"""Temporary network probe: what YouTube endpoints answer from this runner?"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
HEADERS = {
    "User-Agent": UA,
    "Accept-Language": "en-US,en;q=0.9",
    "Cookie": "CONSENT=YES+cb.20220419-17-p0.en+FX+410",
}

BOT_MARKERS = ["not a bot", "confirm you", "sign in to confirm", "unusual traffic", "captcha"]


def get(url: str, headers: dict[str, str] | None = None, data: bytes | None = None, timeout: int = 25):
    req = urllib.request.Request(url, data=data, headers={**HEADERS, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            return resp.status, body
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            body = ""
        return exc.code, body
    except Exception as exc:  # noqa: BLE001
        return -1, f"{exc.__class__.__name__}: {exc}"


def classify(name: str, status: int, body: str, needles: tuple[str, ...]) -> None:
    low = body.lower()
    bots = [m for m in BOT_MARKERS if m in low]
    hits = [n for n in needles if n in body]
    print(f"{name}: http={status} len={len(body)} bot={bots or '-'} hits={hits or '-'}")


def main() -> None:
    vid = "_ZUqEla8nko"
    cid = "UCsBjURrPoezykLs9EqgamOA"

    for name, url, needles in [
        ("watch", f"https://www.youtube.com/watch?v={vid}&hl=en&gl=US", ("ytInitialPlayerResponse", "ytInitialData", '"viewCount"', '"publishDate"')),
        ("shorts_page", f"https://www.youtube.com/shorts/{vid}?hl=en", ("ytInitialPlayerResponse", "ytInitialData", "shortsLockupViewModel")),
        ("channel_videos", f"https://www.youtube.com/@Fireship/videos?hl=en", ("ytInitialData", "richItemRenderer", "videoRenderer")),
        ("channel_about", "https://www.youtube.com/@Fireship/about?hl=en", ("ytInitialData", "subscriberCountText", "pageHeaderViewModel")),
        ("channel_by_id", f"https://www.youtube.com/channel/{cid}/videos?hl=en", ("ytInitialData", "richItemRenderer")),
        ("search_videos", "https://www.youtube.com/results?search_query=ai+coding&sp=EgIQAQ%3D%3D&hl=en", ("ytInitialData", "videoRenderer")),
        ("search_shorts", "https://www.youtube.com/results?search_query=guess+the+flag&sp=EgIYAQ%3D%3D&hl=en", ("ytInitialData", "shortsLockupViewModel", "reelItemRenderer")),
        ("oembed", f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={vid}&format=json", ("title", "author_name")),
        ("rss", f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}", ("<entry>", "statistics", "published")),
        ("rss_handle", "https://www.youtube.com/feeds/videos.xml?user=Fireship", ("<entry>", "statistics")),
        ("home", "https://www.youtube.com/?hl=en", ("ytInitialData",)),
    ]:
        status, body = get(url, headers={"Cookie": ""} if name == "rss" or name == "rss_handle" or name == "oembed" else None)
        classify(name, status, body, needles)
        if name in ("oembed", "rss") and status == 200:
            print("   snippet:", body[:300].replace("\n", " "))

    # innertube player: ANDROID client
    ctx_android = {
        "context": {
            "client": {
                "clientName": "ANDROID", "clientVersion": "19.29.37", "androidSdkVersion": 30,
                "hl": "en", "gl": "US",
            }
        },
        "videoId": vid,
        "contentCheckOk": True,
        "racyCheckOk": True,
    }
    status, body = get(
        "https://www.youtube.com/youtubei/v1/player?key=AIzaSyA8eiZmM1FaDVjRy-df2KTyQ_vz_yYM39w&prettyPrint=false",
        headers={"Content-Type": "application/json", "User-Agent": "com.google.android.youtube/19.29.37 (Linux; U; Android 11) gzip"},
        data=json.dumps(ctx_android).encode(),
    )
    low = body.lower()
    print(
        "innertube_android:",
        status,
        "len", len(body),
        "playability=" + (re.search(r'"status":"([A-Z_]+)"', body).group(1) if re.search(r'"status":"([A-Z_]+)"', body) else "-"),
        "viewCount=" + ("yes" if '"viewCount"' in body else "no"),
        "bot=" + ("yes" if any(m in low for m in BOT_MARKERS) else "no"),
    )
    # innertube next / browse: WEB client
    ctx_web = {
        "context": {
            "client": {
                "clientName": "WEB", "clientVersion": "2.20241202.01.00", "hl": "en", "gl": "US",
            }
        },
        "browseId": "UCsBjURrPoezykLs9EqgamOA",
        "params": "EgZ2aWRlb3PyBgQKAjoA",
    }
    status, body = get(
        "https://www.youtube.com/youtubei/v1/browse?key=AIzaSyAO_FJ2SlqU8Q4STEHLGCilw_Y9_11qcW8&prettyPrint=false",
        headers={"Content-Type": "application/json"},
        data=json.dumps(ctx_web).encode(),
    )
    low = body.lower()
    print(
        "innertube_browse_web:",
        status,
        "len", len(body),
        "richItemRenderer=" + ("yes" if "richItemRenderer" in body else "no"),
        "ViewCount=" + ("yes" if "viewCountText" in body else "no"),
        "bot=" + ("yes" if any(m in low for m in BOT_MARKERS) else "no"),
    )


if __name__ == "__main__":
    main()
