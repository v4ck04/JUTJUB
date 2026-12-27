"""Niche radar: compare niches on the same yardstick, from real videos only.

Sources, all normalised to the same row: the official Data API (`scan`), vidIQ results that the
session hook saves to data/raw (`import`). Judgement scores (money, ease, policy, series) are kept
apart from measured ones and always labelled as judgement.
"""
import datetime as dt
import math
import re
from pathlib import Path

from . import api
from .core import DATA, REPORTS, YtmError, human, median, now, parse_number, read_json, say, table, today, write_json, write_text

NICHES = DATA / "niches.json"
SNAPSHOTS = DATA / "radar"
SMALL_CHANNEL = 10_000
WEIGHTS = {"reach": .20, "access": .25, "breakout": .20, "momentum": .15, "openness": .10, "engagement": .10}
JUDGED = ("money", "ease", "policy", "series")


def parse_vidiq(text):
    rows = []
    for block in re.split(r"\n### \d+\. ", "\n" + text)[1:]:
        def grab(pattern, default=None):
            match = re.search(pattern, block)
            return match[1].strip() if match else default
        length = grab(r"· (\d+(?::\d+)+)")
        seconds = 0
        for part in (length or "0").split(":"):
            seconds = seconds * 60 + int(part)
        rows.append({
            "id": grab(r"videoId `([\w-]{11})`"), "title": block.split("\n")[0].strip(),
            "channel": grab(r"\*\*Channel:\*\* (.+?) · [\d.,]+[KMB]? subscribers"),
            "channel_id": grab(r"channelId `(UC[\w-]{22})`"),
            "subs": parse_number(grab(r"· ([\d.,]+[KMB]?) subscribers", "")),
            "views": parse_number(grab(r"\*\*Performance:\*\* ([\d.,]+[KMB]?) views", "")),
            "breakout": parse_number(grab(r"· ([\d.,]+[KMB]?)x breakout", "")),
            "vph": parse_number(grab(r"· ([\d.,]+[KMB]?) views/hour", "")),
            "engagement": parse_number(grab(r"· ([\d.,]+)% engagement", "")),
            "published": grab(r"published (\d{4}-\d{2}-\d{2})"), "duration": seconds, "source": "vidiq-outliers"})
    return [r for r in rows if r["id"] and r["views"]]


def _log_scale(value, low, high):
    if not value or value <= 0:
        return 0.0
    return max(0.0, min(100.0, 100 * (math.log10(value) - math.log10(low)) / (math.log10(high) - math.log10(low))))


def score(rows, judged):
    """Measured part (60%) from the videos, judged part (40%) from niches.json."""
    count = len(rows)
    channels = {r["channel_id"] for r in rows}
    small = [r for r in rows if r["subs"] is not None and r["subs"] < SMALL_CHANNEL]
    measured = {
        "reach": _log_scale(median([r["views"] for r in rows]), 1e4, 1e7),
        "access": 100 * len(small) / count,
        "breakout": _log_scale(median([r["breakout"] for r in rows]), 1, 300),
        "momentum": 100 * sum(1 for r in rows if (r["vph"] or 0) >= 100) / count,
        "openness": 100 * len(channels) / count,
        "engagement": min(100, 25 * (median([r["engagement"] for r in rows]) or 0))}
    data = sum(WEIGHTS[k] * v for k, v in measured.items())
    judgement = sum(judged[k] for k in JUDGED) / (5 * len(JUDGED)) * 100
    return {"score": round(.6 * data + .4 * judgement, 1), "data_score": round(data, 1), "judgement_score": round(judgement, 1),
            "measured": {k: round(v, 1) for k, v in measured.items()}, "videos": count, "channels": len(channels),
            "small_channel_videos": len(small), "median_views": median([r["views"] for r in rows]),
            "median_breakout": median([r["breakout"] for r in rows]), "median_seconds": median([r["duration"] for r in rows]),
            "confidence": "good" if count >= 15 else "fair" if count >= 8 else "too few videos"}


def niches():
    value = read_json(NICHES)
    if not value:
        raise YtmError(f"No niches defined in {NICHES}")
    return value


def _snapshot_path(day=None):
    return SNAPSHOTS / f"{day or today()}.json"


def _store(key, rows, dropped, typical=None):
    niche = niches().get(key)
    if not niche:
        raise YtmError(f"Unknown niche '{key}'. Add it to data/niches.json first. Known: {', '.join(niches())}")
    if not rows:
        raise YtmError(f"No usable videos for '{key}'.")
    snapshot = read_json(_snapshot_path(), {"date": today(), "niches": {}})
    entry = {**score(rows, niche["judged"]), "query": niche["query"], "dropped_off_topic": dropped, "rows": rows}
    if typical:
        entry["typical_median_views"] = median([r["views"] for r in typical])
        entry["typical_sample"] = len(typical)
    snapshot["niches"][key] = entry
    write_json(_snapshot_path(), snapshot)
    return entry


