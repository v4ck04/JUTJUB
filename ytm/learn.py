"""Analytics: import real numbers, compare each video with the channel's own normal, say what to repeat.

Sources: YouTube Studio CSV export, Windsor.ai / vidIQ rows saved as JSON, or the Analytics API after `login`.
"""
import csv
import re

from . import api
from .core import DATA, REPORTS, YtmError, blocked_channels, config, human, median, read_json, similarity, table, today, write_json, write_text
from .publish import LEDGER
from .studio import folder, load

STORE = DATA / "analytics.json"
ALIASES = {
    "id": ("content", "video id", "video_id", "video"), "title": ("video title", "title", "video_title"),
    "views": ("views",), "engaged_views": ("engaged views", "engagedviews", "engaged_views"),
    "stayed": ("stayed to watch (%)", "viewed (vs. swiped away) (%)", "viewed vs swiped away (%)", "stayed to watch", "viewed_percentage"),
    "seconds": ("average view duration", "averageviewduration", "average_view_duration", "average_view_duration_seconds"),
    "percent": ("average percentage viewed (%)", "averageviewpercentage", "average_view_percentage"),
    "likes": ("likes",), "comments": ("comments added", "comments"), "shares": ("shares",),
    "subs": ("subscribers gained", "subscribersgained", "subscribers_gained", "subscribers"),
    "returning": ("returning viewers", "returning_viewers"), "published": ("video publish time", "published", "video_published_at", "publish_date"),
    "ctr": ("impressions click-through rate (%)", "ctr"), "impressions": ("impressions",)}
TEXT = ("id", "title", "published")


def _number(value):
    if value in (None, "", "-", "—"):
        return None
    text = str(value).strip().replace(",", "").rstrip("%")
    if re.fullmatch(r"\d+(:\d\d){1,2}", text):
        total = 0
        for part in text.split(":"):
            total = total * 60 + int(part)
        return float(total)
    try:
        return float(text)
    except ValueError:
        return None


def _clean(row):
    lowered, result = {str(k).strip().lower().lstrip("\ufeff"): v for k, v in row.items()}, {}
    for field, names in ALIASES.items():
        value = next((lowered[n] for n in names if n in lowered), None)
        result[field] = (str(value).strip() if value not in (None, "") else None) if field in TEXT else _number(value)
    return result


def ingest(path=None):
    """Read a Studio CSV, a JSON list of rows, or (no path) the Analytics API of the signed-in channel."""
    if path is None:
        channel = api.require_target_channel()
        rows = api.report("views,engagedViews,averageViewDuration,averageViewPercentage,likes,comments,shares,subscribersGained",
                          "video", sort="-views", limit=200)
        rows, origin = [_clean(r) for r in rows], f"YouTube Analytics API ({channel['title']})"
        for video in api.videos([r["id"] for r in rows]):
            next(r for r in rows if r["id"] == video["id"]).update(title=video["title"], published=video["published"])
    elif str(path).lower().endswith(".csv"):
        with open(path, encoding="utf-8-sig", newline="") as handle:
            rows, origin = [_clean(r) for r in csv.DictReader(handle)], "YouTube Studio export"
    else:
        data = read_json(path)
        data = data.get("data") or data.get("result") or data.get("rows") if isinstance(data, dict) else data
        if any(v in blocked_channels() for r in data for v in r.values() if isinstance(v, str)):
            raise YtmError("These rows belong to a blocked channel, not to this project's channel.")
        rows, origin = [_clean(r) for r in data], "connector rows"
    rows = [r for r in rows if r["id"] and r["id"].lower() != "total" and r["views"] is not None]
    if not rows:
        raise YtmError("No video rows found. Export the 'Content' tab from YouTube Studio Advanced mode as CSV.")
    store = read_json(STORE, {"videos": {}, "snapshots": []})
    for row in rows:
        known = store["videos"].setdefault(row["id"], {})
        known.update({k: v for k, v in row.items() if v is not None})
        known["history"] = ([h for h in known.get("history", []) if h[0] != today()] + [[today(), row["views"]]])[-60:]
    store["snapshots"] = (store["snapshots"] + [{"date": today(), "source": origin, "videos": len(rows)}])[-100:]
    write_json(STORE, store)
    return len(rows), origin


