#!/usr/bin/env python3
"""Good Vibes Feed pipeline.

Fetches trending Instagram reels through Apify (YouTube is optional and off unless YOUTUBE_API_KEY is set), runs a vibe check with Gemini, groups repeats,
ranks fairly and writes site/feed.json.

    python pipeline/run.py               # real run (needs APIFY_TOKEN, GEMINI_API_KEY)
    python pipeline/run.py --mock        # sample data and a fake vibe check, no keys needed
    python pipeline/run.py --dry-run     # print the result, write nothing
"""

from __future__ import annotations

import argparse
import csv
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
SHEET_NAME = "videoer.csv"  # written next to feed.json, opens in Excel


def env_list(name: str, default: str) -> list[str]:
    return [x.strip() for x in os.environ.get(name, default).split(",") if x.strip()]


REGIONS = env_list("REGIONS", "DK,US,GB")
CATEGORIES = env_list("CATEGORIES", "23,24,15")  # Comedy, Entertainment, Pets & Animals
WINDOW_DAYS = int(os.environ.get("WINDOW_DAYS", "7"))
MIN_SCORE = int(os.environ.get("MIN_SCORE", "7"))
MAX_PER_CREATOR = int(os.environ.get("MAX_PER_CREATOR", "2"))
MAX_SOURCE_SHARE = float(os.environ.get("MAX_SOURCE_SHARE", "0.4"))
MAX_ITEMS = int(os.environ.get("MAX_ITEMS", "30"))  # only used for the platform share cap
BATCH_SIZE = 20
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.1-flash-lite")
# Instagram via Apify: the main source
ACCOUNTS_FILE = Path(__file__).resolve().parent / "accounts.txt"
INSTAGRAM_PER_ACCOUNT = int(os.environ.get("INSTAGRAM_PER_ACCOUNT", "8"))
APIFY_ACTOR = os.environ.get("APIFY_ACTOR", "apify~instagram-reel-scraper")


def load_accounts() -> dict[str, str]:
    """Username -> section, from pipeline/accounts.txt.

    A line like [satire] starts a section; the usernames below it belong to it. # starts a comment."""
    if not ACCOUNTS_FILE.exists():
        return {}
    out: dict[str, str] = {}
    section = DEFAULT_SECTION
    for line in ACCOUNTS_FILE.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        m = re.fullmatch(r"\[(\w+)\]", line)
        if m:
            section = m.group(1).lower()
            continue
        name = re.sub(r"^https?://(www\.)?instagram\.com/", "", line).strip("/").lstrip("@").lower()
        if name and name not in out:
            out[name] = section
    return out


# Section id -> Danish label, in the order the app shows them.
SECTIONS = {
    "satire": "Satire",
    "mode": "Dansk mode",
    "spisesteder": "Spisesteder",
    "videos": "Virale videoer",
}
DEFAULT_SECTION = "videos"
MAX_PER_SECTION = int(os.environ.get("MAX_PER_SECTION", "15"))

SECTION_RULES = {
    "videos": "Fun, wholesome or clever clips. Use the KEEP and REJECT lists as written.",
    "satire": ("Danish satire and sketch comedy. Here playful satire about public figures, politics, media and "
               "everyday life is welcome, as long as it is witty and not hateful; apply it the same way to every "
               "side. Still reject real news footage, tragedy, violence, harassment and content that punches down."),
    "mode": ("Danish fashion: outfits, styling, looks and trends. Creators often tag brands; that is fine when the "
             "video is really about the style. Reject pure sales pitches, discount codes as the main point, and "
             "body shaming."),
    "spisesteder": ("Places to eat and drink, mainly in Denmark: restaurants, cafés, bakeries, street food. Tagged or "
                    "invited visits are fine when the video shows the place and the food. Reject pure ads, "
                    "giveaways and harsh takedowns of a place."),
}

# ---------------------------------------------------------------- vibe check

