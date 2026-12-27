---
name: yt-studio
description: Turns one idea into a finished, checked vertical YouTube Short - script, scene breakdown, AI picture and video prompts, voice-over, music, sound effects, captions, render, cover, description and tags. Use for "create a complete 60-second video package", "write the script", "generate scripts and AI visual prompts", "make the voice-over", "render the video". Also in Serbian - "napravi video", "napiši scenario", "napravi promptove za slike", "ubaci glas i titlove".
---

# Studio

`python3 -m ytm new "Title" --idea <id>` creates `packages/<slug>/script.json`. The finished example is `packages/someone-turned-in-a-lost-shadow/`. Work in this order; each step is cheaper to fix than the next.

## 1. Script

120-145 spoken words, 14-20 beats, one picture per beat, 2-4 seconds each.

- **0-3 s:** the strange thing has already happened. No greeting, no setup.
- **by 10 s:** who is speaking and what the rule is.
- **every 8-10 s:** something changes: a new fact, a refusal, a wrong assumption.
- **75-85%:** the turn.
- **last line:** leads into the first line, so the replay feels intended. No "follow for more" over the ending; a question goes in the pinned comment.

Write for the ear: short sentences, concrete nouns, one idea each. Read it once as a stranger and cut every line that only explains. Real events: open two or more sources, put the URLs in `sources`, set `fiction` to false, and drop any claim you cannot confirm.

Fields to answer honestly: `realistic_ai` is true when a viewer could take AI pictures or voices for real people, places or events (YouTube then requires the label). `made_for_kids` is about the intended audience.

`python3 -m ytm lint <slug>` must pass before anything is generated.

## 2. Pictures

Give each beat a `picture` (full description of the frame), a `clip` (what moves; the action starts in the first second, because most shots last 2-4 s) and `refs` (numbers of the pictures to attach so faces stay the same). `python3 -m ytm prompts <slug>` then writes `prompts.md`, numbered 1, 2, 3, with a picture and a clip prompt for each. Files named `1.jpg` or `1.mp4` are used automatically; a clip wins over a picture, and the cover always uses the picture. Several beats can share one picture: set `"image": "clerk"` and use another `focus` and `zoom`. Seven to ten different pictures are enough for 18 beats.

Save files as `assets/<number, beat id or image name>.jpg|png|mp4`, 1080x1920 or larger. Clip sound is dropped; a clip shorter than its beat freezes on the last frame, so ask for 5 s. Routes, cheapest first:

1. **The owner generates them** from `prompts.md` in any image tool they already have.
2. **Canva** `generate-image` with `PORTRAIT_9_16`: make the main character first, then pass its media id in `imageReferences` for every other shot. At most 4 jobs at once. The Free plan's monthly AI allowance ran out after about 6 pictures. Chat previews are tiny: place the media as page backgrounds in a 1080x1920 design and export JPG.
3. **vidIQ** `vidiq_image_generate`: 12 credits or more each, from the same credits research uses. Ask first.

Look at every picture before using it: hands, eyes, accidental letters, same face and clothes.

## 3. Sound

`python3 -m ytm audio <slug>` makes the voice in one take with word timings, music to length, and effects. It spends ElevenLabs credits (about 1,300 per video) and caches everything, so only changed parts cost again. Beat options: `"pause": true` starts a new paragraph, `"sfx": {"prompt", "seconds", "offset", "level"}`. Put 5-8 effects on moments that matter. Your own track in `assets/music.mp3` replaces generated music; use only music you have the rights to.

## 4. Render and check

`python3 -m ytm render <slug>` (about 80 s here; `--draft` gives a storyboard before pictures exist), then `python3 -m ytm sheet <slug>` and **look at the sheet**, then `python3 -m ytm qa <slug>`. Fix failures; never edit the checks to pass. Read the first frame as a viewer who is about to swipe.

Motion: `push`, `pull`, `left`, `right`, `up`, `down`, `hold`. Transitions: `cut` for most, `flash` on a reveal, `dip` for a time jump, `fade` rarely.

## 5. Hand over

`python3 -m ytm review <slug>` writes `PACKAGE.md`. Send the owner the video, the cover and three title options. Then stop: publishing is `yt-publish`, after a yes.
