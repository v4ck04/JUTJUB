"""Vertical video renderer: moving stills or clips, word-by-word captions, mixed sound. Needs ffmpeg, Pillow and numpy."""
import math
import multiprocessing
import random
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from . import audio
from .core import DATA, FONTS, YtmError, read_json, say
from .studio import folder, lint, load, number

W, H, FPS = 1080, 1920, 30
STILLS, CLIPS = (".jpg", ".jpeg", ".png", ".webp"), (".mp4", ".mov", ".webm")
CAPTION_Y, CAPTION_SIZE, CAPTION_WIDTH = 1330, 88, 820  # clear of the title below and the buttons on the right
FFMPEG = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]


def run(command, **kwargs):
    result = subprocess.run([str(c) for c in command], capture_output=True, text=True, **kwargs)
    if result.returncode:
        raise YtmError(f"{Path(str(command[0])).name} failed: {result.stderr.strip()[-600:]}")
    return result


def asset(slug, beat, kinds=CLIPS + STILLS):
    """The beat's own numbered file (1.mp4, 01.jpg) wins over a picture it shares with other beats."""
    base = folder(slug) / "assets"
    names = [n for n in (beat["id"], number(beat), beat.get("image")) if n]
    return next((base / f"{n}{ext}" for n in names for ext in kinds if (base / f"{n}{ext}").exists()), None)


def framing(beat, source):
    """Focus and zoom on a shared picture pick out a detail; a picture made for this beat is already framed."""
    if source and beat.get("image") and source.stem != beat["image"]:
        return {**beat, "focus": [.5, .45], "zoom": [1.0, 1.12]}
    return beat


def missing(slug):
    return [b["id"] for b in load(slug)["beats"] if asset(slug, b) is None]


def _placeholder(beat):
    """Storyboard frame, so timing can be judged before any picture exists. QA never passes these."""
    image = Image.new("RGB", (W, H), (22, 34, 40))
    draw, font = ImageDraw.Draw(image), ImageFont.truetype(str(FONTS / "InterDisplay-ExtraBold.otf"), 44)
    lines, line = [], ""
    for word in f"SHOT {beat['id']}: {beat['visual']}".split():
        if draw.textlength(f"{line} {word}", font=font) > 860:
            lines.append(line)
            line = ""
        line = f"{line} {word}".strip()
    draw.multiline_text((110, 420), "\n".join(lines + [line]), font=font, fill=(205, 215, 215), spacing=16)
    return image


def _cover(image, width, height):
    scale = max(width / image.width, height / image.height)
    image = image.resize((math.ceil(image.width * scale), math.ceil(image.height * scale)), Image.LANCZOS)
    left, top = (image.width - width) // 2, (image.height - height) // 2
    return image.crop((left, top, left + width, top + height))


def _path(beat):
    """Start and end framing as (centre x, centre y, zoom)."""
    x, y = beat.get("focus", [.5, .45])
    low, high = beat.get("zoom", [1.0, 1.12])
    low, high = max(low, 1.0), max(high, 1.0)
    drift = .055
    return {"push": ((.5, .5, low), (x, y, high)), "pull": ((x, y, high), (.5, .5, low)),
            "left": ((x + drift, y, high), (x - drift, y, high)), "right": ((x - drift, y, high), (x + drift, y, high)),
            "up": ((x, y + drift, high), (x, y - drift, high)), "down": ((x, y - drift, high), (x, y + drift, high)),
            "hold": ((x, y, low), (x, y, low + .06))}[beat.get("motion", "push")]


def _vignette():
    ys, xs = np.mgrid[0:H, 0:W]
    distance = np.sqrt(((xs - W / 2) / (W * .78)) ** 2 + ((ys - H * .46) / (H * .70)) ** 2)
    shade = 1 - .5 * np.clip(distance - .45, 0, 1) ** 1.5
    shade *= 1 - .22 * np.clip(1 - np.abs(ys - CAPTION_Y) / 230, 0, 1)  # soft band that keeps captions readable
    shade = shade * 255 + np.random.default_rng(1).random(shade.shape) - .5  # dither, so the gradient does not band
    return Image.fromarray(np.clip(shade, 0, 255).astype(np.uint8)).convert("RGB")


