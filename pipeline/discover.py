#!/usr/bin/env python3
"""Find accounts similar to the ones in pipeline/accounts.txt, using Instagram's own "related profiles".

Run by hand from GitHub Actions (Run workflow, tick "discover"). Prints suggestions per category; nothing is saved.
"""

import json
import os
import sys
from collections import defaultdict

import requests

sys.path.insert(0, os.path.dirname(__file__))
from run import load_accounts  # noqa: E402

token = (os.environ.get("APIFY_TOKEN") or "").strip()
if not token:
    sys.exit("APIFY_TOKEN mangler.")

accounts = load_accounts()
only = [a.strip().lower() for a in os.environ.get("DISCOVER_SEEDS", "").split(",") if a.strip()]
seeds = [a for a in accounts if not only or a in only]
body = {
    "directUrls": [f"https://www.instagram.com/{a}/" for a in seeds],
    "resultsType": "details",
    "resultsLimit": 1,
}
r = requests.post(
    "https://api.apify.com/v2/acts/apify~instagram-scraper/run-sync-get-dataset-items",
    params={"token": token}, json=body, timeout=600,
)
r.raise_for_status()
suggestions: dict[str, dict[str, set]] = defaultdict(lambda: defaultdict(set))
for p in r.json():
    user = (p.get("username") or "").lower()
    if not user:
        print("Fejl:", json.dumps(p)[:200])
        continue
    section = accounts.get(user, "?")
    print(f"{section:12} {user:28} følgere={p.get('followersCount')} opslag={p.get('postsCount')} navn={p.get('fullName')!r}")
    for rel in p.get("relatedProfiles") or []:
        name = (rel.get("username") or "").lower()
        if name and name not in accounts and not rel.get("is_private"):
            suggestions[section][name].add(user)

print("\nFORSLAG (konto: kommer fra)")
for section, names in suggestions.items():
    print(f"\n[{section}]")
    for name, src in sorted(names.items(), key=lambda kv: -len(kv[1])):
        print(f"{name}  # {', '.join(sorted(src))}")