def _joined():
    store = read_json(STORE)
    if not store or not store["videos"]:
        raise YtmError("No analytics imported yet. Run: python3 -m ytm learn import <studio.csv>")
    made = {e["video_id"]: e for e in read_json(LEDGER, [])}
    rows = []
    for video in store["videos"].values():
        entry = made.get(video["id"], {})
        script = load(entry["slug"]) if entry else {}
        hook = script["beats"][0]["say"] if script else None
        rows.append({**video, "slug": entry.get("slug"), "format": entry.get("format"), "structure": entry.get("structure"), "hook": hook,
                     "hook_type": hook_type(hook) if hook else None,
                     "subs_per_1k": 1000 * video["subs"] / video["views"] if video.get("subs") is not None and video["views"] else None})
    return rows, store["snapshots"][-1]


def hook_type(text):
    lowered = text.lower()
    if "?" in text:
        return "question"
    if re.match(r"(rule|never|don't|if you)", lowered):
        return "rule / warning"
    if re.search(r"\b(i|my|we)\b", lowered):
        return "first person"
    if re.search(r"\d", text):
        return "number"
    return "strange event"


def report():
    rows, source = _joined()
    middle = {k: median([r.get(k) for r in rows]) for k in ("views", "percent", "stayed", "seconds", "subs_per_1k")}
    def against(row, key):
        return row[key] / middle[key] if row.get(key) is not None and middle.get(key) else None
    rows.sort(key=lambda r: -(r["views"] or 0))
    percent = lambda v: "-" if v is None else f"{v:.0f}%"
    out = [f"# Channel performance {today()}", "", f"Source: {source['source']}, {len(rows)} videos. Every comparison is with this channel's own median.", "",
           table(["Median video", "Views", "Watched", "Stayed (not swiped)", "Avg. seconds", "Subs per 1K views"],
                 [["", human(middle["views"]), percent(middle["percent"]), percent(middle["stayed"]), human(middle["seconds"]),
                   f"{middle['subs_per_1k']:.1f}" if middle["subs_per_1k"] is not None else "-"]]), ""]
    if len(rows) < 8:
        out += [f"**Only {len(rows)} videos: too few to separate a pattern from luck.** Treat everything below as a question to test, not a rule.", ""]
    out += ["## Videos", "", table(["Video", "Views", "x median", "Watched", "Stayed", "Subs/1K", "Format"],
            [[(r.get("title") or r["id"])[:60], human(r["views"]), f"{against(r, 'views'):.1f}x" if against(r, "views") else "-", percent(r.get("percent")),
              percent(r.get("stayed")), f"{r['subs_per_1k']:.1f}" if r["subs_per_1k"] is not None else "-", r["format"]] for r in rows[:30]]), ""]
    for key, label in (("format", "Format"), ("structure", "Story structure"), ("hook_type", "Opening line type")):
        groups = {}
        for row in rows:
            if row.get(key):
                groups.setdefault(row[key], []).append(row)
        solid = {k: v for k, v in groups.items() if len(v) >= 3}
        if len(solid) >= 2:
            out += [f"## {label}", "", table([label, "Videos", "Median views", "Watched", "Stayed", "Subs/1K"],
                    [[k, len(v), human(median([r["views"] for r in v])), percent(median([r.get("percent") for r in v])),
                      percent(median([r.get("stayed") for r in v])), human(median([r["subs_per_1k"] for r in v]))]
                     for k, v in sorted(solid.items(), key=lambda kv: -median([r["views"] for r in kv[1]]))]), ""]
        elif groups:
            out += [f"{label}: not compared yet (needs at least two groups of three videos).", ""]
    out += ["## What the numbers point to", ""]
    notes = []
    for row in rows:
        name, views, stay, watched = (row.get("title") or row["id"])[:55], against(row, "views"), against(row, "stayed"), against(row, "percent")
        if stay and watched and stay < .9 and watched >= 1:
            notes.append(f"**{name}**: people who stayed watched to the end, but more swiped away. Keep the story, change the first 2 seconds.")
        elif stay and watched and stay >= 1 and watched < .9:
            notes.append(f"**{name}**: the opening held people, the middle lost them. Check its retention curve and cut the slow beat.")
        elif views and views >= 2:
            notes.append(f"**{name}**: {views:.1f}x the usual views. Make a second episode with a different story shape.")
        elif row["subs_per_1k"] and middle["subs_per_1k"] and row["subs_per_1k"] >= 2 * middle["subs_per_1k"]:
            notes.append(f"**{name}**: turns viewers into subscribers at twice the usual rate, even if views are ordinary.")
    out += [f"- {n}" for n in notes[:10]] or ["- Nothing stands out from the channel's normal yet."]
    absent = [label for key, label in (("stayed", "viewed vs. swiped away"), ("returning", "returning viewers")) if not any(r.get(key) is not None for r in rows)]
    if absent:
        out += ["", f"Not in this data: {', '.join(absent)}. YouTube only shows these in Studio; add the column in Advanced mode and export again."]
    return write_text(REPORTS / f"performance-{today()}.md", "\n".join(out + [""]))


