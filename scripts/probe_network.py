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


def extract_json_object(html: str, marker: str):
    idx = html.find(marker)
    if idx < 0:
        return None
    start = html.find("{", idx + len(marker) - 1)
    if start < 0:
        return None
    try:
        obj, _end = json.JSONDecoder().raw_decode(html[start:])
        return obj
    except Exception:
        return None


def walk(node, key):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key:
                yield v
            yield from walk(v, key)
    elif isinstance(node, list):
        for item in node:
            yield from walk(item, key)


def node_text(node) -> str:
    if node is None:
        return ""
    if isinstance(node, str):
        return node
    if isinstance(node, dict):
        if "simpleText" in node:
            return str(node.get("simpleText") or "")
        runs = node.get("runs")
        if isinstance(runs, list):
            return "".join(str(r.get("text", "")) for r in runs if isinstance(r, dict))
        content = node.get("content")
        if isinstance(content, str):
            return content
    return ""


def classify(name: str, status: int, body: str, needles: tuple[str, ...]) -> None:
    low = body.lower()
    bots = [m for m in BOT_MARKERS if m in low]
    hits = [n for n in needles if n in body]
    print(f"{name}: http={status} len={len(body)} bot={bots or '-'} hits={hits or '-'}")


def dump_watch(vid: str, label: str) -> None:
    print(f"\n=== WATCH {vid} ({label}) ===")
    status, body = get(f"https://www.youtube.com/watch?v={vid}&hl=en&gl=US")
    print("http:", status, "len:", len(body))
    if status != 200:
        return
    player = extract_json_object(body, "var ytInitialPlayerResponse =")
    initial = extract_json_object(body, "var ytInitialData =")
    print("player type:", type(player).__name__, "initial type:", type(initial).__name__)
    if isinstance(player, dict):
        ps = player.get("playabilityStatus", {}) or {}
        print("playability:", ps.get("status"), "| reason:", ps.get("reason"))
        print("player keys:", sorted(player.keys()))
        vd = player.get("videoDetails", {}) or {}
        if vd:
            print("videoDetails:", {k: vd.get(k) for k in ("title", "lengthSeconds", "viewCount", "author", "channelId", "isLiveContent")})
        mf = ((player.get("microformat") or {}).get("playerMicroformatRenderer") or {})
        if mf:
            print("microformat:", {k: mf.get(k) for k in ("title", "lengthSeconds", "viewCount", "publishDate", "uploadDate", "ownerChannelName", "externalChannelId", "category", "urlCanonical")})
        else:
            print("microformat: absent")
        print("storyboards:", bool(player.get("storyboards")), "streamingData:", bool(player.get("streamingData")))
    if isinstance(initial, dict):
        for key in ("videoPrimaryInfoRenderer", "videoSecondaryInfoRenderer"):
            found = list(walk(initial, key))
            print(f"initial {key}: {len(found)}")
            for item in found[:1]:
                if key == "videoPrimaryInfoRenderer":
                    print("   title:", node_text(item.get("title"))[:80])
                    print("   viewCount:", node_text(item.get("viewCount", {}).get("videoViewCountRenderer", {}).get("viewCount")) or node_text(item.get("viewCount", {}).get("videoViewCountRenderer", {}).get("originalViewCount")))
                    print("   dateText:", node_text(item.get("dateText")))
                    print("   relativeDateText:", node_text(item.get("relativeDateText")))
                else:
                    owner = item.get("owner", {}).get("videoOwnerRenderer", {})
                    print("   owner:", node_text(owner.get("title")))
                    desc = node_text(item.get("attributedDescription")) or node_text(item.get("description"))
                    print("   desc len:", len(desc))
        print("initial top keys:", sorted(initial.keys())[:20])


def innertube_player(label: str, client: dict, vid: str) -> None:
    payload = {
        "context": {"client": {**client, "hl": "en", "gl": "US"}},
        "videoId": vid,
        "contentCheckOk": True,
        "racyCheckOk": True,
    }
    status, body = get(
        "https://www.youtube.com/youtubei/v1/player?prettyPrint=false",
        headers={
            "Content-Type": "application/json",
            "User-Agent": client.get("userAgent") or UA,
            "X-Youtube-Client-Name": str(client.get("clientNameId", "1")),
            "X-Youtube-Client-Version": client["clientVersion"],
            "Origin": "https://www.youtube.com",
        },
        data=json.dumps(payload).encode(),
    )
    try:
        data = json.loads(body)
    except Exception:
        print(f"player[{label}]: http={status} len={len(body)} (non-json) {body[:120]!r}")
        return
    ps = data.get("playabilityStatus", {}) or {}
    vd = data.get("videoDetails", {}) or {}
    mf = ((data.get("microformat") or {}).get("playerMicroformatRenderer") or {})
    print(
        f"player[{label}]: http={status} len={len(body)} status={ps.get('status')} reason={ps.get('reason') or '-'} "
        f"details={'yes' if vd else 'no'} mf={'yes' if mf else 'no'} views={vd.get('viewCount') or mf.get('viewCount') or '-'} "
        f"publish={mf.get('publishDate') or '-'} keys={sorted(data.keys())}"
    )


def main() -> None:
    vid = "_ZUqEla8nko"
    dump_watch(vid, "shorts sample")
    dump_watch("dQw4w9WgXcQ", "long sample")

    print("\n=== INNERTUBE PLAYER CLIENTS ===")
    clients = {
        "WEB": {"clientName": "WEB", "clientVersion": "2.20241202.01.00"},
        "MWEB": {"clientName": "MWEB", "clientVersion": "2.20241202.01.00", "clientNameId": "2"},
        "TVHTML5_EMBED": {
            "clientName": "TVHTML5_SIMPLY_EMBEDDED_PLAYER",
            "clientVersion": "2.0",
            "clientNameId": "85",
            "userAgent": "Mozilla/5.0 (PlayStation; PlayStation 4/12.00) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15",
        },
        "ANDROID_VR": {
            "clientName": "ANDROID_VR",
            "clientVersion": "1.60.19",
            "clientNameId": "28",
            "androidSdkVersion": 32,
            "osName": "Android",
            "osVersion": "12L",
            "userAgent": "com.google.android.apps.youtube.vr.oculus/1.60.19 (Linux; U; Android 12L; eureka-user Build/SQ3A.220605.009.A1) gzip",
        },
        "IOS": {
            "clientName": "IOS",
            "clientVersion": "19.45.4",
            "clientNameId": "5",
            "deviceMake": "Apple",
            "deviceModel": "iPhone16,2",
            "osName": "iPhone",
            "osVersion": "18.1.0.22B83",
            "userAgent": "com.google.ios.youtube/19.45.4 (iPhone16,2; U; CPU iOS 18_1_0 like Mac OS X;)",
        },
    }
    for label, client in clients.items():
        innertube_player(label, client, vid)
        innertube_player(label, client, "dQw4w9WgXcQ")


if __name__ == "__main__":
    main()
