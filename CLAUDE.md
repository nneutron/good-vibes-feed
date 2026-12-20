# Good Vibes Feed

A personal lifestyle app for one person. It shows a calm, positive feed of short videos that are trending on YouTube and Instagram right now, and leaves out politics, news, rage-bait, celebrity drama, clickbait and repeated copies of the same viral clip. Every week it also produces a spreadsheet (Excel) of all fetched videos, sorted by views. All text the user sees is in Danish.

## Goal: a sustainable setup

Sustainable here means it keeps working for a long time with no money and almost no upkeep:

1. Free plans only. No paid services, no database, no login, no credit card.
2. Official APIs first. Scrapers break and can be blocked, so a scraped source is always an extra, never the only source. If a source fails, the run continues with the others and the feed still updates.
3. One run a week. Small volumes, well inside every free quota.
4. Nothing to maintain by hand after setup. Keys live in GitHub secrets.

## How we work

Build the smallest working version first, then add one source or section at a time. Keep the user's manual work to a minimum: do everything you can yourself (code, git, config) and only hand over steps that need the user's accounts or keys. Explain those steps in short, plain Danish, one step at a time. Ask before choosing anything hard to change later.

## Sources

| Source | How | Gives | Cost | Status |
| --- | --- | --- | --- | --- |
| YouTube | Official Data API v3, `chart=mostPopular`, categories 23 Comedy, 24 Entertainment, 15 Pets & Animals, regions DK, US, GB | views, likes, comments | Free, 10,000 units a day, a run uses about 9. No billing account needed | Built |
| Instagram | Apify actor `apify/instagram-hashtag-scraper`, `resultsType: reels`, about 30 reels per hashtag | plays (views), likes, comments, shares when Apify has them | Apify Free plan: $5 usage a month, no card | Built, optional (runs only when `APIFY_TOKEN` is set) |

What Instagram allows, as of December 2026: there is no official API for trending content or for other people's view or share counts. Meta's official hashtag API (Instagram Public Content Access) returns only likes and comments, allows 30 hashtags per 7 days, and needs a Business account, a Facebook page and a Meta developer app. Views are only available through scraping (Apify), which is against Instagram's terms and may break. That is why YouTube stays as the official backbone and Instagram is an extra source. Shares are not available officially on either platform; the sheet shows them only when Apify returns them.

Later sources to test, each with one small run first: TikTok via Apify, Reddit through a free OAuth app, Pinterest Trends, Google Trends, Spotify charts, Kultunaut and AOK.dk.

## Architecture

| Part | What | Where |
| --- | --- | --- |
| Pipeline | Python script: fetch from all sources that have keys, vibe check with Gemini, group repeats, rank fairly, write `site/feed.json` and `site/videoer.csv` | `pipeline/run.py` |
| Spreadsheet | `site/videoer.csv`: every fetched video, most viewed first, with platform, title, creator, views, likes, comments, shares, date, vibe score, status (shown or why not) and link. Semicolons and UTF-8 BOM so Danish Excel opens it directly. Linked from the app's footer | `site/` |
| Schedule | GitHub Actions runs the pipeline every Monday and on demand, commits both files, deploys the site | `.github/workflows/pipeline.yml` |
| App | Static web app (HTML, CSS, JavaScript, no build step) that reads `feed.json`. Mobile first, installable on the phone home screen. Plays YouTube and Instagram embeds in a sheet | `site/` |
| Hosting | GitHub Pages. The repo must be public for Pages to be free | |
| User data | Likes, saves and hides live in the browser's localStorage | |

Secrets in GitHub Actions: `YOUTUBE_API_KEY`, `GEMINI_API_KEY`, `APIFY_TOKEN`. Optional variable: `GEMINI_MODEL` (default `gemini-3.1-flash-lite`). Never put keys in the repo. `feed.json` and `videoer.csv` hold only public video metadata.

## Sections

| Section (Danish label) | What it shows | Region | Phase |
| --- | --- | --- | --- |
| Virale videoer | Fun, wholesome or clever clips from YouTube and Instagram, last 7 days, one per trend | Global | 1 |
| Dansk mode | Styles and looks rising in Denmark | DK | 2 |
| Trending opskrifter | Dishes Danes are cooking right now | DK | 2 |
| Interiør & hygge | Home and interior trends | DK | 3 |
| Trending musik | Songs climbing in Denmark this week | DK | 3 |
| Weekendidéer | Things to do near Copenhagen this weekend | DK | 3 |

## Pipeline rules

Keep only items posted in the last 7 days. Vibe check in batches of 20; show an item only if `keep` is true and `vibe_score` is 7 or more. The prompt and JSON schema are in `pipeline/run.py`.

Keep: wholesome humor, animals, clever edits, relatable skits, fun trending audio, impressive skills. Reject: politics, news, tragedy, accidents, violence, rage-bait, mean pranks, toxic arguments, celebrity drama, ads, clickbait, sexual content. When unsure, reject.

Fairness: judge the content, never the people in it. A creator's race, gender, sexuality, religion, age, body, disability, accent or language is never a reason to reject. Apply the politics rule the same way to every side. Rank each item against others from the same platform (percentile of views per hour), so a platform with bigger numbers does not crowd out the other. Show one item per trend, at most 2 per creator, and no platform above 40% of the feed when more than one platform is present. Log how many items were kept and why others were rejected; the same reasons appear in the sheet's Status column.

Settings as environment variables: `REGIONS`, `CATEGORIES`, `WINDOW_DAYS` (7), `MIN_SCORE` (7), `MAX_PER_CREATOR` (2), `MAX_SOURCE_SHARE` (0.4), `MAX_ITEMS` (30), `INSTAGRAM_HASHTAGS` (funnyanimals, wholesome, dogsofinstagram, catsofinstagram, satisfying, relatable), `INSTAGRAM_PER_TAG` (30).

## Design

The look is defined in `docs/design/`. Read `docs/design/README.md` first, then `docs/design/tokens.json`, and copy the values exactly. The design covers the look only: you decide navigation, buttons and gestures, as long as they fit the calm style. Fonts: Fraunces and Inter from Google Fonts. The online version of the design system is at https://claude.ai/artifact/EKUo4moc6TNavNMwUPzP3C.

## Status

Phase 1 is built with YouTube and Instagram (via Apify) and the weekly spreadsheet. `site/feed.json` and `site/videoer.csv` hold mock data until the first real run.

## Next steps

1. The user creates a YouTube key, a Gemini key and an Apify token, adds the three secrets, makes the repo public and sets Pages to GitHub Actions (see `README.md`).
2. Run the workflow once and check the log and the sheet: how many items were kept and why others were rejected, and how much Apify usage the run cost. Tune hashtags and the prompt if needed.
3. Phase 2: Dansk mode and Trending opskrifter. Test each new source with one small run first.