def _encoder(target):
    return subprocess.Popen([*FFMPEG, "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an",
                             "-c:v", "libx264", "-preset", "ultrafast", "-crf", "13", "-pix_fmt", "yuv420p", str(target)], stdin=subprocess.PIPE)


def _segment(job):
    beat, source, frames, target, previous = job
    if source and Path(source).suffix.lower() in CLIPS:
        run([*FFMPEG, "-i", source, "-an", "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},"
             f"tpad=stop_mode=clone:stop_duration=60", "-frames:v", frames, "-c:v", "libx264", "-preset", "veryfast", "-crf", "15",
             "-pix_fmt", "yuv420p", target])
        return target
    big = _cover(Image.open(source).convert("RGB") if source else _placeholder(beat), int(W * 1.25), int(H * 1.25))
    behind = _cover(Image.open(previous).convert("RGB"), W, H) if previous and beat.get("transition") == "fade" else None
    shade, white, black = _vignette(), Image.new("RGB", (W, H), "white"), Image.new("RGB", (W, H))
    (x0, y0, z0), (x1, y1, z1) = _path(beat)
    pipe = _encoder(target)
    for frame in range(frames):
        t = frame / max(frames - 1, 1)
        eased = t * .55 + (t * t * (3 - 2 * t)) * .45  # never quite stops, so cuts stay alive
        zoom = math.exp(math.log(z0) + (math.log(z1) - math.log(z0)) * eased)
        width, height = big.width / zoom, big.height / zoom
        x = min(max((x0 + (x1 - x0) * eased) * big.width, width / 2), big.width - width / 2)
        y = min(max((y0 + (y1 - y0) * eased) * big.height, height / 2), big.height - height / 2)
        left, top = max(x - width / 2, 0), max(y - height / 2, 0)
        picture = big.resize((W, H), Image.BICUBIC, (left, top, min(left + width, big.width), min(top + height, big.height)))
        if behind and frame < 9:
            picture = Image.blend(behind, picture, (frame + 1) / 10)
        picture = ImageChops.multiply(picture, shade)
        kind = beat.get("transition", "cut")
        if kind == "flash" and frame < 4:
            picture = Image.blend(picture, white, (4 - frame) * .12)
        if kind == "dip" and frame < 7:
            picture = Image.blend(black, picture, frame / 7)
        pipe.stdin.write(picture.tobytes())
    pipe.stdin.close()
    if pipe.wait():
        raise YtmError(f"Encoding beat {beat['id']} failed")
    return target


# ---------- captions ----------
def groups(timing):
    """Two to four words at a time, split at punctuation, beat changes and the width limit."""
    font = ImageFont.truetype(str(FONTS / "InterDisplay-Black.otf"), CAPTION_SIZE)
    result, current = [], []
    def width(words):
        return font.getlength(" ".join(clean(w["text"]) for w in words).upper())
    for word in timing["words"]:
        if current and (word["beat"] != current[-1]["beat"] or len(current) >= 4 or width(current + [word]) > CAPTION_WIDTH
                        or current[-1]["text"].rstrip("'\"’”")[-1:] in ".!?…:;," or word["start"] - current[-1]["end"] > .45):
            result.append(current)
            current = []
        current.append(word)
    return result + ([current] if current else [])


def clean(text):
    return text.strip("\"“”").replace("...", "").replace("…", "").replace("{", "").replace("}", "").rstrip(",;:")


def _stamp(seconds):
    cents = max(round(seconds * 100), 0)
    return f"{cents // 360000}:{cents // 6000 % 60:02d}:{cents // 100 % 60:02d}.{cents % 100:02d}"


