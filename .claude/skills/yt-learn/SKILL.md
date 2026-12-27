---
name: yt-learn
description: Analyses the project channel's real YouTube performance - views, viewed vs swiped away, watch time, retention by script line, subscribers, traffic - and turns it into what to repeat, fix or make next. Use for "analyze my latest YouTube Shorts", "why did this video do better", "where do people swipe away", "what should I publish next", "weekly report". Also in Serbian - "analiziraj moje šortse", "zašto je ovaj video bolji", "šta da popravim".
---

# Learning from results

## Get the data

| Source | Gives | How |
|---|---|---|
| YouTube Studio CSV | everything, including *Stayed to watch* and returning viewers | Studio > Analytics > Advanced mode > Export; `python3 -m ytm learn import file.csv` |
| Analytics API | views, watch time, likes, shares, subscribers | after `ytm login`: `python3 -m ytm learn import` |
| Windsor `youtube` | the same plus traffic sources and retention curves | `get_data` for the **new** channel's account only, save rows as JSON, import |

Viewed vs. swiped away and returning viewers are only in Studio. If they are missing, ask for the export instead of estimating.

## Then

- `python3 -m ytm learn report` compares each video with the channel's own median and groups by format, story shape and opening.
- `python3 -m ytm learn retention <slug> <file>` lays the retention curve over the script and names the lines where people leave. In Windsor use `elapsed_video_time_ratio` and `audience_watch_ratio` with a filter on the video.
- `python3 -m ytm learn next` ranks new ideas using what has worked here.

## How to read it

- Wait 48 hours after publishing. Shorts often move in a second wave, so check again after 7 days.
- Low *stayed*, good watch time: the opening is the problem, not the story.
- Good *stayed*, low watch time: a slow beat in the middle; find it with `retention`.
- Good both, few views: topic or timing; try the format again.
- Many subscribers per 1,000 views: make more of it even if views are average.
- Under 8 videos, or under 3 in a group: say "too early" and name the test that would answer it.

End with three things: repeat, stop, test next. Each with the number behind it. Write lasting lessons in `channel/voice.md` under "Learned", with the date, so the next script uses them.
