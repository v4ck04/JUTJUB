---
name: yt-niche
description: Finds and compares YouTube Shorts niches and trends from real videos, and tracks competitors. Use for "find the 10 best YouTube Shorts niches right now", "research emerging viral topics", "analyze my competitors", "what is trending", "is this niche worth it", underserved topics, or the weekly research run. Also in Serbian - "nađi najbolje niše", "šta je sad u trendu", "analiziraj konkurenciju".
---

# Niches, trends, competitors

## Two sources

**Official API (free, needs a key).** `python3 -m ytm key` tests it. `python3 -m ytm radar scan` runs two searches per niche: the most viewed recent Shorts, and a plain recent sample. The second gives the *typical* result, which is the honest number.

**vidIQ (5 credits per search, 150 a month).** Check `vidiq_balance` first. Call `vidiq_outliers` with `contentType: short`, `language: en`, `publishedWithin: threeMonths`, `maxSubscribers: 100000`, `minViews: 50000`. Use the same filters for every niche, or the comparison means nothing. A hook saves each result in `data/raw/vidiq/`. Then:

`python3 -m ytm radar import <niche-key> <file> --drop <off-topic ids>`

Read the result list before importing and drop what does not belong: other languages, recycled film clips, spam, unrelated topics. Report how many you dropped.

## Finding niches nobody listed yet

1. One broad `vidiq_outliers` call with no keyword. Group what comes back by *format*, not by topic.
2. Look for the same new format from three or more small, unrelated channels. That is a trend. One channel with one hit is luck.
3. Add candidates to `data/niches.json`: name, query, why, and four judgement scores from 1 to 5: `money` (advertiser value), `ease` (how fast it can be made well with the tools here), `policy` (distance from what YouTube calls inauthentic content), `series` (episodes possible).
4. Import, then `python3 -m ytm radar report`.

"The 10 best niches" means ten measured rows. If only seven were measured, show seven and say so.

## Reading the report

- Results are winners a search surfaced, so they show a ceiling. Never promise those views.
- Niches within 5 points of each other are tied. Say that instead of announcing a winner.
- `From channels <10K` matters most for a new channel.
- "too few videos" means no conclusion.

## Competitors

`python3 -m ytm rivals add UC...` (the ID is in vidIQ results), `rivals pull` (YouTube's public feed, no key), `rivals report`. A hit is 2x the channel's own median. For the three strongest hits, name the reason in one line each: the opening, the story shape, the picture, the topic. Finish with **gaps**: what their viewers clearly want that nobody there does well. For a deep look at one video use `vidiq_video_transcript` or the `vidIQ:vidiq-video-breakdown` skill.
