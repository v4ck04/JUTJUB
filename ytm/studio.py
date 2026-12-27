"""Video packages: scaffold, lint the script, write the prompt sheet and the review document."""
import re

from .core import PACKAGES, YtmError, read_json, similarity, slugify, table, today, write_json, write_text

WORDS_PER_SECOND = 2.5
DEAD_OPENINGS = ("did you know", "in this video", "hey guys", "welcome", "have you ever wondered", "today we", "let me tell you",
                 "what's up", "hello everyone", "hi everyone", "before we start")
MOTIONS = ("push", "pull", "left", "right", "up", "down", "hold")
TRANSITIONS = ("cut", "fade", "flash", "dip")
TEMPLATE = {
    "title": "", "titles": ["", "", ""], "logline": "", "format": "", "structure": "", "twist": "", "fiction": True, "sources": [],
    "realistic_ai": False, "made_for_kids": False, "style": "", "characters": {}, "music": {"prompt": "", "level": 0.16},
    "beats": [{"id": "01", "say": "", "visual": "", "motion": "push", "focus": [0.5, 0.45], "zoom": [1.0, 1.12],
               "transition": "cut", "sfx": None, "on_screen": None}],
    "cta": "", "loop": "", "cover": {"beat": "01", "text": ""}, "description": "", "tags": [], "hashtags": [], "category": "24",
    "pinned_comment": ""}


def folder(slug):
    path = PACKAGES / slug
    if not (path / "script.json").exists():
        raise YtmError(f"No package '{slug}'. Existing: {', '.join(p.parent.name for p in PACKAGES.glob('*/script.json')) or 'none'}")
    return path


def load(slug):
    return read_json(folder(slug) / "script.json")


def new(title, idea=None):
    slug = slugify(title)
    path = PACKAGES / slug / "script.json"
    if path.exists():
        raise YtmError(f"Package '{slug}' already exists")
    write_json(path, {**TEMPLATE, "title": title, "idea": idea, "created": today()})
    return slug


def words(text):
    return re.findall(r"[\w'’-]+", text)


def seconds(text):
    pauses = len(re.findall(r"[.!?…]", text)) * .22 + len(re.findall(r"[,;:—]", text)) * .1
    return len(words(text)) / WORDS_PER_SECOND * .88 + pauses


def lint(slug):
    """Returns (errors, warnings, facts). Errors block voice, render and publishing."""
    script, errors, warnings = load(slug), [], []
    beats = script["beats"]
    for field in ("title", "logline", "format", "structure", "twist", "style", "loop", "description"):
        if not str(script.get(field) or "").strip():
            errors.append(f"'{field}' is empty")
    if any(not b.get("say", "").strip() or not b.get("visual", "").strip() for b in beats):
        errors.append("every beat needs both spoken words and a visual")
        return errors, warnings, {}
    if len({b["id"] for b in beats}) != len(beats):
        errors.append("beat ids must be unique")
    narration = " ".join(b["say"] for b in beats)
    total = sum(seconds(b["say"]) for b in beats)
    facts = {"words": len(words(narration)), "estimated_seconds": round(total, 1), "beats": len(beats), "characters": len(narration)}
    if not 25 <= total <= 62:
        errors.append(f"about {total:.0f} s of speech; aim for 30-60 s")
    hook = beats[0]["say"]
    if seconds(hook) > 4.2:
        errors.append(f"hook takes about {seconds(hook):.1f} s; it must land inside 3-4 s")
    if hook.lower().startswith(DEAD_OPENINGS):
        errors.append("hook starts with a worn-out opening; start inside the situation")
    for beat in beats:
        if seconds(beat["say"]) > 7:
            warnings.append(f"beat {beat['id']} holds one picture for about {seconds(beat['say']):.0f} s; split it")
        if len(words(beat["visual"])) < 8:
            warnings.append(f"beat {beat['id']} visual prompt is too thin to be generated consistently")
        if beat.get("motion", "push") not in MOTIONS:
            errors.append(f"beat {beat['id']} motion must be one of {', '.join(MOTIONS)}")
        if beat.get("transition", "cut") not in TRANSITIONS:
            errors.append(f"beat {beat['id']} transition must be one of {', '.join(TRANSITIONS)}")
    if total / len(beats) > 4.5:
        warnings.append(f"picture changes only every {total / len(beats):.1f} s on average; Shorts usually need 2-4 s")
    if len(script["title"]) > 100:
        errors.append("title is over YouTube's 100-character limit")
    elif len(script["title"]) > 60:
        warnings.append("title is over 60 characters and will be cut on phones")
    if not script["fiction"] and len(script.get("sources", [])) < 2:
        errors.append("non-fiction needs at least two sources in 'sources'")
    if len(script.get("cta", "").split()) > 12:
        warnings.append("call to action is long; one short ask is enough")
    # YouTube does not monetise interchangeable videos, so compare with what was already made
    others = [(p.parent.name, read_json(p)) for p in PACKAGES.glob("*/script.json") if p.parent.name != slug]
    for name, other in others:
        if similarity(other.get("logline", ""), script.get("logline", "")) > .5:
            errors.append(f"story is too close to '{name}' (YouTube calls this templated and does not monetise it)")
    recent = [o.get("structure") for _, o in sorted(others, key=lambda x: x[1].get("created", ""))[-2:]]
    if len(recent) == 2 and set(recent) == {script.get("structure")}:
        warnings.append(f"third '{script['structure']}' structure in a row; change the shape of the story")
    return errors, warnings, facts


