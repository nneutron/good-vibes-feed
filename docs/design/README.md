# Good Vibes Feed

A calm lifestyle app that shows only positive, fun internet trends. The mood is a quiet Sunday morning: soft light, crisp white, plenty of white space and Scandinavian simplicity. It is the opposite of a stressful news feed. Nothing shouts, nothing warns, everything breathes.

Three words guide every choice: **Calm, Warm, Joyful.**

This system replaces the Lovable PDF design guide (v1.0, 2026). Values are copied exactly from it. Where the PDF contradicted itself, the choice made here is listed under Review notes at the end.

## How to use this system

Read this README first, then `tokens.json` for exact values. The guide covers the look only. How the app works (navigation, buttons, gestures, features) is up to the builder, as long as it keeps this style and mood.

## Voice and content

All text the user sees is in Danish. Write short, warm and plain, like a friend telling you something nice. No exclamation marks, no urgency, no numbers that create pressure.

| Good | Avoid |
| --- | --- |
| Godmorgen, Ida ☀ | Du har 12 ulæste! |
| Kanelsnegle på 30 minutter | VIRALT: Du vil ikke tro det her |
| Pak kurven, cyklen og en termokande kaffe. | Breaking, nyheder, advarsler |

## Color

Near-white neutrals with the faintest warm cast. No beige blocks, no pastels, no harsh warning reds.

The **accent** (Clay #B4552F) is the only accent color. It appears once per view: on the active filter or the main action. Text on it is always white (`on-accent`), never Ink.

| Token | Hex | Use |
| --- | --- | --- |
| `bg` | #FAF9F7 | App background |
| `surface` | #FFFFFF | Cards, sheets, inputs |
| `muted` | #F2F1ED | Chips, muted blocks |
| `border` | #E4E2DC | 1px borders, dividers |
| `text-2` | #6B6965 | Secondary text, icons |
| `text` | #1C1B19 | Primary text, headings |
| `accent` | #B4552F | Main action, active state, likes |
| `accent-soft` | #F1E3D8 | Selected states, highlights |

### Theme colors

Each content theme has one earthy color from the same warm soil family. They are close cousins, not opposites. Use them only as the solid tag fill and the 4px card stripe, never as large backgrounds. Each theme also has one glyph, shown in its tag.

| Theme (Danish label) | Glyph | Token | Fill | Text on it |
| --- | --- | --- | --- | --- |
| Virale videoer | ▶ | `theme-videos` | #A85433 Rust | #FFFFFF |
| Dansk mode | ✿ | `theme-fashion` | #96603C Clay brown | #FFFFFF |
| Trending opskrifter | ◒ | `theme-recipes` | #C08A3E Ochre | #1C1B19 |
| Interiør & hygge | ⌂ | `theme-home` | #7A5C43 Walnut | #FFFFFF |
| Trending musik | ♪ | `theme-music` | #7D6B3F Olive | #FFFFFF |
| Weekendidéer | ☀ | `theme-weekend` | #5F7A52 Moss | #FFFFFF |

All tag text pairs pass 4.5:1 contrast.

## Typography

Headings use **Fraunces** (Google Fonts, serif, optical size auto). Body and labels use **Inter** (Google Fonts, sans-serif). Load both from Google Fonts. Text color is `text`, secondary text is `text-2`. Keep lines under 65 characters.

| Style | Font | Size / line height | Weight |
| --- | --- | --- | --- |
| display | Fraunces | 48 / 56, letter-spacing −0.01em | 500 |
| heading-1 | Fraunces | 32 / 40 | 500 |
| heading-2 | Fraunces | 24 / 32 | 500 |
| heading-3 (card title) | Fraunces | 18 / 24 | 500 |
| body-lg | Inter | 17 / 28 | 400 |
| body | Inter | 15 / 24 | 400 |
| small | Inter | 13 / 20 | 400 |
| card-note | Inter | 12 / 18 | 400 |
| label | Inter | 11 / 16, letter-spacing 0.04em | 500 |
| button | Inter | 15 / 20 | 600 |

## Spacing, shapes and motion

Spacing runs on a 4px base: `space-1` 4px up to `space-8` 64px.

| Where | Mobile | Desktop |
| --- | --- | --- |
| Screen side padding | 20px | 48px (`space-7`) |
| Gap between cards | 12–16px | 24px (`space-5`) |
| Card padding | 16px (`space-4`) | 16px |
| Section gap | 48px (`space-7`) | 48px |
| Top or bottom bar height | 64px (`space-8`) | 64px |

Corners: tags and buttons use `radius-full`, cards `radius-lg` (16px), sheets and modals `radius-xl` (24px). Images inside cards inherit the card's radius.

Shadows are barely there: `shadow-sm` for tags and inputs, `shadow-md` for cards at rest, `shadow-lg` for sheets and raised cards. Borders are `1px solid` `border`.

Motion is slow and soft: `240ms cubic-bezier(0.2, 0.8, 0.2, 1)` for every transition. No bouncing, no flashing.

## Layout

Mobile (390 × 844): one column. Desktop (1440 × 900): content max width 1120px, centered, in a 3-column grid. The page opens with a greeting in `display` (e.g. "Godmorgen, Ida ☀") above the feed.

## Content cards

One card style for all themes. See the ContentCard component for the full spec.

## Imagery

Photos are warm, bright and natural: daylight, soft whites, wood, linen, food on a plain table, animals at ease, Danish coast and streets. No harsh flash, no dark or moody shots, no text on images. Crop to 4:3 inside cards.

## Review notes

These are differences found in the Lovable PDF and how this system handles them.

| Issue in the PDF | Decision here |
| --- | --- |
| The theme color for Danish fashion was also named "Clay", the same name as the accent. | Renamed to "Clay brown" (`theme-fashion`). Values unchanged. |
| The accent Clay #B4552F and the Rust theme #A85433 are almost the same color (1.1:1 apart), so a Virale videoer tag can look like the accent. | Kept as in the PDF. Worth changing Rust or the accent so the "accent once per view" rule stays clear. |
| The cover dot, the "Alle" filter on the mobile screen and the layout rules box used a brighter orange and peach that are not in the palette. | Treated as rendering mistakes. Only `accent` and `accent-soft` are used. |
| The typography page sets small notes at 13/20, but the card spec sets card notes at 12/18. | Both kept: `small` for general notes, `card-note` for the line under a card title. |
| The images in the mobile and desktop screen mockups did not load. | Imagery rules added above instead. |
| An example text said "nyheder, der gør dig glad" (news that makes you happy). The app avoids news. | Changed to "trends, der gør dig glad". |
| Accent text on `accent-soft` is only 3.9:1. | Use Ink text on `accent-soft`, or accent only at 24px+ or for icons. |
