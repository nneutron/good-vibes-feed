#!/usr/bin/env python3
"""Good Vibes Feed pipeline: makes the weekly edition.

Fetches this week's reels and posts from the accounts in pipeline/accounts.txt through Apify,
runs a vibe check with Gemini, groups repeats, ranks within each category, saves small copies of
the videos and images so they play on the site, and writes site/feed.json and site/videoer.csv.
YouTube is optional and off unless YOUTUBE_API_KEY is set.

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
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "site" / "feed.json"
SHEET_NAME = "videoer.csv"  # written next to feed.json, opens in Excel
MEDIA_DIR = "media"         # next to feed.json; published from the "media" branch, not committed to main


def env_list(name: str, default: str) -> list[str]:
    return [x.strip() for x in os.environ.get(name, default).split(",") if x.strip()]


WINDOW_DAYS = int(os.environ.get("WINDOW_DAYS", "7"))
MIN_SCORE = int(os.environ.get("MIN_SCORE", "7"))
MAX_PER_CREATOR = int(os.environ.get("MAX_PER_CREATOR", "3"))
MAX_PER_SECTION = int(os.environ.get("MAX_PER_SECTION", "15"))
MAX_SOURCE_SHARE = float(os.environ.get("MAX_SOURCE_SHARE", "0.4"))
MAX_VIDEO_SECONDS = int(os.environ.get("MAX_VIDEO_SECONDS", "240"))
BATCH_SIZE = 20
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.1-flash-lite")

# Instagram via Apify: the source. The Instagram Scraper returns reels, photos and carousels.
ACCOUNTS_FILE = Path(__file__).resolve().parent / "accounts.txt"
INSTAGRAM_PER_ACCOUNT = int(os.environ.get("INSTAGRAM_PER_ACCOUNT", "10"))
APIFY_ACTOR = os.environ.get("APIFY_ACTOR", "apify~instagram-scraper")
# Some profiles (age-restricted) can't be read by the main scraper; the reel scraper still gets their reels.
APIFY_REEL_ACTOR = os.environ.get("APIFY_REEL_ACTOR", "apify~instagram-reel-scraper")

# YouTube (off unless YOUTUBE_API_KEY is set)
REGIONS = env_list("REGIONS", "DK,US,GB")
CATEGORIES = env_list("CATEGORIES", "23,24,15")  # Comedy, Entertainment, Pets & Animals

# Section id -> Danish label, in the order the app shows them.
SECTIONS = {
    "satire": "Satire",
    "mode": "Dansk mode",
    "opskrifter": "Opskrifter",
    "spisesteder": "Spisesteder",
    "videos": "Virale videoer",
}
DEFAULT_SECTION = "videos"

SECTION_RULES = {
    "videos": "Fun, wholesome or clever clips. Use the general lists as written.",
    "satire": ("Danish satire and sketch comedy. Playful satire about public figures, politics, media and "
               "everyday life is welcome when it is witty and not hateful; apply it the same way to every side. "
               "Still reject real news footage, tragedy, violence, harassment and content that punches down."),
    "mode": ("Danish fashion: outfits, styling, looks, hair and make-up. Creators often tag brands; that is fine "
             "when the post is really about the style. Reject pure sales pitches, posts whose main point is a "
             "discount code or giveaway, and body shaming."),
    "opskrifter": ("Recipes and cooking at home: dishes, salads, baking, drinks, kitchen tips. Tagged products are "
                   "fine when the post is really a recipe. Reject pure ads, giveaways and diet shaming."),
    "spisesteder": ("Places to eat and drink, mainly in Denmark: restaurants, cafés, bakeries, bars, street food. "
                    "Invited visits are fine when the post shows the place and the food. Reject pure ads, "
                    "giveaways, home recipes (they belong in opskrifter) and harsh takedowns of a place."),
}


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


# ---------------------------------------------------------------- vibe check

VIBE_PROMPT = """You pick posts for a calm weekly edition of the best Instagram posts for one person in
Denmark. For each item below, decide if it belongs. Each item has a section; the section's rule comes
first, then the general lists.

SECTION RULES:
""" + "\n".join(f"- {k}: {v}" for k, v in SECTION_RULES.items()) + """