def prompt_for(script, beat):
    """A picture prompt that stands on its own, because people paste them one at a time."""
    subject = beat.get("picture") or beat["visual"]
    people = [text for name, text in script.get("characters", {}).items() if name.lower() in subject.lower()]
    return " ".join(part.rstrip(".") + "." for part in [subject, *people, script["style"]]) + (
        " Vertical 9:16, main subject in the middle third, calm darker area in the lower third for captions. "
        "No text, no letters, no numbers, no watermark.")


def clip_for(beat):
    """The movement prompt for turning that picture into a clip."""
    moves = {"push": "Slow push in", "pull": "Slow pull back", "left": "Slow drift left", "right": "Slow drift right", "up": "Slow drift up",
             "down": "Slow drift down", "hold": "The camera stays almost still"}
    action = beat.get("clip") or f"{moves[beat.get('motion', 'push')]}, with subtle natural movement in the scene"
    return (action.rstrip(".") + ". Keep the style, colours and faces exactly as in the picture. One continuous shot, no cuts, "
            "no new people, nobody speaks, no text.")


def number(beat):
    """Pictures and clips are numbered 1, 2, 3 for the owner; beat ids are 01, 02, 03."""
    return beat["id"].lstrip("0") or beat["id"]


def prompts(slug):
    script = load(slug)
    out = [f"# Prompts: {script['title']}", "",
           "Picture 1 and clip 1 belong together. Save them as `1.jpg` and `1.mp4`, `2.jpg` and `2.mp4`, and so on, in `assets/`. "
           "Make the pictures without a reference first, then attach the named picture as the reference for the others. "
           "For a clip, upload the picture with the same number as the first frame.", ""]
    for beat in script["beats"]:
        refs = beat.get("refs")
        out += [f"## {number(beat)} - \"{beat['say']}\"", ""]
        out += [f"Reference: picture {' and '.join(refs)}", ""] if refs else []
        out += [f"**Picture {number(beat)}:** {prompt_for(script, beat)}", "", f"**Clip {number(beat)}:** {clip_for(beat)}", ""]
    return write_text(folder(slug) / "prompts.md", "\n".join(out))


def review(slug):
    """One page a person can approve or reject from."""
    path, script = folder(slug), load(slug)
    errors, warnings, facts = lint(slug)
    timing = {t["id"]: t for t in read_json(path / "build" / "timing.json", {}).get("beats", [])}
    qa = read_json(path / "qa.json")
    description = script["description"] + ("\n\n" + " ".join(script["hashtags"]) if script.get("hashtags") else "")
    out = [f"# {script['title']}", "", script["logline"], "",
           f"**Format:** {script['format']} | **Structure:** {script['structure']} | **Fiction:** {'yes' if script['fiction'] else 'no'} | "
           f"**Words:** {facts.get('words')} | **Length:** {qa['facts']['seconds'] if qa else facts.get('estimated_seconds')} s"
           + ("" if qa else " (estimate)"), "", f"**Twist:** {script['twist']}", "", f"**Loop:** {script['loop']}", "",
           "## Title options", "", *[f"{n}. {t}" for n, t in enumerate([script["title"], *filter(None, script["titles"])], 1)], "",
           "## Script and shots", "",
           table(["Time", "Beat", "Voice", "Picture", "Move", "Cut", "Sound"],
                 [[f"{timing[b['id']]['start']:.1f}-{timing[b['id']]['end']:.1f}" if b["id"] in timing else "-", b["id"], b["say"], b["visual"],
                   b.get("motion"), b.get("transition", "cut"), (b.get("sfx") or {}).get("prompt", "-")] for b in script["beats"]]), "",
           "## Cover", "", f"Beat {script['cover']['beat']}, words on it: \"{script['cover']['text']}\"", "",
           "## Upload text", "", "```", description, "```", "", "Tags: " + ", ".join(script.get("tags", [])), "",
           f"Pinned comment: {script.get('pinned_comment') or '-'}", "", f"Music: {script['music']['prompt'] or '-'}", ""]
    if script.get("sources"):
        out += ["## Sources", "", *[f"- {s}" for s in script["sources"]], ""]
    out += ["## Checks", "", *([f"- ERROR {e}" for e in errors] + [f"- Warning: {w}" for w in warnings] or ["- Script checks passed."])]
    if qa:
        out += [f"- {'ok' if c['ok'] else 'FAILED'}: {c['name']} ({c['detail']})" for c in qa["checks"]]
    out += ["", "Nothing here is published until you approve it.", ""]
    return write_text(path / "PACKAGE.md", "\n".join(out))
