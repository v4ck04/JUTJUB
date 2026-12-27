"""Final checks on the rendered file. A package that fails any of these cannot be approved for publishing."""
import json
import re
import subprocess

from .core import YtmError, read_json, today, write_json
from .render import FPS, H, W, _loudness, groups, missing, run
from .studio import folder, lint, load


def check(slug):
    path = folder(slug)
    video, timing = path / "video.mp4", read_json(path / "build" / "timing.json")
    if not video.exists():
        raise YtmError("No finished video.mp4 (a draft does not count). Render it first.")
    info = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", video]).stdout)
    picture = next(s for s in info["streams"] if s["codec_type"] == "video")
    sound = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    seconds, size = float(info["format"]["duration"]), int(info["format"]["size"])
    log = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-vf", "blackdetect=d=0.3:pix_th=0.06,freezedetect=n=0.0005:d=2.5",
                          "-af", "silencedetect=n=-45dB:d=1.2", "-f", "null", "-"], capture_output=True, text=True).stderr
    loudness, peak = _loudness(video)
    silences = [float(x) for x in re.findall(r"silence_duration: ([\d.]+)", log)]
    errors, warnings, _ = lint(slug)
    checks = []
    def add(name, ok, detail):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
    add("Vertical 1080x1920", (picture["width"], picture["height"]) == (W, H), f"{picture['width']}x{picture['height']}")
    add("Frame rate", picture["r_frame_rate"] == f"{FPS}/1", picture["r_frame_rate"])
    add("Length 25-60 s", 25 <= seconds <= 60.5, f"{seconds:.1f} s")
    add("Phone-safe codecs", picture["codec_name"] == "h264" and picture["pix_fmt"] == "yuv420p" and sound and sound["codec_name"] == "aac",
        f"{picture['codec_name']}/{picture['pix_fmt']}/{sound and sound['codec_name']}")
    add("Loudness near -14 LUFS", -15.5 <= loudness <= -12.8, f"{loudness:.1f} LUFS")
    add("No clipping", peak <= -.8, f"peak {peak:.1f} dBTP")
    add("Voice starts within 0.4 s", timing["words"][0]["start"] <= .4, f"{timing['words'][0]['start']:.2f} s")
    add("Every shot has a real picture", not missing(slug), "all present" if not missing(slug) else f"missing {', '.join(missing(slug))}")
    add("No black gaps", "black_start" not in log, "none" if "black_start" not in log else "found")
    add("No frozen picture", "freeze_start" not in log, "none" if "freeze_start" not in log else "found")
    add("No dead air", not silences, "none" if not silences else f"longest {max(silences):.1f} s")
    longest = max(b["end"] - b["start"] for b in timing["beats"])
    add("Picture changes often enough", longest <= 6.5, f"longest shot {longest:.1f} s, average {seconds / len(timing['beats']):.1f} s")
    captioned = sum(len(g) for g in groups(timing))
    add("Every word is captioned", captioned == len(timing["words"]) and (path / "captions.srt").exists(), f"{captioned}/{len(timing['words'])}")
    add("Script rules", not errors, "passed" if not errors else "; ".join(errors))
    add("Cover image", (path / "cover.jpg").exists() and (path / "cover.jpg").stat().st_size < 2_000_000, "cover.jpg under 2 MB")
    result = {"checked": today(), "passed": all(c["ok"] for c in checks), "checks": checks, "warnings": warnings,
              "facts": {"seconds": round(seconds, 1), "megabytes": round(size / 1e6, 1), "words": len(timing["words"]), "shots": len(load(slug)["beats"])}}
    write_json(path / "qa.json", result)
    return result
