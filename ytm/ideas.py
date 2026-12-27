"""Idea bank: Claude writes ideas, this scores them the same way every time, refuses repeats and remembers what was made."""
import re

from .core import DATA, PACKAGES, REPORTS, YtmError, read_json, similarity, slugify, table, today, write_json, write_text

BANK = DATA / "ideas.json"
SCORES = {"interest": .25, "retention": .25, "originality": .20, "series": .15, "competition": .10, "ease": .05}
FIELDS = ("title", "hook", "concept", "twist", "format", "evidence")
STATUSES = ("new", "picked", "made", "published", "rejected")


def total(idea):
    scores = dict(idea["scores"])
    if not idea["evidence"].strip() or idea["evidence"].strip().lower().startswith("guess"):
        scores["interest"] = min(scores["interest"], 5)  # interest without evidence is only a hunch
    return round(10 * sum(SCORES[k] * scores[k] for k in SCORES), 1)


def problems(idea):
    found = [f"missing '{f}'" for f in FIELDS if f not in idea or (f != "evidence" and not str(idea[f]).strip())]
    scores = idea.get("scores", {})
    found += [f"score '{k}' must be 1-10" for k in SCORES if not isinstance(scores.get(k), (int, float)) or not 1 <= scores[k] <= 10]
    if found:
        return found
    if len(idea["hook"].split()) > 14:
        found.append(f"hook is {len(idea['hook'].split())} words; the first 3 seconds hold about 9, never more than 14")
    if len(idea["title"]) > 70:
        found.append("title is over 70 characters and will be cut off on phones")
    if len(set(scores.values())) == 1:
        found.append("all scores are identical, so nothing was really judged")
    return found


def add(path, threshold=.5):
    """Validate a JSON list of ideas and add the good ones. Returns (added, refused)."""
    incoming, bank = read_json(path), read_json(BANK, [])
    if not isinstance(incoming, list):
        raise YtmError(f"{path} must be a JSON list of ideas")
    added, refused = [], []
    for idea in incoming:
        issues = problems(idea)
        if not issues:
            def key(i):
                return f"{i['title']} {i['concept']}"
            twin = max(bank, key=lambda b: similarity(key(b), key(idea)), default=None)
            if twin and similarity(key(twin), key(idea)) >= threshold:
                issues = [f"too close to existing idea '{twin['title']}'"]
        if issues:
            refused.append((idea.get("title", "?"), issues))
            continue
        slug, base, n = slugify(idea["title"]), slugify(idea["title"]), 2
        while any(b["id"] == slug for b in bank):
            slug, n = f"{base}-{n}", n + 1
        record = {"id": slug, "status": "new", "added": today(), **idea, "total": total(idea)}
        bank.append(record)
        added.append(record)
    write_json(BANK, bank)
    return added, refused


def ranked(status="new", limit=None):
    bank = sorted((i for i in read_json(BANK, []) if status in (None, i["status"])), key=lambda i: -i["total"])
    return bank[:limit] if limit else bank


def mark(idea_id, status):
    if status not in STATUSES:
        raise YtmError(f"Status must be one of {', '.join(STATUSES)}")
    bank = read_json(BANK, [])
    hit = next((i for i in bank if i["id"] == idea_id), None)
    if not hit:
        raise YtmError(f"No idea '{idea_id}'")
    hit["status"] = status
    write_json(BANK, bank)
    return hit


def pick(limit):
    """Best ideas for the next videos, never more than two in a row from one format so the feed does not feel templated."""
    pool, chosen = ranked("new"), []
    while pool and len(chosen) < limit:
        recent = [c["format"] for c in chosen[-2:]]
        index = next((i for i, idea in enumerate(pool) if not (len(recent) == 2 and set(recent) == {idea["format"]})), 0)
        chosen.append(pool.pop(index))
    return chosen


def report(limit=30):
    top = ranked("new", limit)
    if not top:
        raise YtmError("The idea bank has no new ideas.")
    out = [f"# Idea bank {today()}", "", "Score out of 100: interest 25%, retention 25%, originality 20%, series 15%, low competition 10%, ease 5%. "
           "The scores are Claude's judgement with the evidence shown; interest is capped at 5/10 when there is none.", "",
           table(["#", "Title", "Score", "Hook (first 3 s)", "Format", "Id"],
                 [[n, i["title"], i["total"], i["hook"], i["format"], f"`{i['id']}`"] for n, i in enumerate(top, 1)]), ""]
    for n, i in enumerate(top[:10], 1):
        out += [f"## {n}. {i['title']}", "", i["concept"], "", f"- **Twist:** {i['twist']}", f"- **Evidence:** {i['evidence'] or 'none'}",
                "- **Scores:** " + ", ".join(f"{k} {i['scores'][k]}" for k in SCORES),
                *([f"- **Before scripting:** {i['check']}"] if i.get("check") else []), ""]
    return write_text(REPORTS / f"ideas-{today()}.md", "\n".join(out))
