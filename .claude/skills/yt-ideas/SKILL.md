---
name: yt-ideas
description: Generates, scores and ranks original YouTube Shorts ideas with hooks, titles, twists and evidence, and keeps a bank that refuses repeats. Use for "find 20 video ideas for my channel", "give me 50 ideas", "viral hooks", "title ideas", "rank these ideas". Also in Serbian - "daj mi 30 ideja", "smisli hookove", "koja ideja je najbolja".
---

# Ideas

Read the newest `reports/niche-radar-*.md`, `reports/competitors-*.md`, any `reports/performance-*.md`, and the titles already in `data/ideas.json`. Then write a JSON list to a temporary file and run `python3 -m ytm ideas add <file>`. It checks every idea, refuses near-duplicates and scores the rest the same way each time. Show `python3 -m ytm ideas list -n 20`; `ideas report` writes the full page.

```json
{"title": "The Suitcase That Knocks Back",
 "hook": "Never knock on the grey suitcase. It answers.",
 "concept": "one or two sentences: who, what is strange, what they want",
 "twist": "the ending that changes what the opening meant",
 "format": "Platform Zero case file",
 "evidence": "which real video or channel shows demand, with numbers and date; or 'guess'",
 "scores": {"interest": 8, "retention": 9, "originality": 7, "series": 8, "competition": 6, "ease": 8}}
```

Scores are 1-10 and higher is better, so `competition: 9` means little competition. With no evidence, interest is capped at 5.

## What makes an idea good enough

- **The hook is a situation, not a topic.** "Never knock on the grey suitcase" beats "The story of a haunted suitcase". At most 14 words, understood without sound or context.
- **The twist answers the hook.** If the ending could be moved to another story, it is not a twist.
- **One rule, one person, one want.** More does not fit in 55 seconds.
- **The picture is in the sentence.** If you cannot see the first frame, rewrite it.
- **A batch has variety.** Spread it over at least three formats and no more than a third with the same story shape. Shapes to rotate: wrong owner, broken rule, helper is the cause, the narrator is the one, chosen loss, late understanding, role swap, countdown, quiet kindness.

Write twice as many as asked and submit the better half. Drop anything a viewer has seen this month.

Ideas about real events: facts from memory are unconfirmed. Add `"check"` with what must be verified, and let `yt-studio` find the sources before a script exists.

For titles, offer three that make different promises, not one title reworded. Under 60 characters, true to the video, no clickbait the story does not pay for.