GENERAL KEEP: wit, warmth, real skill, inspiration, good taste, things worth trying.
GENERAL REJECT: real news, tragedy, accidents, violence, rage-bait, mean pranks, toxic arguments,
harassment, celebrity drama, pure ads and giveaways, clickbait, sexual content. When unsure, reject.

Fairness: judge the content, never the people in it. A creator's race, gender, sexuality, religion,
age, body, disability, accent or language is never a reason to reject. Apply satire and politics
rules the same way to every side.

For every item return:
- id: the item's id, unchanged
- keep: true or false
- vibe_score: 0-10, how good it is for its section. Satire: how funny and clever. Mode: how
  inspiring the style is. Opskrifter: how much you want to make it. Spisesteder: how much you want
  to go there. Videos: how warm and joyful. Give 7 or more only if you would happily recommend it.
- section: the section id the post fits best (satire, mode, opskrifter, spisesteder), or "none".
  Creators post across topics: a fashion creator's recipe fits opskrifter, a food blogger's
  restaurant visit fits spisesteder. Judge keep and vibe_score for that best section.
- reason: if rejected, one of: politics, news, tragedy, accident, violence, rage_bait, mean_prank,
  toxic, celebrity_drama, ad, clickbait, sexual, wrong_section (fits no section), unsure, other. If kept: "ok".
- trend: a short lowercase English key naming the trend, meme, dish or place, so that copies of the
  same viral clip or the same trend get the same key (e.g. "dog learns to wave")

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
            "section": {"type": "STRING", "enum": ["satire", "mode", "opskrifter", "spisesteder", "none"]},
            "reason": {"type": "STRING"},
            "trend": {"type": "STRING"},
        },
        "required": ["id", "keep", "vibe_score", "section", "reason", "trend"],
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
                "section": it.get("section", DEFAULT_SECTION),
                "kind": it.get("kind", "video"),
                "creator": it["channel"],
                "caption": it["description"][:600],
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
            verdicts = json.loads(data["candidates"][0]["content"]["parts"][0]["text"])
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
    "politics": ["election", "valgkamp"],
    "news": ["breaking", "nyheder:"],
    "ad": ["giveaway", "rabatkode"],
}


def mock_vibe_check(items: list[dict]) -> dict[str, dict]:
    out = {}
    for it in items:
        text = it["description"].lower()
        reason = next((r for r, words in REJECT_WORDS.items() if any(w in text for w in words)), "ok")
        keep = reason == "ok"
        out[it["id"]] = {"id": it["id"], "keep": keep, "vibe_score": it.get("mock_score", 8) if keep else 2,
                         "reason": reason, "trend": it.get("mock_trend", it["id"])}
    return out


# ---------------------------------------------------------------- captions

TAG = r"[#@][\w.æøåÆØÅ]+"


def clean_caption(caption: str) -> str:
    """The post's own text, as written, without the block of hashtags at the end."""
    lines = [ln.rstrip() for ln in (caption or "").strip().splitlines()]
    # drop trailing lines that are only hashtags/mentions, dots or empty
    while lines and re.fullmatch(rf"\s*(({TAG})\s*|[.·•\-_]\s*)*", lines[-1]):
        lines.pop()
    text = "\n".join(lines).strip()
    text = re.sub(rf"(\s+#[\w.æøåÆØÅ]+)+\s*$", "", text).strip()  # hashtags at the end of the last line
    return re.sub(r"\n{3,}", "\n\n", text)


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
            params = {"part": "snippet,statistics,contentDetails", "chart": "mostPopular", "regionCode": region,
                      "videoCategoryId": cat, "maxResults": 50, "key": api_key}
            r = requests.get("https://www.googleapis.com/youtube/v3/videos", params=params, timeout=30)
            if r.status_code != 200:
                log(f"  YouTube {region}/{cat}: fejl {r.status_code}, springer over")
                continue
            for v in r.json().get("items", []):
                vid = v["id"]
                if vid in items:
                    continue
                sn, st = v.get("snippet", {}), v.get("statistics", {})
                thumbs = sn.get("thumbnails", {})
                items[vid] = {
                    "id": f"yt_{vid}", "video_id": vid, "platform": "youtube", "kind": "video",
                    "url": f"https://www.youtube.com/watch?v={vid}",
                    "title": sn.get("title", ""), "description": sn.get("description", ""),
                    "channel": sn.get("channelTitle", ""), "channel_id": sn.get("channelId", ""),
                    "published_at": sn.get("publishedAt", ""),
                    "thumbnail": (thumbs.get("high") or thumbs.get("medium") or {}).get("url", ""),
                    "images": [], "video_url": "",
                    "views": int(st.get("viewCount", 0) or 0), "likes": int(st.get("likeCount", 0) or 0),
                    "comments": int(st.get("commentCount", 0) or 0), "shares": None,
                    "duration": parse_duration(v.get("contentDetails", {}).get("duration", "")),
                    "section": "videos",
                }
    return list(items.values())


