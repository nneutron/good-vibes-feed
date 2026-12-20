#!/usr/bin/env python3
"""Good Vibes Feed pipeline.

Fetches trending YouTube videos, runs a vibe check with Gemini, groups repeats,
ranks fairly and writes site/feed.json.

    python pipeline/run.py               # real run (needs YOUTUBE_API_KEY, GEMINI_API_KEY)
    python pipeline/run.py --mock        # sample data and a fake vibe check, no keys needed
    python pipeline/run.py --dry-run     # print the result, write nothing
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "site" / "feed.json"


def env_list(name: str, default: str) -> list[str]:
    return [x.strip() for x in os.environ.get(name, default).split(",") if x.strip()]


REGIONS = env_list("REGIONS", "DK,US,GB")
CATEGORIES = env_list("CATEGORIES", "23,24,15")  # Comedy, Entertainment, Pets & Animals
WINDOW_DAYS = int(os.environ.get("WINDOW_DAYS", "7"))
MIN_SCORE = int(os.environ.get("MIN_SCORE", "7"))
MAX_PER_CREATOR = int(os.environ.get("MAX_PER_CREATOR", "2"))
MAX_SOURCE_SHARE = float(os.environ.get("MAX_SOURCE_SHARE", "0.4"))
MAX_ITEMS = int(os.environ.get("MAX_ITEMS", "30"))
BATCH_SIZE = 20
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.1-flash-lite")

SECTIONS = {
    "videos": "Virale videoer",
}

# ---------------------------------------------------------------- vibe check

VIBE_PROMPT = """You curate a calm, positive feed of trending online videos for one person in Denmark.
For each item below, decide if it belongs in the feed.

KEEP: wholesome humor, animals, clever edits, relatable skits, fun trending audio, impressive skills.
REJECT: politics, news, tragedy, accidents, violence, rage-bait, mean pranks, toxic arguments,
celebrity drama, ads, clickbait, sexual content. When unsure, reject.

Fairness: judge the content, never the people in it. A creator's race, gender, sexuality, religion,
age, body, disability, accent or language is never a reason to reject. Apply the politics rule the
same way to every side.

For every item return:
- id: the item's id, unchanged
- keep: true or false
- vibe_score: 0-10, how calm, warm and joyful it is (10 = pure good vibes)
- reason: if rejected, one of: politics, news, tragedy, accident, violence, rage_bait, mean_prank,
  toxic, celebrity_drama, ad, clickbait, sexual, unsure, other. If kept: "ok".
- trend: a short lowercase English key naming the trend or meme, so that copies of the same viral
  clip or the same trend get the same key (e.g. "dog learns to wave")
- title_da: a short, warm Danish title (max 60 characters, no exclamation marks, no clickbait,
  no ALL CAPS)
- note_da: one calm Danish sentence (max 90 characters) saying why it is nice to watch

