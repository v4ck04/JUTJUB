"""Competitor tracking from YouTube's official RSS feeds (no key, 15 latest uploads with live views and likes)."""
import collections
import datetime as dt
import re
import xml.etree.ElementTree as ET

from .core import (DATA, REPORTS, YtmError, blocked_channels, http, human, median, now, parse_time, read_json, say, table, today,
                   write_json, write_text)

FILE = DATA / "rivals.json"
FEED = "https://www.youtube.com/feeds/videos.xml?channel_id="
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015", "m": "http://search.yahoo.com/mrss/"}
STOP = set("the a an of to in on and or for is it this that with you your my his her he she they was are at from by how why what when "
           "who if as be not no do does did i we me so but shorts short viral fyp".split())


def add(channel_id, name=None, note=""):
    if not re.fullmatch(r"UC[\w-]{22}", channel_id):
        raise YtmError("Give the UC... channel ID (vidIQ results and channel page source show it), not a handle.")
    tracked = read_json(FILE, {})
    feed_name, _ = fetch(channel_id)
    tracked[channel_id] = {"name": name or feed_name, "note": note, "added": today(), **{
        k: v for k, v in tracked.get(channel_id, {}).items() if k == "videos"}}
    write_json(FILE, tracked)
    return tracked[channel_id]["name"]


def fetch(channel_id):
    root = ET.fromstring(http("GET", FEED + channel_id, want="bytes"))
    videos = []
    for entry in root.findall("a:entry", NS):
        stats = entry.find(".//m:statistics", NS)
        rating = entry.find(".//m:starRating", NS)
        link = entry.find("a:link", NS).get("href")
        videos.append({"id": entry.findtext("yt:videoId", namespaces=NS), "title": entry.findtext("a:title", namespaces=NS),
                       "published": entry.findtext("a:published", namespaces=NS), "is_short": "/shorts/" in link,
                       "views": int(stats.get("views")) if stats is not None else None,
                       "likes": int(rating.get("count")) if rating is not None else None})
    return root.findtext("a:title", namespaces=NS), videos


def pull():
    tracked = read_json(FILE, {})
    if not tracked:
        raise YtmError("No competitors tracked yet. Add one: python3 -m ytm rivals add UC...")
    for channel_id, channel in tracked.items():
        if channel_id in blocked_channels():
            continue
        try:
            _, videos = fetch(channel_id)
        except YtmError as error:
            say(f"  {channel['name']}: skipped ({error})")
            continue
        store = {v["id"]: v for v in channel.get("videos", [])}
        for video in videos:
            old = store.get(video["id"], {})
            history = [h for h in old.get("history", []) if h[0] != today()] + [[today(), video["views"]]]
            store[video["id"]] = {**video, "history": history[-30:]}
        channel["videos"] = sorted(store.values(), key=lambda v: v["published"], reverse=True)[:200]
        channel["pulled"] = today()
    write_json(FILE, tracked)
    return tracked


def analyse(channel):
    settled = [v for v in channel.get("videos", []) if v["views"] is not None and (now() - parse_time(v["published"])).days >= 2]
    if len(settled) < 5:
        return None
    middle = median([v["views"] for v in settled])
    times = sorted(parse_time(v["published"]) for v in channel["videos"])
    span = max((times[-1] - times[0]).total_seconds() / 86400, 1)
    hits = sorted((v for v in settled if v["views"] >= 2 * middle), key=lambda v: -v["views"])
    return {"median": middle, "settled": settled, "hits": hits, "per_week": 7 * (len(times) - 1) / span,
            "hours": collections.Counter(t.hour for t in times).most_common(3),
            "like_rate": median([100 * v["likes"] / v["views"] for v in settled if v["likes"] and v["views"]]),
            "shorts_share": 100 * sum(v["is_short"] for v in channel["videos"]) / len(channel["videos"])}


def _phrases(titles):
    counts = collections.Counter()
    for title in titles:
        words = [w for w in re.findall(r"[a-z']+", re.sub(r"#\w+", "", title.lower()))]
        grams = {" ".join(words[i:i + n]) for n in (1, 2, 3) for i in range(len(words) - n + 1)}
        counts.update(g for g in grams if not all(w in STOP for w in g.split()) and len(g) > 3)
    return counts


def _shape(title):
    clean = re.sub(r"#\w+", "", title).strip()
    marks = [name for name, test in (("question", "?" in clean), ("number", bool(re.search(r"\d", clean))), ("ellipsis", "…" in clean or "..." in clean),
             ("starts how/why/what", bool(re.match(r"(how|why|what)\b", clean, re.I))), ("CAPS word", bool(re.search(r"\b[A-Z]{4,}\b", clean)))) if test]
    return marks or ["plain statement"]


def report():
    tracked = {k: c for k, c in read_json(FILE, {}).items() if k not in blocked_channels()}
    analysed = {k: (c, analyse(c)) for k, c in tracked.items()}
    ready = {k: v for k, v in analysed.items() if v[1]}
    if not ready:
        raise YtmError("Not enough data yet: each channel needs 5 uploads older than two days. Run `rivals pull` first.")
    out = [f"# Competitors {today()}", "", "Source: YouTube's public channel feeds (latest 15 uploads per pull, kept over time). "
           "A 'hit' has at least 2x that channel's own median, so channel size does not decide it.", "",
           table(["Channel", "Uploads/week", "Median views", "Hits", "Like rate", "Shorts", "Usual hours (UTC)"],
                 [[c["name"], f"{a['per_week']:.1f}", human(a["median"]), f"{len(a['hits'])}/{len(a['settled'])}",
                   f"{a['like_rate']:.1f}%" if a["like_rate"] else "-", f"{a['shorts_share']:.0f}%",
                   ", ".join(f"{h}:00" for h, _ in a["hours"])] for c, a in sorted(ready.values(), key=lambda x: -x[1]["median"])]), "",
           "## Biggest hits against each channel's own normal", "",
           table(["Video", "Channel", "Views", "x median", "Title shape"],
                 [[f"[{v['title'][:75]}](https://youtu.be/{v['id']})", name, human(v["views"]), f"{v['views'] / m:.1f}x", ", ".join(_shape(v["title"]))]
                  for v, name, m in sorted(((v, c["name"], a["median"]) for c, a in ready.values() for v in a["hits"]),
                                           key=lambda x: -x[0]["views"] / x[2])[:20]]), ""]
    hit_titles = [v["title"] for _, a in ready.values() for v in a["hits"]]
    rest = [v["title"] for _, a in ready.values() for v in a["settled"] if v not in a["hits"]]
    hot, cold = _phrases(hit_titles), _phrases(rest)
    repeated = [(g, n, cold[g]) for g, n in hot.most_common(60) if n >= 2 and n / max(len(hit_titles), 1) > cold[g] / max(len(rest), 1)][:12]
    if repeated:
        out += ["## Wording that repeats in hits more than elsewhere", "",
                table(["Phrase", "In hits", "In other videos"], [[g, f"{n}/{len(hit_titles)}", f"{c}/{len(rest)}"] for g, n, c in repeated]), ""]
    waiting = [c["name"] for c, a in analysed.values() if not a]
    if waiting:
        out += [f"Too little data so far: {', '.join(waiting)}.", ""]
    out += ["Use this to find gaps and better angles. Do not reuse titles, scripts, characters or footage.", ""]
    return write_text(REPORTS / f"competitors-{today()}.md", "\n".join(out))