def first_int(d: dict, *keys: str) -> int | None:
    """The largest of the given numeric fields (Apify fills different ones per post type)."""
    vals = [int(d[k]) for k in keys if isinstance(d.get(k), (int, float)) and d[k] >= 0]
    return max(vals) if vals else None


def section_for(post: dict, sections: dict[str, str]) -> str:
    """The section of the account we asked for. Collab posts can have another owner, so also check inputUrl."""
    owner = (post.get("ownerUsername") or "").lower()
    if owner in sections:
        return sections[owner]
    source = str(post.get("inputUrl") or "").lower().rstrip("/")
    for name, sec in sections.items():
        if source.endswith("/" + name) or source == name:
            return sec
    return DEFAULT_SECTION


def apify_run(actor: str, body: dict, token: str) -> list:
    url = f"https://api.apify.com/v2/acts/{actor}/run-sync-get-dataset-items"
    try:
        r = requests.post(url, params={"token": token}, json=body, timeout=900)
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
    return rows if isinstance(rows, list) else []


def username_of(source: str) -> str:
    return re.sub(r"^https?://(www\.)?instagram\.com/", "", str(source or "")).strip("/").lstrip("@").lower()


def parse_post(p: dict, sections: dict[str, str]) -> dict | None:
    code = p.get("shortCode")
    if not code or p.get("isPinned"):
        return None
    ptype = (p.get("type") or "").lower()
    if ptype == "video" or p.get("videoUrl"):
        kind, images = "video", []
    elif ptype == "sidecar":
        kind = "carousel"
        images = [u for u in (p.get("images") or []) if isinstance(u, str)]
        images = images or [c.get("displayUrl") for c in p.get("childPosts") or [] if c.get("displayUrl")]
    else:
        kind = "image"
        images = [p["displayUrl"]] if p.get("displayUrl") else []
    caption = p.get("caption") or ""
    ts = p.get("timestamp") or ""
    if isinstance(ts, (int, float)):
        ts = datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "id": f"ig_{code}",
        "video_id": code,
        "platform": "instagram",
        "kind": kind,
        "url": p.get("url") or f"https://www.instagram.com/p/{code}/",
        "title": clean_caption(caption),
        "description": caption,
        "channel": p.get("ownerUsername") or username_of(p.get("inputUrl")),
        "channel_id": str(p.get("ownerId") or p.get("ownerUsername") or ""),
        "published_at": ts,
        "thumbnail": p.get("displayUrl") or "",
        "images": images[:10],
        "video_url": p.get("videoUrl") or "",
        "views": first_int(p, "videoPlayCount", "videoViewCount", "igPlayCount") or 0,
        "likes": first_int(p, "likesCount") or 0,
        "comments": first_int(p, "commentsCount") or 0,
        "shares": first_int(p, "sharesCount", "reshareCount"),
        "duration": int(p.get("videoDuration") or 0),
        "section": section_for(p, sections),
    }