Items (JSON):
"""

VIBE_SCHEMA = {
    "type": "ARRAY",
    "items": {
        "type": "OBJECT",
        "properties": {
            "id": {"type": "STRING"},
            "keep": {"type": "BOOLEAN"},
            "vibe_score": {"type": "INTEGER"},
            "reason": {"type": "STRING"},
            "trend": {"type": "STRING"},
            "title_da": {"type": "STRING"},
            "note_da": {"type": "STRING"},
        },
        "required": ["id", "keep", "vibe_score", "reason", "trend", "title_da", "note_da"],
    },
}


def gemini_vibe_check(items: list[dict], api_key: str) -> dict[str, dict]:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    results: dict[str, dict] = {}
    for start in range(0, len(items), BATCH_SIZE):
        batch = items[start : start + BATCH_SIZE]
        payload_items = [
            {
                "id": it["id"],
                "title": it["title"],
                "channel": it["channel"],
                "description": it["description"][:300],
                "tags": it.get("tags", [])[:10],
            }
            for it in batch
        ]
        body = {
            "contents": [{"parts": [{"text": VIBE_PROMPT + json.dumps(payload_items, ensure_ascii=False)}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": VIBE_SCHEMA,
                "temperature": 0.2,
            },
        }
        data = None
        for attempt in range(4):
            r = requests.post(url, headers={"x-goog-api-key": api_key}, json=body, timeout=120)
            if r.status_code in (429, 500, 503) and attempt < 3:
                wait = 20 * (attempt + 1)
                log(f"  Gemini {r.status_code}, prøver igen om {wait}s")
                time.sleep(wait)
                continue
            r.raise_for_status()
            data = r.json()
            break
        try:
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            verdicts = json.loads(text)
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as e:
            log(f"  Batch {start // BATCH_SIZE + 1}: kunne ikke læse svaret ({e}), alle afvist")
            verdicts = []
        for v in verdicts:
            if isinstance(v, dict) and v.get("id"):
                results[v["id"]] = v
        log(f"  Batch {start // BATCH_SIZE + 1}: {len(batch)} vurderet")
        time.sleep(4)  # stay well under the free-tier rate limit
    return results


REJECT_WORDS = {
    "politics": ["election", "trump", "biden", "president", "valg", "minister"],
    "news": ["breaking", "news", "live:", "nyheder"],
    "tragedy": ["dies", "dead", "tragic", "funeral"],
    "accident": ["crash", "accident", "fail compilation"],
    "rage_bait": ["you won't believe", "exposed", "destroyed"],
    "celebrity_drama": ["drama", "feud", "beef"],
    "clickbait": ["gone wrong", "shocking", "(not clickbait)"],
}


def mock_vibe_check(items: list[dict]) -> dict[str, dict]:
    out = {}
    for it in items:
        text = (it["title"] + " " + it["description"]).lower()
        reason = "ok"
        for r, words in REJECT_WORDS.items():
            if any(w in text for w in words):
                reason = r
                break
        keep = reason == "ok"
        out[it["id"]] = {
            "id": it["id"],
            "keep": keep,
            "vibe_score": it.get("mock_score", 8) if keep else 2,
            "reason": reason,
            "trend": it.get("mock_trend", it["title"].lower()),
            "title_da": it.get("mock_title_da", it["title"]),
            "note_da": it.get("mock_note_da", ""),
        }
    return out


# ---------------------------------------------------------------- fetching

ISO_DURATION = re.compile(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?")


def parse_duration(s: str) -> int:
    m = ISO_DURATION.fullmatch(s or "")
    if not m:
        return 0
    h, mi, se = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + se


def fetch_youtube(api_key: str) -> list[dict]:
    items: dict[str, dict] = {}
    for region in REGIONS:
        for cat in CATEGORIES:
            params = {
                "part": "snippet,statistics,contentDetails",
                "chart": "mostPopular",
                "regionCode": region,
                "videoCategoryId": cat,
                "maxResults": 50,
                "key": api_key,
            }
            r = requests.get("https://www.googleapis.com/youtube/v3/videos", params=params, timeout=30)
            if r.status_code != 200:
                log(f"  YouTube {region}/{cat}: fejl {r.status_code}, springer over")
                continue
            got = r.json().get("items", [])
            log(f"  YouTube {region}/{cat}: {len(got)} videoer")
            for v in got:
                vid = v["id"]
                if vid in items:
                    items[vid]["regions"].append(region)
                    continue
                sn = v.get("snippet", {})
                st = v.get("statistics", {})
                thumbs = sn.get("thumbnails", {})
                thumb = (thumbs.get("high") or thumbs.get("medium") or thumbs.get("default") or {}).get("url", "")
                items[vid] = {
                    "id": f"yt_{vid}",
                    "video_id": vid,
                    "platform": "youtube",
                    "url": f"https://www.youtube.com/watch?v={vid}",
                    "title": sn.get("title", ""),
                    "description": sn.get("description", ""),
                    "tags": sn.get("tags", []),
                    "channel": sn.get("channelTitle", ""),
                    "channel_id": sn.get("channelId", ""),
                    "published_at": sn.get("publishedAt", ""),
                    "thumbnail": thumb,
                    "views": int(st.get("viewCount", 0) or 0),
                    "likes": int(st.get("likeCount", 0) or 0),
                    "duration": parse_duration(v.get("contentDetails", {}).get("duration", "")),
                    "category": cat,
                    "regions": [region],
                }
    return list(items.values())


def mock_items() -> list[dict]:
    now = datetime.now(timezone.utc)
    samples = [
        ("Puppy learns to wave hello", "Paws & Smiles", 2, 1_200_000, "dog learns to wave",
         "Hvalpen der lærte at vinke", "Tre sekunder, der har gjort halvdelen af internettet glad.", 10),
        ("My puppy finally waves back", "DogDays", 3, 400_000, "dog learns to wave",
         "Endnu en vinkende hvalp", "Samme søde trend, ny hund.", 8),
        ("Cat vs. cucumber, the gentle version", "Whisker Lab", 1, 850_000, "cat curious about cucumber",
         "Katten og agurken", "Nysgerrighed i slowmotion, helt uden forskrækkelse.", 8),
        ("Grandma reacts to her first skateboard trick", "Rolling Gran", 4, 2_300_000, "grandma skateboard",
         "Mormor på skateboard", "Hun lander tricket og griner hele vejen hjem.", 9),
        ("Domino run through the whole house", "Tumble Works", 5, 3_100_000, "domino house run",
         "Dominobrikker gennem hele huset", "Fire minutter med perfekt timing og ro i maven.", 9),
        ("Relatable: when the bus finally arrives", "Hverdagssketch", 2, 600_000, "bus arrives skit",
         "Når bussen endelig kommer", "En lille sketch, alle kan genkende.", 7),
        ("Otters holding hands while sleeping", "Wild & Calm", 6, 1_800_000, "otters holding hands",
         "Oddere der holder i hånd", "De sover, og ingen giver slip.", 10),
        ("Speed painting a sunset in 60 seconds", "Brush Minute", 3, 900_000, "speed painting sunset",
         "En solnedgang på 60 sekunder", "Pensel, farver og et roligt minut.", 8),
        ("Barista latte art battle", "Foam Friends", 1, 700_000, "latte art",
         "Latte art på et nyt niveau", "Mælkeskum, der bliver til små kunstværker.", 8),
        ("Kids choir sings with trending audio", "Little Voices", 2, 1_100_000, "kids choir trending audio",
         "Børnekor synger ugens lyd", "Den sang, du har hørt overalt, bare gladere.", 9),
        ("BREAKING: Election results live", "News 24", 0, 5_000_000, "election", "", "", 0),
        ("Celebrity feud gets worse", "Gossip Daily", 1, 4_000_000, "celebrity feud", "", "", 0),
        ("Prank GONE WRONG (shocking)", "Prank Bros", 2, 2_000_000, "prank", "", "", 0),
        ("Old video: dog surfing", "Beach Dogs", 12, 9_000_000, "dog surfing", "Hund på surfbræt", "", 9),
        ("Juggling five balls on a unicycle", "Skill Street", 3, 500_000, "unicycle juggling",
         "Jonglering på ethjulet cykel", "Fem bolde, ét hjul og fuld kontrol.", 8),
        ("Duck family crosses the road with police help", "Paws & Smiles", 4, 1_400_000, "duck family crossing",
         "Andefamilien får hjælp over vejen", "Trafikken venter tålmodigt på de små.", 9),
        ("Puppy learns to sit in 3 days", "Paws & Smiles", 5, 300_000, "puppy training",
         "Hvalpen lærer at sidde", "Lidt tålmodighed og mange godbidder.", 7),
    ]
    items = []
    for i, (title, channel, days, views, trend, tda, nda, score) in enumerate(samples):
        items.append({
            "id": f"mock_{i}",
            "video_id": "",
            "platform": "youtube",
            "url": "",
            "title": title,
            "description": "",
            "tags": [],
            "channel": channel,
            "channel_id": channel.lower().replace(" ", "-"),
            "published_at": (now - timedelta(days=days, hours=i)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "thumbnail": "",
            "views": views,
            "likes": views // 30,
            "duration": 60 + i * 7,
            "category": "24",
            "regions": ["DK"],
            "mock_trend": trend,
            "mock_title_da": tda or title,
            "mock_note_da": nda,
            "mock_score": score,
        })
    return items


# ---------------------------------------------------------------- grouping and ranking

WORD = re.compile(r"[a-z0-9æøå]+")
STOP = {"the", "a", "an", "and", "of", "to", "in", "on", "my", "with", "for", "is", "i", "this", "you"}


def words(s: str) -> set[str]:
    return {w for w in WORD.findall(s.lower()) if w not in STOP and len(w) > 1}


def jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def group_repeats(items: list[dict]) -> list[list[dict]]:
    """Group copies of the same viral clip or trend. Same trend key, or very similar titles."""
    groups: list[list[dict]] = []
    keys: list[tuple[str, set[str]]] = []
    for it in items:
        trend = (it.get("trend") or "").strip().lower()
        tw = words(it["title"])
        for gi, (gtrend, gwords) in enumerate(keys):
            if (trend and trend == gtrend) or jaccard(tw, gwords) >= 0.6:
                groups[gi].append(it)
                break
        else:
            groups.append([it])
            keys.append((trend, tw))
    return groups


def popularity(it: dict, now: datetime) -> float:
    try:
        published = datetime.fromisoformat(it["published_at"].replace("Z", "+00:00"))
    except ValueError:
        return 0.0
    hours = max((now - published).total_seconds() / 3600, 1.0)
    return it["views"] / hours


def add_percentiles(items: list[dict], now: datetime) -> None:
    """Rank each item against others from the same platform."""
    by_platform: dict[str, list[dict]] = defaultdict(list)
    for it in items:
        by_platform[it["platform"]].append(it)
    for plist in by_platform.values():
        plist.sort(key=lambda x: popularity(x, now))
        n = len(plist)
        for i, it in enumerate(plist):
            it["percentile"] = (i + 1) / n if n > 1 else 1.0


def select_fair(items: list[dict], stats: Counter) -> list[dict]:
    items = sorted(items, key=lambda x: x["rank_score"], reverse=True)
    platforms = {it["platform"] for it in items}
    per_creator: Counter = Counter()
    per_platform: Counter = Counter()
    # With one platform the 40% cap cannot apply; it starts working once a second source is added.
    platform_cap = max(1, int(MAX_ITEMS * MAX_SOURCE_SHARE)) if len(platforms) > 1 else MAX_ITEMS
    chosen = []
    for it in items:
        if len(chosen) >= MAX_ITEMS:
            stats["cut_max_items"] += 1
            continue
        creator = (it["platform"], it["channel_id"] or it["channel"])
        if per_creator[creator] >= MAX_PER_CREATOR:
            stats["cut_max_per_creator"] += 1
            continue
        if per_platform[it["platform"]] >= platform_cap:
            stats["cut_platform_share"] += 1
            continue
        per_creator[creator] += 1
        per_platform[it["platform"]] += 1
        chosen.append(it)
    return chosen


# ---------------------------------------------------------------- main

def log(msg: str) -> None:
    print(msg, flush=True)


def public_item(it: dict) -> dict:
    return {
        "id": it["id"],
        "section": "videos",
        "platform": it["platform"],
        "video_id": it["video_id"],
        "url": it["url"],
        "title": it["title_da"] or it["title"],
        "original_title": it["title"],
        "note": it["note_da"],
        "creator": it["channel"],
        "thumbnail": it["thumbnail"],
        "published_at": it["published_at"],
        "duration": it["duration"],
        "vibe_score": it["vibe_score"],
        "also_seen": it.get("also_seen", 0),
    }


def run(mock: bool) -> dict:
    now = datetime.now(timezone.utc)
    stats: Counter = Counter()

    log("1. Henter trending videoer")
    if mock:
        raw = mock_items()
        log(f"  Mock: {len(raw)} eksempelvideoer")
    else:
        key = os.environ.get("YOUTUBE_API_KEY")
        if not key:
            sys.exit("YOUTUBE_API_KEY mangler. Brug --mock for at teste uden nøgler.")
        raw = fetch_youtube(key)
    stats["fetched"] = len(raw)

    cutoff = now - timedelta(days=WINDOW_DAYS)
    fresh = []
    for it in raw:
        try:
            published = datetime.fromisoformat(it["published_at"].replace("Z", "+00:00"))
        except ValueError:
            published = None
        if published and published >= cutoff:
            fresh.append(it)
        else:
            stats["rejected_too_old"] += 1
    log(f"  {len(fresh)} fra de sidste {WINDOW_DAYS} dage")

    log("2. Vibe check")
    if mock:
        verdicts = mock_vibe_check(fresh)
    else:
        gkey = os.environ.get("GEMINI_API_KEY")
        if not gkey:
            sys.exit("GEMINI_API_KEY mangler. Brug --mock for at teste uden nøgler.")
        verdicts = gemini_vibe_check(fresh, gkey)

    kept = []
    for it in fresh:
        v = verdicts.get(it["id"])
        if not v:
            stats["rejected_no_verdict"] += 1
            continue
        if not v.get("keep"):
            stats[f"rejected_{v.get('reason') or 'other'}"] += 1
            continue
        if int(v.get("vibe_score", 0)) < MIN_SCORE:
            stats["rejected_low_score"] += 1
            continue
        it.update({
            "vibe_score": int(v["vibe_score"]),
            "trend": v.get("trend", ""),
            "title_da": (v.get("title_da") or "").strip(),
            "note_da": (v.get("note_da") or "").strip(),
        })
        kept.append(it)
    stats["passed_vibe_check"] = len(kept)

    log("3. Grupperer gentagelser og rangerer")
    add_percentiles(kept, now)
    for it in kept:
        it["rank_score"] = 0.6 * it["percentile"] + 0.4 * it["vibe_score"] / 10
    best = []
    for group in group_repeats(kept):
        group.sort(key=lambda x: x["rank_score"], reverse=True)
        top = group[0]
        top["also_seen"] = len(group) - 1
        stats["merged_repeats"] += len(group) - 1
        best.append(top)
    chosen = select_fair(best, stats)
    stats["shown"] = len(chosen)

    return {
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "mock": mock,
        "sections": [
            {"id": sid, "label": label, "items": [public_item(it) for it in chosen]}
            for sid, label in SECTIONS.items()
        ],
        "stats": dict(sorted(stats.items())),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Good Vibes Feed pipeline")
    ap.add_argument("--mock", action="store_true", help="brug eksempeldata og et falsk vibe check")
    ap.add_argument("--dry-run", action="store_true", help="vis resultatet uden at gemme")
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="hvor feed.json skal gemmes")
    args = ap.parse_args()

    feed = run(args.mock)
    s = feed["stats"]

    log("4. Resultat")
    log(f"  Hentet: {s.get('fetched', 0)}")
    log(f"  Bestod vibe check: {s.get('passed_vibe_check', 0)}")
    log(f"  Vist i feedet: {s.get('shown', 0)}")
    rejected = {k: v for k, v in s.items() if k.startswith(("rejected_", "cut_")) or k == "merged_repeats"}
    for k, v in sorted(rejected.items(), key=lambda kv: -kv[1]):
        log(f"    {k}: {v}")

    if args.dry_run:
        for it in feed["sections"][0]["items"]:
            log(f"  [{it['vibe_score']}] {it['title']}  ({it['creator']})")
        log("Dry run: intet gemt.")
        return

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(feed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log(f"Gemt i {out}")


if __name__ == "__main__":
    main()
