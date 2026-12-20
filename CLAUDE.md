# Good Vibes Feed

A personal lifestyle app for one person. It shows a calm, positive feed of what is trending online and leaves out politics, news, rage-bait, celebrity drama, clickbait and repeated copies of the same viral clip. All text the user sees is in Danish.

## How we work

Build the smallest working version first, then add one section at a time. Keep the user's manual work to a minimum: do everything you can yourself (code, git, config) and only hand over steps that need her accounts or keys. Explain those steps in short, plain Danish. Ask before choosing anything hard to change later.

Everything must run on free plans. No paid services, no database, no login.

## Architecture

| Part | What | Where |
| --- | --- | --- |
| Pipeline | Python script: fetch trending items, vibe check with Gemini, group repeats, rank fairly, write `site/feed.json` | `pipeline/run.py` |
| Schedule | GitHub Actions runs the pipeline every Monday and on demand, commits `site/feed.json`, deploys the site | `.github/workflows/` |
| App | Static web app (HTML, CSS, JavaScript, no build step) that reads `feed.json`. Mobile first, installable on the phone home screen | `site/` |
| Hosting | GitHub Pages. The repo must stay public for Pages and Actions to be free | |
| User data | Likes, saves and hides live in the browser's localStorage | |

Secrets in GitHub Actions: `YOUTUBE_API_KEY`, `GEMINI_API_KEY`. Never put keys in the repo. `feed.json` holds only public video metadata.

## Sections

| Section (Danish label) | What it shows | Region | Phase |
| --- | --- | --- | --- |
| Virale videoer | Fun, wholesome or clever clips from the last 7 days, one per trend | Global | 1 |
| Dansk mode | Styles and looks rising in Denmark | DK | 2 |
| Trending opskrifter | Dishes Danes are cooking right now | DK | 2 |
| Interiør & hygge | Home and interior trends | DK | 3 |
| Trending musik | Songs climbing in Denmark this week | DK | 3 |
| Weekendidéer | Things to do near Copenhagen this weekend | DK | 3 |

Phase 1 uses YouTube only (Data API v3, `chart=mostPopular`, categories 23 Comedy, 24 Entertainment, 15 Pets & Animals, regions DK, US, GB). Later sources to test, each with one small run first: TikTok Creative Center and hashtags via Apify free plan, Reddit through a free OAuth app (unauthenticated `.json` was shut down in 2026), Pinterest Trends, Google Trends, Spotify charts, Kultunaut and AOK.dk.

## Pipeline rules

Keep only items posted in the last 7 days. Vibe check in batches of 20; show an item only if `keep` is true and `vibe_score` is 7 or more. The prompt and JSON schema are in `pipeline/run.py`.

Keep: wholesome humor, animals, clever edits, relatable skits, fun trending audio, impressive skills. Reject: politics, news, tragedy, accidents, violence, rage-bait, mean pranks, toxic arguments, celebrity drama, ads, clickbait, sexual content. When unsure, reject.

Fairness: judge the content, never the people in it. A creator's race, gender, sexuality, religion, age, body, disability, accent or language is never a reason to reject. Apply the politics rule the same way to every side. Rank each item against others from the same platform (percentile), show one item per trend, at most 2 per creator, and no platform above 40% of the feed. Log how many items were kept and why others were rejected.

## Design

The look is defined in `docs/design/`. Read `docs/design/README.md` first, then `docs/design/tokens.json`, and copy the values exactly. The design covers the look only: you decide navigation, buttons and gestures, as long as they fit the calm style. Fonts: Fraunces and Inter from Google Fonts. The online version of the design system is at https://claude.ai/artifact/EKUo4moc6TNavNMwUPzP3C.

## Status

Phase 1 is built: `pipeline/run.py` writes `site/feed.json` (no database), `.github/workflows/pipeline.yml` runs it every Monday and on demand and deploys `site/` to GitHub Pages, and the app in `site/` follows `docs/design/`. `site/feed.json` holds mock data until the first real run.

## Next steps

1. The user adds `YOUTUBE_API_KEY` and `GEMINI_API_KEY`, makes the repo public and sets Pages to GitHub Actions (see `README.md`).
2. Run the workflow once and check the log: how many items were kept and why others were rejected. Tune the prompt if needed.
3. Phase 2: Dansk mode and Trending opskrifter. Test each new source with one small run first.