def fetch_instagram(token: str) -> list[dict]:
    """This week's reels, photos and carousels from the accounts in accounts.txt.

    Free plan: $5 usage a month, roughly $2.30-2.70 per 1,000 posts, so keep
    accounts x INSTAGRAM_PER_ACCOUNT under about 400 a week."""
    sections = load_accounts()
    if not sections:
        log("  Instagram: pipeline/accounts.txt er tom, springer over")
        return []
    rows = apify_run(APIFY_ACTOR, {
        "directUrls": [f"https://www.instagram.com/{a}/" for a in sections],
        "resultsType": "posts",
        "resultsLimit": INSTAGRAM_PER_ACCOUNT,
        "onlyPostsNewerThan": f"{WINDOW_DAYS} days",
        "addParentData": False,
    }, token)

    restricted = []
    for p in rows:
        if isinstance(p, dict) and "restricted" in str(p.get("error", "")).lower():
            name = username_of(p.get("inputUrl"))
            if name in sections:
                restricted.append(name)
    if restricted:
        log(f"  Henter reels fra begrænsede profiler med reel-scraperen: {', '.join(restricted)}")
        rows += apify_run(APIFY_REEL_ACTOR, {
            "username": restricted,
            "resultsLimit": INSTAGRAM_PER_ACCOUNT,
            "onlyPostsNewerThan": f"{WINDOW_DAYS} days",
            "skipPinnedPosts": True,
        }, token)

    items: dict[str, dict] = {}
    for p in rows:
        if not isinstance(p, dict):
            continue
        if p.get("error"):
            log(f"  Apify: {p.get('error')} ({p.get('inputUrl') or ''})")
            continue
        it = parse_post(p, sections)
        if it and it["video_id"] not in items:
            items[it["video_id"]] = it
    per_account = Counter(it["channel"].lower() for it in items.values())
    kinds = Counter(it["kind"] for it in items.values())
    quiet = [a for a in sections if a not in per_account]
    log(f"  Instagram: {len(items)} opslag fra {len(per_account)} af {len(sections)} konti "
        f"({kinds['video']} videoer, {kinds['image']} billeder, {kinds['carousel']} karruseller)")
    if quiet:
        log(f"  Intet nyt fra: {', '.join(quiet)}")
    return list(items.values())


