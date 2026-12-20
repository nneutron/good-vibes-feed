# Good Vibes Feed

## The idea

A slow, finite weekly edition of the best Instagram videos and posts from creators the user trusts, in Danish. Every Monday a new edition appears: a handful of posts per category, picked because they are good, not because an algorithm wants more of your time. When you reach the end, you are done for the week.

It is an answer to endless scrolling for a modern audience: people roughly 20 to 40 who use Instagram for satire, style and food, like the creators, but are tired of the feed. They want the best of it once a week, calmly, without ads, rage, likes, counts or tracking.

Product principles, in order:

1. **Finite.** One edition a week, 10 to 15 posts per category at most, a clear ending. Everything plays on the site itself.
2. **Curated, and honest about it.** Content comes from a list of accounts the user chooses (`pipeline/accounts.txt`). The app never shows view counts or likes. The weekly sheet explains every choice.
3. **Calm.** A mindful design with one focus at a time, soft colors, light and dark mode, big labeled buttons. See `docs/design/`.
4. **Private.** No login, no account, no tracking. Saved posts live only in the browser.
5. **Free and low-upkeep.** Free plans only, no database, no credit card. Keys live in GitHub secrets.

All text the user sees is in Danish.

## How we work

Build the smallest working version first, then improve one thing at a time. Keep the user's manual work to a minimum: do everything you can yourself (code, git, config) and only hand over steps that need the user's accounts or keys. Explain those steps in short, plain Danish, one step at a time. Ask before choosing anything hard to change later. Take care with the design: test on a phone-sized screen and on desktop, in light and dark mode, before handing over.

## Categories

| Category (Danish label) | id | What it shows |
| --- | --- | --- |
| Satire | `satire` | Danish satire and sketches. Playful satire about public figures and politics is welcome when it is witty, applied the same way to every side |
| Dansk mode | `mode` | Outfits, styling and looks from Danish fashion creators |
| Opskrifter | `opskrifter` | Recipes and home cooking: dishes, salads, baking, drinks |
| Spisesteder | `spisesteder` | Restaurants, cafés, bakeries and food spots, mostly in Denmark |
| Virale videoer | `videos` | Default for accounts without a category |

A category appears in the app only when it has posts that week. New categories are added by putting a `[id]` heading and accounts in `pipeline/accounts.txt`, a label and rule in `pipeline/run.py` (`SECTIONS`, `SECTION_RULES`), and a color in `docs/design/tokens.json`, `site/styles.css` and `site/app.js`.

## Source

Instagram through Apify (`apify/instagram-scraper`, `resultsType: posts`): this week's reels, photos and carousels from each account in `pipeline/accounts.txt`, up to 10 per account, pinned posts skipped. Apify Free plan: $5 usage a month, about $2.60 per 1,000 posts, so keep accounts x 10 under about 400 a week (about 40 accounts). Wrong usernames show up in the log as `Apify: not_found`; remove them. Restricted profiles (`Restricted profile` in the log) are shown by Instagram only to logged-in users and can't be fetched by either Apify scraper; as of December 2026 that is ellakarberg, karla_alajdi and skeptiske_bella.

What Instagram allows, as of December 2026: no official API for trending content or for other people's view or share counts. Meta's official API gives only likes and comments for hashtags and needs a Business account, a Facebook page and a developer app. Views come only from scraping (Apify), which is against Instagram's terms and may break; the user accepted that. Hashtags were tried and dropped: they returned old top posts. If a run fetches nothing, it exits with an error, commits nothing, and last week's edition stays online.

YouTube code (official Data API) is kept but off. It runs only if a `YOUTUBE_API_KEY` secret is added and passed in the workflow.

## Architecture