def captions(slug, timing, accent="&H003CC4FF"):
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Word,Inter Display Black,{round(CAPTION_SIZE * 1.21)},&H00FFFFFF,&H00FFFFFF,&H00100C08,&H90000000,0,0,0,0,100,100,-1,0,1,7,3,5,120,120,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines, chunks = [], groups(timing)
    for index, chunk in enumerate(chunks):
        following = chunks[index + 1][0]["start"] if index + 1 < len(chunks) else timing["seconds"]
        stop = min(following, chunk[-1]["end"] + .5)
        for n, word in enumerate(chunk):
            start, end = word["start"], chunk[n + 1]["start"] if n + 1 < len(chunk) else stop
            text = " ".join((f"{{\\c{accent}}}{clean(w['text']).upper()}{{\\c&HFFFFFF&}}" if m == n else clean(w["text"]).upper()) for m, w in enumerate(chunk))
            pop = r"\fscx90\fscy90\t(0,90,\fscx100\fscy100)" if n == 0 else ""
            lines.append(f"Dialogue: 0,{_stamp(start)},{_stamp(end)},Word,,0,0,0,,{{\\pos({W // 2},{CAPTION_Y}){pop}}}{text}")
    path = folder(slug) / "build" / "captions.ass"
    path.write_text(head + "\n".join(lines) + "\n", encoding="utf-8")
    srt = []
    for index, chunk in enumerate(chunks, 1):
        a, b = (_stamp(t).replace(".", ",") + "0" for t in (chunk[0]["start"], chunk[-1]["end"]))
        srt.append(f"{index}\n0{a} --> 0{b}\n{' '.join(w['text'] for w in chunk)}\n")
    (folder(slug) / "captions.srt").write_text("\n".join(srt), encoding="utf-8")
    return path


# ---------- sound ----------
def _loudness(path):
    text = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"],
                          capture_output=True, text=True).stderr
    summary = text[text.rfind("Summary:"):]
    value = lambda label: float(summary.split(label)[1].split()[0])
    return value("I:"), value("Peak:")


def mix(slug, timing):
    build, script, length = folder(slug) / "build", load(slug), timing["seconds"]
    inputs, filters = ["-i", build / "voice.mp3"], []
    filters.append(f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo,highpass=f=75,acompressor=threshold=-20dB:ratio=2.5:attack=8:release=140,"
                   f"loudnorm=I=-16:TP=-2:LRA=8,aresample=48000,apad,atrim=0:{length:.3f},asplit=2[voice][key]")
    beds, index, track = [], 1, audio.music(slug)
    if track:
        inputs += ["-stream_loop", "-1", "-i", track]
        level = script["music"].get("level", .16)
        filters.append(f"[{index}:a]aformat=sample_rates=48000:channel_layouts=stereo,loudnorm=I=-16:TP=-2,aresample=48000,volume={level * 2.2:.3f},"
                       f"atrim=0:{length:.3f},afade=t=in:d=0.15,afade=t=out:st={length - .5:.3f}:d=0.5[bed]")
        filters.append("[bed][key]sidechaincompress=threshold=0.03:ratio=5:attack=15:release=320[music]")
        beds, index = ["[music]"], index + 1
    else:
        filters.append("[key]anullsink")
    starts = {b["id"]: b["start"] for b in timing["beats"]}
    for beat_id, path, offset, level in audio.effects(slug):
        inputs += ["-i", path]
        delay = max(int((starts[beat_id] + offset) * 1000), 0)
        filters.append(f"[{index}:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={level},adelay={delay}:all=1,apad,atrim=0:{length:.3f}[fx{index}]")
        beds.append(f"[fx{index}]")
        index += 1
    filters.append("[voice]" + "".join(beds) + f"amix=inputs={len(beds) + 1}:normalize=0:duration=first[mix]")
    draft, final = build / "mix.wav", build / "mix-final.wav"
    run([*FFMPEG, *inputs, "-filter_complex", ";".join(filters), "-map", "[mix]", "-ar", "48000", draft])
    level, _ = _loudness(draft)  # one plain gain plus a limiter keeps the dynamics that a second loudnorm would flatten
    run([*FFMPEG, "-i", draft, "-af", f"volume={-14 - level:.2f}dB,aresample=192000,alimiter=limit=0.80:attack=4:release=60:level=0,aresample=48000", final])
    return final


