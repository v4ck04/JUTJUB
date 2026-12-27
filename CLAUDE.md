# YouTube manager project

A new **English-only** YouTube channel (not created yet), run from this repo. Broad YouTube requests start with the `yt-manager` skill, which routes to `yt-niche`, `yt-ideas`, `yt-studio`, `yt-publish` and `yt-learn`. The owner writes Serbian or English: answer in their language, keep code, scripts and channel content in English.

## Hard rules

- Never publish, edit or delete anything online without the owner's yes to that exact plan. `.claude/hooks/guard.py` asks for a click; do not work around it.
- Never read from, write to or publish to a channel in `blocked_channel_ids` (`channel/config.json`). SPIJUNKA is a separate channel.
- Only real numbers, with source and date. No number means saying so.
- Official APIs and authorised connectors only. No scraping tools such as yt-dlp. Never open `secrets/`, never ask for a key or password in chat.
- Original stories, scripts and pictures. Competitors are studied, not copied.
- Say the cost before spending vidIQ credits above the weekly limit, or generating pictures from a paid balance.

## Commands

`python3 -m ytm --help` lists everything; `python3 -m ytm status` shows the state. Tests: `python3 -m unittest discover -s tests` (5 s, offline, free).

Media in `packages/*/build`, `packages/*/assets` and `*.mp4` is git-ignored, so in a cloud session send finished videos to the owner before the session ends.
