# Morning Briefing

An auto-playing daily briefing for Kramer, modeled on the welcome-splash aesthetic
(paper/ink palette, Georgia serif, grain, slow orbiting backdrop). Nine slides:

1. **Good morning** — date, day, one-line state of things
2. **Yesterday's wins** — what got done while you were away
3. **This week** — big count + top highlights
4. **P1 and On deck** — every P1 and the six most recently touched P2s from `priorities.md` (replaced the project board 2026-12-19)
5. **Today** — today's calendar
6. **Next two weeks** — upcoming appointments (daily language-habit blocks filtered out)
7. **What to work on** — two ideas pulled from the dashboard's Serendipity engine
8. **The world** — three global headlines
9. **Go make something** — sign-off

## Reading order (2026-11-13)

Content first, logistics after: cover with a hook, the daily Korean reading, the story (one item read properly, with the case against), AI frontier, the world (linked, with why it matters), argue with this, from your feeds, then calendar, wins, projects, ideas, word cloud, close. Order lives in `ORDER` in `index.html`. Goal behind it: a brief good enough to replace YouTube, The Economist, Reddit and Instagram. `hook`, `lead`, `argue` show only when `_updated` is today. The graph of the day (guess, then reveal) was removed 2026-12-18 at Kramer's request.

## Private slides: health, career, podcast (2026-12-19)

On Kramer's tailnet the page also shows a Listen slide (10-minute podcast), a Health research slide and a
Career research slide. They are never in this repo: `index.html` loads them from the mini
(`https://kramos-mini.tailb33b8c.ts.net:8726/private-data.js`, tailnet only) and waits 2.5 s; anywhere
else they are simply absent. Built by `scripts/utilities/briefing_private/` (README there). Never put
private content in this folder: `deploy.sh` runs `git add -A` into a public repo.

## P1 and P2 slides (2026-12-19)

Kramer stopped using `project-timeline.json`, so the project board is gone. `load_priorities()` in
`build_briefing.py` reads `## P1` and `## Open Items` of `priorities.md`: every P1, and the six P2s with
the newest `touched` (else `added`) stamp, with a count of the rest. Each card is a short title and the
next step (else the done-when). A P1 untouched 14 days, or a P2 untouched 45, shows "quiet N days" in rust.

This repo is public, so the loader drops the Finance subsection, any item naming someone on a course
roster (`~/Dropbox/KRAMOS/people/<course>/`), and anything health, money, privacy or journal shaped
(`SENSITIVE_RE`), and turns backticked paths into plain words ("the file", "the README").
Slide ids `p1` and `p2` in `ORDER`; `#p1` opens straight on it.

## Weekly language rotation (2026-12-19)

The daily reading now rotates by weekday: Mon Korean, Tue Mandarin (A1-A2), Wed Korean, Thu Japanese (A2), Fri Korean, Sat French (C1), Sun Portuguese (C1). `LANG_BY_WEEKDAY` in `build_briefing.py`. Korean uses the bank below. The other four read `scripts/build-tools/language_reading/<zh|ja|fr|pt>/bank.json` (same shape as the Korean bank, sentence text in `text`, challenge word in `challenge.word`; optional `images.json` beside it for picture slides). Until a bank exists, that day shows Korean with a "bank not built yet" note. All four banks were built 2026-12-19 (12 passages each, ten picture words each; README in `language_reading/`). The page places each word by finding it in the sentence text, so punctuation stays as written and Chinese and Japanese have no gaps; a tapped word shows its pinyin or kana (`r`). Portuguese is Brazilian (`pt-BR` voice). Each language steps one passage per day it is scheduled.

Word log: every build appends the day's words to `~/Dropbox/KRAMOS/language-reading-log.csv` (date, lang, passage_id, role target or seen, word, lemma, meaning), once per date and language. This is the record for repetition: target rows are the new words, seen rows everything else in the passage.

## Daily Korean reading (2026-12-18)

One 3-sentence Korean passage a day: at least 19 of 20 words he knows, one new word (rust underline). Tap any word for its meaning and grammar note, answer three true/false questions in English (saved per day in localStorage), Show translation, Listen (browser ko-KR voice). `build_briefing.py` picks `bank[(date - 2026-12-19) % 30]` from `scripts/build-tools/korean_reading/bank.json`; no model call. How the bank is written and checked: README in that folder.

## Picture words (2026-12-19)

Ten words from the day's passage, each with a Wikipedia image. Ten slides before the passage show the
picture with its Korean word; ten slides after it show the same pictures with the word held back
(first tap shows the word and its English, second tap moves on). Slide ids `kpic` and `krev` in `ORDER`.
Words and images come from `scripts/build-tools/korean_reading/images.json`; the image files live here in
`korean-img/` (178 JPEGs, 19 MB, all freely licensed, credit line on every slide) and are published with the site.
No pictures for a passage means no picture slides; the passage still shows.

## How it updates daily

`build_briefing.py` re-derives the data every run and writes `briefing-data.js`,
which `index.html` reads. Sources:

| Slide | Source | Auto? |
|-------|--------|-------|
| Wins (yesterday + week) | `priorities.md` → "Recently Accomplished" | yes |
| P1 / P2 | `priorities.md` (P1 and Open Items only) | yes |
| What to work on | `serendipity.json` | yes |
| Today's calendar | `briefing-feed.json` → `today` | needs a session |
| Next two weeks | `briefing-feed.json` → `twoWeeks` | needs a session |
| Headlines | `briefing-feed.json` → `headlines` | needs a session |

The local-file sections are fully autonomous — `build_briefing.py` can run unattended.
The **feed file** holds the parts that need a connected session: Cadence pulls the
calendar, Pax pulls the day's headlines, both written into `briefing-feed.json`.
If the feed is stale or missing, those slides degrade gracefully (the rest still builds).

## Run it

```bash
./launch.sh                      # rebuild + open
python3 build_briefing.py        # rebuild only (for today)
python3 build_briefing.py 2026-06-12   # rebuild as of a specific date
```

Then open `index.html` in any browser. No build step, no server, works offline.

## Controls

- **space / → / click-right** — next slide
- **← / click-left** — previous
- **p** — pause/resume auto-advance
- **r** — restart from the top
- Auto-advances on its own; denser slides linger a little longer.

## Live on your phone (GitHub Pages)

Published at **https://kramermusician.github.io/morning-briefing/** from the
public repo `kramermusician/morning-briefing`. Mobile-friendly; tap or swipe to advance.

Pipeline:
- `deploy.sh` — rebuild + commit + push. Pages auto-redeploys (~30 s). Run after
  `/briefing` (or `refresh my morning briefing`) when you want the update on your phone.

### iOS Shortcut (open at 7 am)
1. Shortcuts app → new shortcut → **Open URLs** → `https://kramermusician.github.io/morning-briefing/`
   (add **Open App → Safari** before it if you want it to surface).
2. Automation tab → **Create Personal Automation** → **Time of Day → 7:00 AM, Daily**
   → add the shortcut → turn **Run Immediately** on (off = a tap to confirm).

## Keeping the feed fresh

Run **`/briefing`** (or ask Larry to "refresh my morning briefing"). It pulls the
curated feeds (Nellie), today's calendar (Cadence), and three headlines (Pax),
rewrites `briefing-feed.json`, reruns the builder, and opens the page. This is the
manual path. Since 2026-11-13 `scripts/utilities/daily_briefing.sh` also runs it unattended every
morning on the mini (live by about 5:30, then the private side, then one Slack ping).