def retention(slug, path):
    """Match a retention curve (CSV/JSON rows with a time ratio and a watch ratio) to the script, line by line."""
    timing = read_json(folder(slug) / "build" / "timing.json")
    if not timing:
        raise YtmError(f"No timings for '{slug}'")
    if str(path).lower().endswith(".csv"):
        with open(path, encoding="utf-8-sig", newline="") as handle:
            raw = list(csv.DictReader(handle))
    else:
        raw = read_json(path)
        raw = raw.get("data") or raw.get("result") if isinstance(raw, dict) else raw
    points = []
    for row in raw:
        keys = {k.lower(): _number(v) for k, v in row.items()}
        time = next((v for k, v in keys.items() if v is not None and ("ratio" in k and "time" in k or "position" in k)), None)
        watch = next((v for k, v in keys.items() if v is not None and ("watch" in k or "retention" in k) and "time" not in k and "position" not in k), None)
        if time is not None and watch is not None:
            points.append((time / 100 if "%" in "".join(row) and time > 1 else time, watch if watch > 3 else watch * 100))
    points.sort()
    if len(points) < 10:
        raise YtmError("Need at least 10 points with a video position and an audience retention column.")
    if points[-1][0] > 1.5:
        points = [(t / points[-1][0], w) for t, w in points]
    def at(second):
        ratio = min(second / timing["seconds"], 1)
        before = max((p for p in points if p[0] <= ratio), default=points[0])
        after = min((p for p in points if p[0] >= ratio), default=points[-1])
        return before[1] if after[0] == before[0] else before[1] + (after[1] - before[1]) * (ratio - before[0]) / (after[0] - before[0])
    lines = {b["id"]: b["say"] for b in load(slug)["beats"]}
    rows = []
    for beat in timing["beats"]:
        change = at(beat["end"]) - at(beat["start"])
        rows.append((beat, change, change / max(beat["end"] - beat["start"], .1)))
    worst = sorted(rows, key=lambda r: r[2])[:3]
    out = [f"# Retention by line: {load(slug)['title']}", "", table(["Time", "Line", "Watching at start", "Change", "Per second"],
           [[f"{b['start']:.1f}-{b['end']:.1f}", lines[b["id"]], f"{at(b['start']):.0f}%", f"{c:+.1f}", f"{r:+.2f}"] for b, c, r in rows]), "",
           "## Biggest losses", "", *[f"- {b['start']:.1f} s, \"{lines[b['id']]}\": {c:+.1f} points" for b, c, _ in worst if c < 0], ""]
    return write_text(folder(slug) / "retention.md", "\n".join(out))


def next_up(limit=5):
    """What to make next: idea-bank score, adjusted by how that format really performed here."""
    from . import ideas
    try:
        rows, _ = _joined()
    except YtmError:
        rows = []
    middle, factor = median([r["views"] for r in rows]), {}
    for name in {r["format"] for r in rows if r["format"]}:
        mine = [r["views"] for r in rows if r["format"] == name]
        if len(mine) >= 3 and middle:
            factor[name] = max(.75, min(1.3, (median(mine) / middle) ** .4))
    ranked = sorted(({**i, "adjusted": round(i["total"] * factor.get(i["format"], 1), 1), "proven": i["format"] in factor} for i in ideas.ranked("new")),
                    key=lambda i: -i["adjusted"])
    return ranked[:limit], bool(factor)