def mock_items() -> list[dict]:
    now = datetime.now(timezone.utc)
    samples = [
        ("satire", "video", "drp3", "Kort eller billet, tak.\n\nNår kontrollen tager det lidt for seriøst 🎫 #satire #p3", 480_000),
        ("satire", "video", "skeptiske_bella", "Skeptiske Bella tester julens nye trends, så du ikke behøver.", 210_000),
        ("satire", "video", "detsortehul", "Ugens nyheder, som de burde være blevet fortalt.", 95_000),
        ("mode", "carousel", "lunaklestrup", "Tre måder at style den lange uldfrakke på i december ❄️", 0),
        ("mode", "video", "wilen_store", "Nyt i butikken: strik i havremel og en ternet nederdel.", 31_000),
        ("mode", "image", "ellakarberg", "Søndagstøj.", 0),
        ("opskrifter", "video", "salatboden", "Vintersalat med bagt græskar, granatæble og ristede hasselnødder 🎃\n\nOpskrift i kommentarerne.\n.\n.\n#salat #vintersalat #opskrift", 150_000),
        ("opskrifter", "carousel", "salatboden", "Julefrokostens bedste rødkålssalat. Gem den til juleaften.", 0),
        ("opskrifter", "video", "busrasezeryilmaz", "Hjemmelavet pide med spinat og feta.", 88_000),
        ("spisesteder", "video", "albertkorvell", "Stadig På Kortet ep. 3: Les Trois Cochons på Værnedamsvej.", 136_000),
        ("spisesteder", "image", "dorthe.loves.food", "Morgenbrød hos Juno the Bakery på Østerbro 🥐", 0),
        ("spisesteder", "video", "matipichci", "GIVEAWAY: vind et gavekort, brug rabatkode MATI10", 30_000),
    ]
    items = []
    for i, (section, kind, user, caption, views) in enumerate(samples):
        items.append({
            "id": f"mock_{i}", "video_id": "", "platform": "instagram", "kind": kind, "url": "",
            "title": clean_caption(caption), "description": caption,
            "channel": user, "channel_id": user,
            "published_at": (now - timedelta(days=i % 6, hours=i)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "thumbnail": "", "images": [], "video_url": "",
            "views": views, "likes": 1500 + i * 700, "comments": 40 + i, "shares": None,
            "duration": 45 if kind == "video" else 0, "section": section,
            "mock_trend": f"t{i}", "mock_score": 7 + i % 3,
        })
    return items


# ---------------------------------------------------------------- grouping and ranking

WORD = re.compile(r"[a-z0-9æøå]+")
STOP = {"the", "a", "an", "and", "of", "to", "in", "on", "my", "with", "for", "is", "this", "you",
        "og", "i", "på", "en", "et", "det", "den", "til", "med", "er", "at", "af", "jeg", "du"}


def words(s: str) -> set[str]:
    return {w for w in WORD.findall(s.lower()) if w not in STOP and len(w) > 1}


def jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def group_repeats(items: list[dict]) -> list[list[dict]]:
    """Group copies of the same clip or trend within a section: same trend key, or very similar text."""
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
    # Photos and some reels have no play count; likes are a rough stand-in (about 1 like per 30 plays).
    reach = it["views"] or (it.get("likes") or 0) * 30
    return reach / hours


def add_boost(items: list[dict], now: datetime) -> None:
    """How much better a post does than the same account's other posts this week."""
    by_creator: dict[str, list[float]] = defaultdict(list)
    for it in items:
        by_creator[it["channel"]].append(popularity(it, now))
    medians = {c: sorted(v)[len(v) // 2] for c, v in by_creator.items() if v}
    for it in items:
        m = medians.get(it["channel"]) or 0
        it["boost"] = popularity(it, now) / m if m > 0 else 1.0


def percentile_of(items: list[dict], key, out: str) -> None:
    """Percentile within each platform and section, so big numbers in one place don't crowd out another."""
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for it in items:
        groups[(it["platform"], it.get("section"))].append(it)
    for plist in groups.values():
        plist.sort(key=key)
        n = len(plist)
        for i, it in enumerate(plist):
            it[out] = (i + 1) / n if n > 1 else 1.0


def select_fair(items: list[dict], stats: Counter) -> list[dict]:
    items = sorted(items, key=lambda x: x["rank_score"], reverse=True)
    platforms = {it["platform"] for it in items}
    per_creator: Counter = Counter()
    per_platform: Counter = Counter()
    platform_cap = max(1, int(MAX_PER_SECTION * MAX_SOURCE_SHARE)) if len(platforms) > 1 else MAX_PER_SECTION
    chosen = []
    for it in items:
        if len(chosen) >= MAX_PER_SECTION:
            stats["cut_max_per_section"] += 1
            it["status"] = "ikke plads i kategorien"
            continue
        creator = (it["platform"], it["channel_id"] or it["channel"])
        if per_creator[creator] >= MAX_PER_CREATOR:
            stats["cut_max_per_creator"] += 1
            it["status"] = f"max {MAX_PER_CREATOR} pr. skaber"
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


# ---------------------------------------------------------------- media

def download(url: str, dest: Path) -> None:
    for attempt in range(2):
        try:
            with requests.get(url, timeout=60, stream=True, headers={"User-Agent": "Mozilla/5.0"}) as r:
                r.raise_for_status()
                with dest.open("wb") as f:
                    for chunk in r.iter_content(1 << 16):
                        f.write(chunk)
            return
        except requests.RequestException:
            if attempt:
                raise
            time.sleep(3)


def save_image(url: str, dest: Path, width: int = 720) -> bool:
    from io import BytesIO

    from PIL import Image

    try:
        r = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        img = Image.open(BytesIO(r.content)).convert("RGB")
        img.thumbnail((width, width * 2))
        img.save(dest, "JPEG", quality=80, optimize=True, progressive=True)
        return True
    except Exception as e:  # noqa: BLE001 - a missing image is fine, the app shows a calm placeholder
        log(f"  Billede mangler: {dest.name} ({e.__class__.__name__})")
        return False


def save_video(url: str, dest: Path) -> bool:
    """A small copy that plays on the site: 540 px wide H.264, quiet bitrate, starts streaming at once."""
    if not shutil.which("ffmpeg"):
        log("  ffmpeg mangler, kan ikke gemme videoer")
        return False
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "in.mp4"
        try:
            download(url, src)
        except requests.RequestException as e:
            log(f"  Video kunne ikke hentes: {dest.name} ({e.__class__.__name__})")
            return False
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-t", str(MAX_VIDEO_SECONDS),
               "-vf", "scale='min(540,iw)':-2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "29",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(dest)]
        done = subprocess.run(cmd, capture_output=True, text=True)
        if done.returncode != 0:
            log(f"  Video kunne ikke omkodes: {dest.name} ({done.stderr.strip()[:120]})")
            return False
    return True


def save_media(chosen: list[dict], folder: Path, stats: Counter) -> list[dict]:
    """Saves covers, carousel images and videos for the chosen posts. Drops posts whose media failed."""
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    kept = []
    for it in chosen:
        base = re.sub(r"[^A-Za-z0-9_-]", "_", it["id"])
        cover = ""
        if it["thumbnail"] and save_image(it["thumbnail"], folder / f"{base}-cover.jpg"):
            cover = f"{MEDIA_DIR}/{base}-cover.jpg"
        local_images = []
        for n, url in enumerate(it["images"][:10]):
            if url and save_image(url, folder / f"{base}-{n}.jpg", width=1080):
                local_images.append(f"{MEDIA_DIR}/{base}-{n}.jpg")
        video = ""
        if it["kind"] == "video" and it["platform"] == "instagram":
            if it["video_url"] and save_video(it["video_url"], folder / f"{base}.mp4"):
                video = f"{MEDIA_DIR}/{base}.mp4"
            else:
                stats["cut_media_failed"] += 1
                it["status"] = "videoen kunne ikke hentes"
                continue
        elif it["kind"] != "video" and not local_images:
            stats["cut_media_failed"] += 1
            it["status"] = "billedet kunne ikke hentes"
            continue
        it["local_cover"] = cover or (local_images[0] if local_images else "")
        it["local_images"], it["local_video"] = local_images, video
        kept.append(it)
    size = sum(f.stat().st_size for f in folder.iterdir()) / 1e6
    log(f"  Medier gemt: {len(kept)} opslag, {size:.0f} MB")
    return kept


# ---------------------------------------------------------------- main

def log(msg: str) -> None:
    print(msg, flush=True)


def public_item(it: dict) -> dict:
    return {
        "id": it["id"],
        "section": it.get("section", DEFAULT_SECTION),
        "platform": it["platform"],
        "kind": it.get("kind", "video"),
        "video_id": it["video_id"] if it["platform"] == "youtube" else "",
        "text": it["title"],
        "creator": it["channel"],
        "cover": it.get("local_cover", ""),
        "images": it.get("local_images", []),
        "video": it.get("local_video", ""),
        "published_at": it["published_at"],
        "duration": it["duration"],
    }


def run(mock: bool, with_media: bool, media_folder: Path) -> dict:
    now = datetime.now(timezone.utc)
    stats: Counter = Counter()

    log("1. Henter ugens opslag")
    if mock:
        raw = mock_items()
        log(f"  Mock: {len(raw)} eksempelopslag")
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
            # Exit with an error so nothing is committed and last week's edition stays online.
            sys.exit("Ingen opslag hentet denne gang. Sidste uges udgave bliver liggende.")
    stats["fetched"] = len(raw)
    for it in raw:
        stats[f"fetched_{it['platform']}"] += 1
        it["status"] = ""
        it["vibe_score"] = None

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
            it["status"] = f"ældre end {WINDOW_DAYS} dage"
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
        it["vibe_score"] = int(v.get("vibe_score", 0) or 0)
        best = v.get("section")
        if best in SECTION_RULES and best != "videos" and best != it.get("section"):
            # A fashion creator's recipe goes to Opskrifter, and so on.
            stats["moved_section"] += 1
            it["section"] = best
        if not v.get("keep"):
            stats[f"rejected_{v.get('reason') or 'other'}"] += 1
            it["status"] = f"afvist: {v.get('reason') or 'other'}"
            continue
        if it["vibe_score"] < MIN_SCORE:
            stats["rejected_low_score"] += 1
            it["status"] = "for lav vibe score"
            continue
        it["trend"] = v.get("trend", "")
        kept.append(it)
    stats["passed_vibe_check"] = len(kept)

    log("3. Grupperer gentagelser og rangerer")
    percentile_of(kept, lambda x: popularity(x, now), "percentile")
    percentile_of(kept, lambda x: x.get("boost", 1.0), "boost_percentile")
    for it in kept:
        # Reach this week, how much it beats the account's normal level, and how good it is.
        it["rank_score"] = 0.4 * it["percentile"] + 0.3 * it["boost_percentile"] + 0.3 * it["vibe_score"] / 10
    best = []
    for group in group_repeats(kept):
        group.sort(key=lambda x: x["rank_score"], reverse=True)
        stats["merged_repeats"] += len(group) - 1
        for dup in group[1:]:
            dup["status"] = "gentagelse af samme trend"
        best.append(group[0])
    chosen = []
    for sid in SECTIONS:
        chosen += select_fair([it for it in best if it.get("section", DEFAULT_SECTION) == sid], stats)

    if with_media and not mock:
        log("4. Gemmer videoer og billeder")
        chosen = save_media(chosen, media_folder, stats)
    for sid in SECTIONS:
        n = sum(1 for it in chosen if it.get("section") == sid)
        if n:
            log(f"  {SECTIONS[sid]}: {n} vist")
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


SHEET_COLUMNS = [
    ("Kategori", "section"), ("Type", "kind"), ("Tekst", "title"), ("Skaber", "channel"),
    ("Visninger", "views"), ("Likes", "likes"), ("Kommentarer", "comments"), ("Delinger", "shares"),
    ("Udgivet", "published_at"), ("Gange over kontoens normale", "boost"), ("Vibe score", "vibe_score"),
    ("Status", "status"), ("Link", "url"),
]
KIND_LABELS = {"video": "Video", "image": "Billede", "carousel": "Karrusel"}


def write_sheet(rows: list[dict], path: Path) -> None:
    """All fetched posts, most viewed first. Semicolons and a BOM so Danish Excel opens it directly."""
    rows = sorted(rows, key=lambda r: (r.get("views") or 0, r.get("likes") or 0), reverse=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow([c for c, _ in SHEET_COLUMNS])
        for r in rows:
            out = []
            for _, key in SHEET_COLUMNS:
                v = r.get(key)
                if key == "section":
                    v = SECTIONS.get(v, v)
                elif key == "kind":
                    v = KIND_LABELS.get(v, v)
                elif key == "title" and v:
                    v = " ".join(str(v).split())[:200]
                elif key == "boost" and v is not None:
                    v = f"{v:.1f}".replace(".", ",")
                elif key == "published_at" and v:
                    v = str(v)[:10]
                out.append("" if v is None else v)
            w.writerow(out)


def main() -> None:
    ap = argparse.ArgumentParser(description="Good Vibes Feed pipeline")
    ap.add_argument("--mock", action="store_true", help="brug eksempeldata og et falsk vibe check")
    ap.add_argument("--dry-run", action="store_true", help="vis resultatet uden at gemme")
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="hvor feed.json skal gemmes")
    args = ap.parse_args()

    out = Path(args.out)
    feed = run(args.mock, with_media=not args.dry_run, media_folder=out.parent / MEDIA_DIR)
    rows = feed.pop("_rows")
    s = feed["stats"]

    log("5. Resultat")
    log(f"  Hentet: {s.get('fetched', 0)}")
    log(f"  Bestod vibe check: {s.get('passed_vibe_check', 0)}")
    log(f"  Vist: {s.get('shown', 0)}")
    rejected = {k: v for k, v in s.items() if k.startswith(("rejected_", "cut_")) or k == "merged_repeats"}
    for k, v in sorted(rejected.items(), key=lambda kv: -kv[1]):
        log(f"    {k}: {v}")

    if args.dry_run:
        for sec in feed["sections"]:
            log(f"  {sec['label']}")
            for it in sec["items"]:
                log(f"    [{it['kind']}] {it['text'][:70]!r}  ({it['creator']})")
        log("Dry run: intet gemt.")
        return

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(feed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log(f"Gemt i {out}")
    write_sheet(rows, out.parent / SHEET_NAME)
    log(f"Excel-ark gemt i {out.parent / SHEET_NAME}")


if __name__ == "__main__":
    main()