VIBE_PROMPT = """You curate a calm, positive feed of trending online videos for one person in Denmark.
For each item below, decide if it belongs in the feed. Each item has a section; the section's rule
below comes first, then the general lists.

SECTION RULES:
""" + "\n".join(f"- {k}: {v}" for k, v in SECTION_RULES.items()) + """

KEEP: wholesome humor, animals, clever edits, relatable skits, fun trending audio, impressive skills.
REJECT: politics, news, tragedy, accidents, violence, rage-bait, mean pranks, toxic arguments,
celebrity drama, ads, clickbait, sexual content. When unsure, reject.

Fairness: judge the content, never the people in it. A creator's race, gender, sexuality, religion,
age, body, disability, accent or language is never a reason to reject. Apply the politics rule the
same way to every side.

For every item return:
- id: the item's id, unchanged
- keep: true or false
- vibe_score: 0-10, how good it is for its section. For satire: how funny and clever it is.
  For mode: how inspiring the style is. For spisesteder: how much it makes you want to go there.
  For videos: how warm and joyful it is. Score 7 or more only if you would happily recommend it.
- reason: if rejected, one of: politics, news, tragedy, accident, violence, rage_bait, mean_prank,
  toxic, celebrity_drama, ad, clickbait, sexual, unsure, other. If kept: "ok".
- trend: a short lowercase English key naming the trend or meme, so that copies of the same viral
  clip or the same trend get the same key (e.g. "dog learns to wave")
- title_da: a short Danish title in sentence case that says concretely what happens, who or what it is
  about, or which place or dish it shows (max 60 characters). Use names of places and dishes from the
  caption. No generic words like "sjov", "underholdende" or "video", no exclamation marks, no ALL CAPS.
- note_da: one Danish sentence (max 90 characters) that adds a concrete detail from the caption, such
  as the punchline's setup, the look's key piece, or the place's area and specialty. Not a review.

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
                "section": it.get("section", DEFAULT_SECTION),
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
                    "comments": int(st.get("commentCount", 0) or 0),
                    "shares": None,  # YouTube does not share this number
                    "duration": parse_duration(v.get("contentDetails", {}).get("duration", "")),
                    "category": cat,
                    "section": "videos",
                    "regions": [region],
                }
    return list(items.values())


def first_int(d: dict, *keys: str) -> int | None:
    """The largest of the given numeric fields (Apify fills different ones per post type)."""
    vals = [int(d[k]) for k in keys if isinstance(d.get(k), (int, float)) and d[k] >= 0]
    return max(vals) if vals else None


def section_for(post: dict, sections: dict[str, str]) -> str:
    """The section of the account we asked for. Collab reels can have another owner, so also check inputUrl."""
    owner = (post.get("ownerUsername") or "").lower()
    if owner in sections:
        return sections[owner]
    source = str(post.get("inputUrl") or post.get("input") or "").lower().rstrip("/")
    for name, sec in sections.items():
        if source.endswith("/" + name) or source == name:
            return sec
    return DEFAULT_SECTION


def fetch_instagram(token: str) -> list[dict]:
    """This week's reels from the accounts in accounts.txt, via Apify's Instagram Reel Scraper.

    Free plan: $5 usage a month, about $2.60 per 1,000 reels, so keep accounts x INSTAGRAM_PER_ACCOUNT
    under about 400 a week."""
    sections = load_accounts()
    accounts = list(sections)
    if not accounts:
        log("  Instagram: pipeline/accounts.txt er tom, springer over")
        return []
    url = f"https://api.apify.com/v2/acts/{APIFY_ACTOR}/run-sync-get-dataset-items"
    body = {
        "username": accounts,
        "resultsLimit": INSTAGRAM_PER_ACCOUNT,
        "onlyPostsNewerThan": f"{WINDOW_DAYS} days",
        "skipPinnedPosts": True,
        "skipTrialReels": True,
    }
    try:
        r = requests.post(url, params={"token": token}, json=body, timeout=300)
        if r.status_code >= 400:
            try:
                err = r.json().get("error", {})
                detail = f"{err.get('type', '')}: {err.get('message', '')}"
            except ValueError:
                detail = r.text[:300]
            log(f"  Instagram: Apify svarede {r.status_code} ({detail}), springer over")
            return []
        rows = r.json()
    except (requests.RequestException, ValueError) as e:
        log(f"  Instagram: fejl ({e.__class__.__name__}), springer over")
        return []
    items: dict[str, dict] = {}
    if isinstance(rows, list):
        errors = [r for r in rows if isinstance(r, dict) and r.get("error")]
        for e in errors[:10]:
            log(f"  Apify: {e.get('error')} ({e.get('inputUrl') or e.get('username') or ''})")
    for p in rows if isinstance(rows, list) else []:
        code = p.get("shortCode") or p.get("code")
        if not code or code in items or p.get("error"):
            continue
        caption = (p.get("caption") or "").strip()
        ts = p.get("timestamp") or ""
        if isinstance(ts, (int, float)):
            ts = datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        items[code] = {
            "id": f"ig_{code}",
            "video_id": code,
            "platform": "instagram",
            "url": p.get("url") or f"https://www.instagram.com/reel/{code}/",
            "title": (caption.splitlines() or [""])[0][:120],
            "description": caption,
            "tags": p.get("hashtags") or [],
            "channel": p.get("ownerUsername") or p.get("ownerFullName") or "",
            "channel_id": str(p.get("ownerId") or p.get("ownerUsername") or ""),
            "published_at": ts,
            "thumbnail": p.get("displayUrl") or "",
            "views": first_int(p, "videoPlayCount", "videoViewCount", "playsCount", "viewsCount", "playCount", "igPlayCount", "fbPlayCount") or 0,
            "likes": first_int(p, "likesCount") or 0,
            "comments": first_int(p, "commentsCount") or 0,
            "shares": first_int(p, "sharesCount", "reshareCount", "shareCount"),
            "duration": int(p.get("videoDuration") or 0),
            "category": "",
            "section": section_for(p, sections),
            "regions": [],
        }
    per_account = Counter(it["channel"].lower() for it in items.values())
    quiet = [a for a in accounts if a not in per_account]
    log(f"  Instagram: {len(items)} reels fra {len(per_account)} af {len(accounts)} konti")
    if quiet:
        log(f"  Ingen nye reels fra: {', '.join(quiet)}")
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
        ("IG: golden retriever meets snow for the first time", "@sunnygolden", 2, 2_700_000, "dog first snow",
         "Hunden der møder sne for første gang", "Ren glæde i hvert eneste hop.", 10),
        ("IG: tiny kitchen, perfect pancake flip", "@morgenmad", 3, 950_000, "pancake flip",
         "Den perfekte pandekagevending", "Et lille køkken og en stor sejr.", 8),
        ("IG: grandpa learns the trending dance", "@farfardanser", 1, 1_600_000, "grandpa trending dance",
         "Farfar lærer ugens dans", "Han har styr på trinene, og hele familien griner.", 9),
    ]
    items = []
    for i, (title, channel, days, views, trend, tda, nda, score) in enumerate(samples):
        items.append({
            "id": f"mock_{i}",
            "video_id": "",
            "platform": "instagram",
            "section": ["satire", "mode", "spisesteder"][i % 3],
            "url": "",
            "title": title.removeprefix("IG: "),
            "description": "",
            "tags": [],
            "channel": channel,
            "channel_id": channel.lower().replace(" ", "-"),
            "published_at": (now - timedelta(days=days, hours=i)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "thumbnail": "",
            "views": views,
            "likes": views // 30,
            "comments": views // 900,
            "shares": views // 200,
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
            if groups[gi][0].get("section") != it.get("section"):
                continue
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
    # Some reels come without a play count; likes are a rough stand-in (about 1 like per 30 plays).
    reach = it["views"] or (it.get("likes") or 0) * 30
    return reach / hours


def add_boost(items: list[dict], now: datetime) -> None:
    """How much better a reel does than the same account's other reels this week (views per hour vs median)."""
    by_creator: dict[str, list[float]] = defaultdict(list)
    for it in items:
        by_creator[it["channel"]].append(popularity(it, now))
    medians = {}
    for c, vals in by_creator.items():
        vals = sorted(vals)
        medians[c] = vals[len(vals) // 2] if vals else 0
    for it in items:
        m = medians.get(it["channel"]) or 0
        it["boost"] = popularity(it, now) / m if m > 0 else 1.0


def percentile_of(items: list[dict], key: str, out: str) -> None:
    by_platform: dict[str, list[dict]] = defaultdict(list)
    for it in items:
        by_platform[(it["platform"], it.get("section"))].append(it)
    for plist in by_platform.values():
        plist.sort(key=lambda x: x.get(key, 0))
        n = len(plist)
        for i, it in enumerate(plist):
            it[out] = (i + 1) / n if n > 1 else 1.0


def add_percentiles(items: list[dict], now: datetime) -> None:
    """Rank each item against others from the same platform."""
    by_platform: dict[str, list[dict]] = defaultdict(list)
    for it in items:
        by_platform[(it["platform"], it.get("section"))].append(it)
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
        if len(chosen) >= MAX_PER_SECTION:
            stats["cut_max_items"] += 1
            it["status"] = "ikke plads i feedet"
            continue
        creator = (it["platform"], it["channel_id"] or it["channel"])
        if per_creator[creator] >= MAX_PER_CREATOR:
            stats["cut_max_per_creator"] += 1
            it["status"] = "max 2 pr. skaber"
            continue
        if per_platform[it["platform"]] >= platform_cap:
            stats["cut_platform_share"] += 1
            it["status"] = "max 40% pr. platform"
            continue
        per_creator[creator] += 1
        per_platform[it["platform"]] += 1
        it["status"] = "vist i feedet"
        chosen.append(it)
    return chosen


# ---------------------------------------------------------------- main

def capitalize(text: str) -> str:
    return text[:1].upper() + text[1:]


def log(msg: str) -> None:
    print(msg, flush=True)


def public_item(it: dict) -> dict:
    return {
        "id": it["id"],
        "section": it.get("section", DEFAULT_SECTION),
        "platform": it["platform"],
        "video_id": it["video_id"],
        "url": it["url"],
        "title": it["title_da"] or it["title"],
        "original_title": it["title"],
        "note": it["note_da"],
        "creator": it["channel"],
        "views": it["views"],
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
        yt_key = (os.environ.get("YOUTUBE_API_KEY") or "").strip()
        apify_token = (os.environ.get("APIFY_TOKEN") or "").strip()
        if not yt_key and not apify_token:
            sys.exit("APIFY_TOKEN mangler. Brug --mock for at teste uden nøgler.")
        raw = []
        if yt_key:
            raw += fetch_youtube(yt_key)
        if apify_token:
            raw += fetch_instagram(apify_token)
        if not raw:
            # Exit with an error so nothing is committed and last week's feed stays online.
            sys.exit("Ingen videoer hentet denne gang. Sidste uges feed bliver liggende.")
    stats["fetched"] = len(raw)
    for it in raw:
        stats[f"fetched_{it['platform']}"] += 1
        it["status"] = ""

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
            it["status"] = "ældre end 7 dage"
    log(f"  {len(fresh)} fra de sidste {WINDOW_DAYS} dage")
    add_boost(fresh, now)

    log("2. Vibe check")
    if mock:
        verdicts = mock_vibe_check(fresh)
    else:
        gkey = (os.environ.get("GEMINI_API_KEY") or "").strip()
        if not gkey:
            sys.exit("GEMINI_API_KEY mangler. Brug --mock for at teste uden nøgler.")
        verdicts = gemini_vibe_check(fresh, gkey)

    kept = []
    for it in fresh:
        v = verdicts.get(it["id"])
        if not v:
            stats["rejected_no_verdict"] += 1
            it["status"] = "ikke vurderet"
            continue
        if not v.get("keep"):
            stats[f"rejected_{v.get('reason') or 'other'}"] += 1
            it["status"] = f"afvist: {v.get('reason') or 'other'}"
            it["vibe_score"] = int(v.get("vibe_score", 0) or 0)
            continue
        if int(v.get("vibe_score", 0)) < MIN_SCORE:
            stats["rejected_low_score"] += 1
            it["status"] = "for lav vibe score"
            it["vibe_score"] = int(v.get("vibe_score", 0) or 0)
            continue
        it.update({
            "vibe_score": int(v["vibe_score"]),
            "trend": v.get("trend", ""),
            "title_da": capitalize((v.get("title_da") or "").strip()),
            "note_da": capitalize((v.get("note_da") or "").strip()),
        })
        kept.append(it)
    stats["passed_vibe_check"] = len(kept)

    log("3. Grupperer gentagelser og rangerer")
    add_percentiles(kept, now)
    for it in kept:
        it.setdefault("boost", 1.0)
    percentile_of(kept, "boost", "boost_percentile")
    for it in kept:
        # Reach this week, how much it beats the account's normal level, and how good the vibe is.
        it["rank_score"] = 0.4 * it["percentile"] + 0.3 * it["boost_percentile"] + 0.3 * it["vibe_score"] / 10
    best = []
    for group in group_repeats(kept):
        group.sort(key=lambda x: x["rank_score"], reverse=True)
        top = group[0]
        top["also_seen"] = len(group) - 1
        stats["merged_repeats"] += len(group) - 1
        for dup in group[1:]:
            dup["status"] = "gentagelse af samme trend"
        best.append(top)
    chosen = []
    for sid in SECTIONS:
        part = [it for it in best if it.get("section", DEFAULT_SECTION) == sid]
        picked = select_fair(part, stats)
        if picked:
            log(f"  {SECTIONS[sid]}: {len(picked)} vist")
        chosen += picked
    stats["shown"] = len(chosen)

    return {
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "mock": mock,
        "sheet": SHEET_NAME,
        "_rows": raw,
        "sections": [
            {"id": sid, "label": label,
             "items": [public_item(it) for it in chosen if it.get("section", DEFAULT_SECTION) == sid]}
            for sid, label in SECTIONS.items()
            if any(it.get("section", DEFAULT_SECTION) == sid for it in chosen)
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
    rows = feed.pop("_rows")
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
    save_thumbnails(feed, out.parent / "thumbs")
    out.write_text(json.dumps(feed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log(f"Gemt i {out}")
    sheet = out.parent / SHEET_NAME
    write_sheet(rows, sheet)
    log(f"Excel-ark gemt i {sheet}")


def save_thumbnails(feed: dict, folder: Path) -> None:
    """Keep small copies of the cover images: Instagram's image links expire after a few days."""
    from io import BytesIO

    from PIL import Image

    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.jpg"):
        old.unlink()
    saved = 0
    for section in feed["sections"]:
        for it in section["items"]:
            url = it.get("thumbnail") or ""
            it["thumbnail"] = ""
            if not url.startswith("http"):
                continue
            try:
                for attempt in range(2):
                    try:
                        r = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
                        r.raise_for_status()
                        break
                    except requests.ConnectionError:
                        if attempt:
                            raise
                        time.sleep(3)
                img = Image.open(BytesIO(r.content)).convert("RGB")
                img.thumbnail((480, 960))
                name = re.sub(r"[^A-Za-z0-9_-]", "_", it["id"]) + ".jpg"
                img.save(folder / name, "JPEG", quality=78, optimize=True, progressive=True)
                it["thumbnail"] = f"thumbs/{name}"
                saved += 1
            except Exception as e:  # a missing cover is fine; the app shows a calm placeholder
                log(f"  Billede mangler for {it['id']} ({e.__class__.__name__})")
    log(f"  {saved} billeder gemt")


SHEET_COLUMNS = [
    ("Kategori", "section"), ("Platform", "platform"), ("Titel", "title"), ("Skaber", "channel"), ("Visninger", "views"),
    ("Likes", "likes"), ("Kommentarer", "comments"), ("Delinger", "shares"), ("Udgivet", "published_at"),
    ("Gange over kontoens normale", "boost"), ("Vibe score", "vibe_score"), ("Status", "status"), ("Link", "url"),
]


def write_sheet(rows: list[dict], path: Path) -> None:
    """All fetched videos, most viewed first. Semicolons and a BOM so Danish Excel opens it directly."""
    rows = sorted(rows, key=lambda r: r.get("views") or 0, reverse=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow([c for c, _ in SHEET_COLUMNS])
        for r in rows:
            out = []
            for _, key in SHEET_COLUMNS:
                v = r.get(key)
                if key == "boost" and v is not None:
                    v = f"{v:.1f}".replace(".", ",")
                if key == "published_at" and v:
                    v = str(v)[:10]
                if key == "section":
                    v = SECTIONS.get(v, v)
                if key == "platform":
                    v = {"youtube": "YouTube", "instagram": "Instagram"}.get(v, v)
                out.append("" if v is None else v)
            w.writerow(out)


if __name__ == "__main__":
    main()