def import_file(key, path, drop=()):
    rows = parse_vidiq(Path(path).read_text(encoding="utf-8"))
    unique = {r["id"]: r for r in rows if r["id"] not in set(drop)}
    return _store(key, list(unique.values()), len(rows) - len(unique))


def scan(keys=None, days=45, language="en"):
    """Official API scan. Two searches per niche: the winners, and a plain recent sample as the honest base rate."""
    for key in keys or list(niches()):
        niche = niches()[key]
        def usable(rows):
            return [r for r in rows if r["duration"] <= 180 and (r["language"] or language).startswith(language)]
        winners = usable(api.videos(api.search(niche["query"], "viewCount", days)))
        typical = usable(api.videos(api.search(niche["query"], "date", days, skip_recent_days=7)))
        entry = _store(key, winners, 0, typical)
        say(f"{key}: score {entry['score']}, {entry['videos']} winners, typical recent Short gets "
            f"{human(entry.get('typical_median_views'))} views")


def report(day=None):
    days = sorted(p.stem for p in SNAPSHOTS.glob("*.json"))
    if not days:
        raise YtmError("No radar snapshots yet. Run `radar scan` (API key) or `radar import` (vidIQ).")
    day = day or days[-1]
    snapshot = read_json(_snapshot_path(day))
    earlier = [d for d in days if d < day]
    previous = read_json(_snapshot_path(earlier[-1]))["niches"] if earlier else {}
    defined, rows = niches(), []
    ranked = sorted(snapshot["niches"].items(), key=lambda kv: -kv[1]["score"])
    for place, (key, n) in enumerate(ranked, 1):
        change = f"{n['score'] - previous[key]['score']:+.1f}" if key in previous else "new"
        rows.append([place, defined[key]["name"], n["score"], change, n["data_score"], n["judgement_score"], human(n["median_views"]),
                     f"{human(n['median_breakout'])}x", f"{n['small_channel_videos']}/{n['videos']}",
                     human(n.get("typical_median_views")), n["confidence"]])
    out = [f"# Niche radar {day}", "",
           "Measured from real Shorts. **These are the winners a search surfaces, not the average result**: they show what is "
           "possible for small channels, never what to expect. 'Typical' is the median of a plain recent sample when the "
           "official API was used, and '-' when it was not measured.", "",
           table(["#", "Niche", "Score", "Change", "Data", "Judgement", "Median views", "Median breakout",
                  f"From channels <{human(SMALL_CHANNEL)}", "Typical", "Confidence"], rows), "",
           "Score = 60% measured (reach, small-channel access, breakout, momentum, openness, engagement) + 40% judgement "
           "(money, ease of production, YouTube policy fit, series potential).", ""]
    top = ranked[0][1]["score"]
    tied = [defined[k]["name"] for k, n in ranked if top - n["score"] < 5]
    if len(tied) > 1:
        out += [f"**Read this as a tie:** {len(tied)} niches are within 5 points ({'; '.join(tied)}). Samples this small cannot "
                "separate them; choose by what you can make well, week after week.", ""]
    by_data = max(ranked, key=lambda kv: kv[1]["data_score"])
    if by_data[0] != ranked[0][0]:
        out += [f"On measured data alone the leader is **{defined[by_data[0]]['name']}** ({by_data[1]['data_score']}); "
                "the judgement scores change the order.", ""]
    for key, n in ranked:
        niche, best = defined[key], sorted(n["rows"], key=lambda r: -(r["breakout"] or 0))
        best = [r for r in best if (r["subs"] or 0) < 50_000][:5]
        out += [f"## {niche['name']}", "", niche["why"], "",
                "Judgement (1-5): " + ", ".join(f"{k} {niche['judged'][k]}" for k in JUDGED)
                + f". Search used: `{n['query']}`. Off-topic results removed: {n['dropped_off_topic']}.", "",
                table(["Example", "Channel", "Subs", "Views", "Breakout", "Published"],
                      [[f"[{r['title'][:70]}](https://youtube.com/shorts/{r['id']})", r["channel"], human(r["subs"]),
                        human(r["views"]), f"{human(r['breakout'])}x", r["published"]] for r in best]), ""]
    return write_text(REPORTS / f"niche-radar-{day}.md", "\n".join(out))
