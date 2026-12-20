# Good Vibes Feed

## The idea

A slow, finite weekly edition of the best Instagram reels from creators the user trusts, in Danish. Every Monday a new edition appears: a handful of reels per category, picked because they are good, not because an algorithm wants more of your time. When you reach the end, you are done for the week.

It is an answer to endless scrolling for a modern audience: people roughly 20 to 40 who use Instagram for satire, style and food, like the creators, but are tired of the feed. They want the best of it once a week, calmly, without ads, rage, likes, counts or tracking.

Product principles, in order:

1. **Finite.** One edition a week, 10 to 15 reels per category at most, a clear ending.
2. **Curated, and honest about it.** Content comes from a list of accounts the user chooses (`pipeline/accounts.txt`). The app never shows view counts or likes. The weekly sheet explains every choice.
3. **Calm.** A mindful design with one focus at a time, soft colors, light and dark mode, big labeled buttons. See `docs/design/`.
4. **Private.** No login, no account, no tracking. Saved videos live only in the browser.
5. **Free and low-upkeep.** Free plans only, no database, no credit card. Keys live in GitHub secrets.

All text the user sees is in Danish.

## How we work

Build the smallest working version first, then improve one thing at a time. Keep the user's manual work to a minimum: do everything you can yourself (code, git, config) and only hand over steps that need the user's accounts or keys. Explain those steps in short, plain Danish, one step at a time. Ask before choosing anything hard to change later. Take care with the design: test on a phone-sized screen and on desktop, in light and dark mode, before handing over.

## Categories

| Category (Danish label) | id | What it shows |
| --- | --- | --- |
| Satire | `satire` | Danish satire and sketches. Playful satire about public figures and politics is welcome when it is witty, applied the same way to every side |
| Dansk mode | `mode` | Outfits, styling and looks from Danish fashion creators |
| Spisesteder | `spisesteder` | Restaurants, cafés, bakeries and food spots, mostly in Denmark |
| Virale videoer | `videos` | Default for accounts without a category |

A category appears in the app only when it has reels that week. New categories are added by putting a `[id]` heading and accounts in `pipeline/accounts.txt`, a label and rule in `pipeline/run.py` (`SECTIONS`, `SECTION_RULES`), and a color in `docs/design/tokens.json`, `site/styles.css` and `site/app.js`.

## Source

Instagram through Apify (`apify/instagram-reel-scraper`): this week's reels from each account in `pipeline/accounts.txt`, up to 8 per account, pinned and trial reels skipped. Apify Free plan: $5 usage a month, about $2.60 per 1,000 reels, so keep accounts x 8 under about 400 a week.

What Instagram allows, as of December 2026: no official API for trending content or for other people's view or share counts. Meta's official API gives only likes and comments for hashtags and needs a Business account, a Facebook page and a developer app. Views come only from scraping (Apify), which is against Instagram's terms and may break; the user accepted that. Hashtags were tried and dropped: they returned old top posts. If a run fetches nothing, it exits with an error, commits nothing, and last week's edition stays online.

YouTube code (official Data API) is kept but off. It runs only if a `YOUTUBE_API_KEY` secret is added and passed in the workflow.

## Architecture

| Part | What | Where |
| --- | --- | --- |
| Pipeline | Fetch reels, vibe check with Gemini, group repeats, rank, save small thumbnails, write `site/feed.json` and `site/videoer.csv` | `pipeline/run.py` |
| Accounts | One username per line under a `[category]` heading | `pipeline/accounts.txt` |
| Thumbnails | 480 px JPEG copies, replaced every run, because Instagram's image links expire after a few days | `site/thumbs/` |
| Sheet | `site/videoer.csv`: every fetched reel, most viewed first, with category, creator, views, likes, comments, date, how much it beat the account's normal level, vibe score, status (shown or why not) and link. Semicolons and UTF-8 BOM so Danish Excel opens it. Linked at the end of the app | `site/` |
| Schedule | GitHub Actions runs every Monday 05:00 UTC and on demand, commits the files, deploys the site | `.github/workflows/pipeline.yml` |
| App | Static web app (HTML, CSS, JavaScript, no build step), mobile first, installable on the home screen, works offline | `site/` |
| Hosting | GitHub Pages, public repo | |
| Saved videos | localStorage only | |

Secrets in GitHub Actions: `APIFY_TOKEN`, `GEMINI_API_KEY`. Optional variable: `GEMINI_MODEL` (default `gemini-3.1-flash-lite`). Never put keys in the repo.

## Selection rules

Keep only reels posted in the last 7 days. Vibe check in batches of 20 with a rule per category; show a reel only if `keep` is true and `vibe_score` is 7 or more. The score means: for satire, how funny and clever; for mode, how inspiring; for spisesteder, how much you want to go there; for videos, how warm and joyful. Gemini also writes a short Danish title and note.

Reject everywhere: news footage, tragedy, accidents, violence, rage-bait, mean pranks, toxic arguments, harassment, celebrity drama, pure ads and giveaways, clickbait, sexual content. Tagged or invited content is fine when the reel is really about the style, place or food. When unsure, reject.

Fairness: judge the content, never the people in it. A creator's race, gender, sexuality, religion, age, body, disability, accent or language is never a reason to reject. Apply satire and politics rules the same way to every side.

Ranking within each category: views per hour as a percentile (40%), how much the reel beats the same account's other reels this week, as a percentile (30%), so a smaller account's breakout reel can win, and the vibe score (30%). One reel per trend, at most 2 per creator, at most 15 per category. Log how many were kept and why others were rejected; the sheet's Status column shows the same.

Settings as environment variables: `WINDOW_DAYS` (7), `MIN_SCORE` (7), `MAX_PER_CREATOR` (2), `MAX_PER_SECTION` (15), `INSTAGRAM_PER_ACCOUNT` (8).

## Design

The look is defined in `docs/design/` (v2, mindful redesign, December 2026). Read `docs/design/README.md` first, then `docs/design/tokens.json`, and copy the values exactly, in both light and dark mode. Fonts: Fraunces 400 and Inter from Google Fonts. The online design system is at https://claude.ai/artifact/EKUo4moc6TNavNMwUPzP3C and mirrors `docs/design/`.

The app has no like button, no hide button and no counts. The only action on a card is Gem; tapping the card opens the viewer, which has Gem, Åbn på Instagram and Næste video.

## Status

The pipeline runs on Instagram accounts in three categories, and the app follows design v2.

## Next steps

1. Get the correct Instagram usernames for Det Sorte Hul and Skeptiske Bella from the user, and more active accounts so each category has 8 to 10.
2. After each change, run the workflow once and check the log and the sheet.
