"""Voice, music and sound effects through ElevenLabs. Everything is cached, so a rebuild never pays twice.

Auth: the cloud proxy adds the key; on a local machine set ELEVENLABS_API_KEY.
"""
import base64
import hashlib
import json
import os

from .core import DATA, YtmError, config, http, read_json, say, write_json
from .studio import folder, lint, load

API = "https://api.elevenlabs.io/v1"


def _headers():
    return {"xi-api-key": os.environ.get("ELEVENLABS_API_KEY", "added-by-proxy")}


def _key(*parts):
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:16]


def balance():
    data = http("GET", f"{API}/user/subscription", _headers())
    return {"plan": data["tier"], "used": data["character_count"], "limit": data["character_limit"],
            "left": data["character_limit"] - data["character_count"]}


def voice(slug):
    """One take for the whole narration (better acting than line by line) plus exact word timings."""
    errors, _, _ = lint(slug)
    if errors:
        raise YtmError("Fix the script first:\n  - " + "\n  - ".join(errors))
    script, settings, build = load(slug), {**config()["voice"], **load(slug).get("voice", {})}, folder(slug) / "build"
    text, spans = "", []
    for beat in script["beats"]:
        text += "\n\n" if beat.get("pause") else " " if text else ""
        spans.append((beat["id"], len(text), len(text) + len(beat["say"])))
        text += beat["say"]
    key = _key(text, settings["voice_id"], settings["model"], settings.get("speed", 1.0))
    old = read_json(build / "timing.json")
    if old and old["key"] == key and (build / "voice.mp3").exists():
        return old
    cap = config()["limits"]["elevenlabs_credits_per_video"]
    if len(text) > cap:
        raise YtmError(f"Narration needs about {len(text)} credits, over the {cap} per-video limit in channel/config.json")
    data = http("POST", f"{API}/text-to-speech/{settings['voice_id']}/with-timestamps?output_format=mp3_44100_192", _headers(),
                {"text": text, "model_id": settings["model"], "language_code": None,
                 "voice_settings": {"stability": .42, "similarity_boost": .8, "style": .25, "speed": settings.get("speed", 1.0)}}, timeout=180)
    build.mkdir(parents=True, exist_ok=True)
    (build / "voice.mp3").write_bytes(base64.b64decode(data["audio_base64"]))
    marks = data["alignment"]
    if "".join(marks["characters"]) != text:
        raise YtmError("ElevenLabs returned timings for different text; run voice again")
    timing = {"key": key, "words": [], "beats": []}
    for beat_id, start, end in spans:
        word, first = "", None
        for index in range(start, end + 1):
            char = text[index] if index < end else " "
            if char.isspace():
                if word:
                    timing["words"].append({"text": word, "start": marks["character_start_times_seconds"][first],
                                            "end": marks["character_end_times_seconds"][index - 1], "beat": beat_id})
                word, first = "", None
            else:
                first = index if first is None else first
                word += char
        mine = [w for w in timing["words"] if w["beat"] == beat_id]
        timing["beats"].append({"id": beat_id, "start": mine[0]["start"], "end": mine[-1]["end"]})
    # a picture stays up until the next line starts
    for current, following in zip(timing["beats"], timing["beats"][1:]):
        current["end"] = max(following["start"] - .06, current["start"] + .3)
    timing["beats"][0]["start"] = 0.0
    timing["beats"][-1]["end"] += script.get("tail", .7)
    timing["seconds"] = timing["beats"][-1]["end"]
    write_json(build / "timing.json", timing)
    return timing


def music(slug):
    script, build = load(slug), folder(slug) / "build"
    timing, prompt = read_json(build / "timing.json"), (script.get("music") or {}).get("prompt")
    own = next((folder(slug) / "assets").glob("music.*"), None)
    if own:
        return own
    if not prompt:
        return None
    if not timing:
        raise YtmError("Run voice first; music is cut to its length")
    length = int(max(timing["seconds"] + 1, 10) * 1000)
    target, stamp = build / "music.mp3", build / "music.key"
    key = _key(prompt, length // 1000)
    if not (target.exists() and stamp.exists() and stamp.read_text() == key):
        audio = http("POST", f"{API}/music?output_format=mp3_44100_192", _headers(),
                     {"prompt": prompt, "music_length_ms": length, "force_instrumental": True}, timeout=300, want="bytes")
        target.write_bytes(audio)
        stamp.write_text(key)
    return target


def effects(slug):
    """Sound effects live in data/sfx and are shared by all videos, so the library grows and costs shrink."""
    found = []
    for beat in load(slug)["beats"]:
        effect = beat.get("sfx")
        if not effect:
            continue
        path = DATA / "sfx" / f"{_key(effect['prompt'], effect.get('seconds'))}.mp3"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(http("POST", f"{API}/sound-generation?output_format=mp3_44100_128", _headers(),
                                  {"text": effect["prompt"], "duration_seconds": effect.get("seconds"), "prompt_influence": .45}, timeout=180, want="bytes"))
            index = read_json(DATA / "sfx" / "index.json", {})
            index[path.name] = effect["prompt"]
            write_json(DATA / "sfx" / "index.json", index)
        found.append((beat["id"], path, effect.get("offset", 0), effect.get("level", .5)))
    return found


def make(slug):
    before = balance()
    timing = voice(slug)
    music(slug)
    count = len(effects(slug))
    after = balance()
    say(f"Audio ready: {timing['seconds']:.1f} s, {count} effects. ElevenLabs credits used: {after['used'] - before['used']}, left: {after['left']}")
    return timing