def build(slug, draft=False):
    """Render packages/<slug>/video.mp4. With draft=True missing pictures become storyboard cards."""
    if not shutil.which("ffmpeg"):
        raise YtmError("ffmpeg is not installed")
    errors, _, _ = lint(slug)
    if errors:
        raise YtmError("Fix the script first:\n  - " + "\n  - ".join(errors))
    gaps = missing(slug)
    if gaps and not draft:
        raise YtmError(f"No picture for beats {', '.join(gaps)}. Add assets/<id>.jpg or use --draft for a storyboard.")
    script, timing = load(slug), audio.make(slug)
    bounds = [b["start"] for b in timing["beats"][1:]] + [timing["seconds"]]
    marks = [0] + [round(b * FPS) for b in bounds]
    out = folder(slug) / ("draft.mp4" if gaps else "video.mp4")
    with tempfile.TemporaryDirectory(dir=folder(slug) / "build") as temp:
        jobs, previous = [], None
        for n, beat in enumerate(script["beats"]):
            source = asset(slug, beat)
            jobs.append((framing(beat, source), str(source) if source else None, marks[n + 1] - marks[n], f"{temp}/{n:03d}.mp4", previous))
            previous = str(source) if source and source.suffix.lower() in STILLS else None
        with multiprocessing.get_context("fork").Pool(min(4, multiprocessing.cpu_count())) as pool:
            parts = pool.map(_segment, jobs, chunksize=1)
        Path(temp, "list.txt").write_text("".join(f"file '{p}'\n" for p in parts))
        subtitles, sound = captions(slug, timing), mix(slug, timing)
        run([*FFMPEG, "-f", "concat", "-safe", "0", "-i", f"{temp}/list.txt", "-i", sound, "-vf",
             f"ass={subtitles}:fontsdir={FONTS}", "-c:v", "libx264", "-preset", "fast", "-crf", "19", "-maxrate", "16M", "-bufsize", "32M", "-profile:v", "high", "-pix_fmt", "yuv420p",
             "-r", FPS, "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-t", f"{timing['seconds']:.3f}", "-movflags", "+faststart", out])
    cover(slug)
    say(f"Rendered {out}")
    return out


def cover(slug):
    """Shorts cover: the chosen shot with at most a few large words."""
    script = load(slug)
    choice = script["cover"]
    beat = next((b for b in script["beats"] if b["id"] == choice["beat"]), script["beats"][0])
    source = asset(slug, beat, STILLS)
    if not source:
        return None
    image = _cover(Image.open(source).convert("RGB"), W, H)
    shade = Image.new("L", (1, H))
    shade.putdata([int(175 * max(0, 1 - abs(y - H * .185) / (H * .26))) for y in range(H)])
    image = Image.composite(Image.new("RGB", (W, H), (6, 10, 12)), image, shade.resize((W, H)))
    words, lines = choice["text"].upper().split(), []
    size = 170
    while size > 70:
        font, lines, line = ImageFont.truetype(str(FONTS / "InterDisplay-Black.otf"), size), [], ""
        for word in words:
            if line and font.getlength(f"{line} {word}") > 900:
                lines.append(line)
                line = ""
            line = f"{line} {word}".strip()
        lines.append(line)
        if len(lines) <= 3 and max(font.getlength(l) for l in lines) <= 900:
            break
        size -= 8
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw, text = ImageDraw.Draw(layer), "\n".join(lines)
    place = dict(font=font, anchor="mm", align="center", spacing=size * .06)
    draw.multiline_text((W / 2, H * .185 + 8), text, fill=(0, 0, 0, 210), **place)
    image.paste(Image.alpha_composite(image.convert("RGBA"), layer.filter(ImageFilter.GaussianBlur(14))).convert("RGB"))
    ImageDraw.Draw(image).multiline_text((W / 2, H * .185), text, fill=(255, 244, 222), **place)
    path = folder(slug) / "cover.jpg"
    image.save(path, quality=92)
    return path


def sheet(slug, video=None, columns=6, rows=3):
    """Contact sheet for looking at the whole edit in one picture."""
    video = Path(video) if video else next(p for p in (folder(slug) / "video.mp4", folder(slug) / "draft.mp4") if p.exists())
    length = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video]).stdout)
    path, count = folder(slug) / "build" / "sheet.jpg", columns * rows
    run([*FFMPEG, "-i", video, "-vf", f"fps={count / length:.6f},scale=300:-1,tile={columns}x{rows}", "-frames:v", "1", "-q:v", "3", path])
    return path