| Part | What | Where |
| --- | --- | --- |
| Pipeline | Fetch posts, vibe check with Gemini, group repeats, rank, save media, write `site/feed.json` and `site/videoer.csv` | `pipeline/run.py` |
| Accounts | One username per line under a `[category]` heading | `pipeline/accounts.txt` |
| Media | Covers (720 px), carousel images (1080 px) and videos (ffmpeg, 540 px H.264, CRF 29, faststart, max 240 s) for the shown posts, so everything plays on the site. Written to `site/media/` (ignored on main), force-pushed each week as a one-commit orphan branch `media`, and checked out into `site/media` by the deploy job. Only this week's media exist | `media` branch |
| Sheet | `site/videoer.csv`: every fetched post, most viewed first, with category, type, text, creator, views, likes, comments, date, how much it beat the account's normal level, vibe score, status (shown or why not) and link. Semicolons and UTF-8 BOM so Danish Excel opens it. Linked at the end of the app | `site/` |
| Schedule | GitHub Actions runs every Monday 05:00 UTC and on demand, commits the files, deploys the site | `.github/workflows/pipeline.yml` |
| App | Static web app (HTML, CSS, JavaScript, no build step), mobile first, installable on the home screen, works offline | `site/` |
| Hosting | GitHub Pages, public repo | |
| Saved posts | localStorage only, a full copy of the item; media are gone after the week, the text stays | |

Secrets in GitHub Actions: `APIFY_TOKEN`, `GEMINI_API_KEY`. Optional variable: `GEMINI_MODEL` (default `gemini-3.1-flash-lite`). Never put keys in the repo.

## Selection rules

Keep only posts from the last 7 days. Vibe check in batches of 20 with a rule per category; show a post only if `keep` is true and `vibe_score` is 7 or more. The score means: for satire, how funny and clever; for mode, how inspiring; for opskrifter, how much you want to make it; for spisesteder, how much you want to go there; for videos, how warm and joyful. Gemini also names the section a post fits best, so a fashion creator's recipe moves to opskrifter; posts that fit no section are rejected as `wrong_section`. The title is the post's own Instagram caption, verbatim, with the trailing hashtag block removed. No AI summary, no note, no subtitle.

Reject everywhere: news footage, tragedy, accidents, violence, rage-bait, mean pranks, toxic arguments, harassment, celebrity drama, pure ads and giveaways, clickbait, sexual content. Tagged or invited content is fine when the post is really about the style, place or food. When unsure, reject.

Fairness: judge the content, never the people in it. A creator's race, gender, sexuality, religion, age, body, disability, accent or language is never a reason to reject. Apply satire and politics rules the same way to every side.

Ranking within each category: views per hour as a percentile (40%), how much the post beats the same account's other posts this week, as a percentile (30%), so a smaller account's breakout post can win, and the vibe score (30%). Photos have no view count, so likes x 30 stands in. One post per trend, at most 3 per creator, at most 15 per category. Log how many were kept and why others were rejected; the sheet's Status column shows the same.

Settings as environment variables: `WINDOW_DAYS` (7), `MIN_SCORE` (7), `MAX_PER_CREATOR` (3), `MAX_PER_SECTION` (15), `INSTAGRAM_PER_ACCOUNT` (10), `MAX_VIDEO_SECONDS` (240).

## Design

The look is defined in `docs/design/` (v2, mindful redesign, December 2026). Read `docs/design/README.md` first, then `docs/design/tokens.json`, and copy the values exactly, in both light and dark mode. Fonts: Fraunces 400 and Inter from Google Fonts. The online design system is at https://claude.ai/artifact/EKUo4moc6TNavNMwUPzP3C and mirrors `docs/design/`.

The app has no like button, no hide button and no counts. The only action on a card is Gem; tapping the card opens the viewer, which plays the video (or swipes through the images) on the site and has Gem and Næste. The app never sends the user to Instagram and has no Instagram button.

## Status

The pipeline fetches reels, photos and carousels from Instagram accounts in four categories, hosts the media itself so everything plays on the site, and the app follows design v2.

## Next steps

1. Check the log for `not_found` accounts and remove them. Add more active accounts where a category has few posts, staying under about 40 accounts.
2. After each change, run the workflow once and check the log and the sheet.
