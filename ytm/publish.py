"""Publishing with a real gate: plan -> a person approves that exact file and text -> upload -> ledger.

An approval is a fingerprint of the video, cover and every upload field. Change anything and it is void.
"""
import datetime as dt
import hashlib
import json
import zoneinfo

from . import api, qa, studio
from .core import DATA, YtmError, blocked_channels, config, now, parse_time, read_json, say, today, write_json
from .studio import folder, load

LEDGER = DATA / "published.json"
VISIBILITY = ("private", "unlisted", "public")


def _hash(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def when(text):
    """'2027-01-05 17:00' is read in the audience time zone from channel/config.json; ISO times with an offset are kept."""
    value = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    if value.tzinfo is None:
        value = value.replace(tzinfo=zoneinfo.ZoneInfo(config()["audience_timezone"]))
    return value.astimezone(dt.timezone.utc)


def plan(slug, visibility="private", publish_at=None, playlist=None):
    """Write the exact upload that would happen. Touches nothing online."""
    path, script, report = folder(slug), load(slug), qa.check(slug)
    if not report["passed"]:
        raise YtmError("Quality checks failed:\n  - " + "\n  - ".join(f"{c['name']}: {c['detail']}" for c in report["checks"] if not c["ok"]))
    if visibility not in VISIBILITY:
        raise YtmError(f"Visibility must be one of {', '.join(VISIBILITY)}")
    if not isinstance(script.get("realistic_ai"), bool) or not isinstance(script.get("made_for_kids"), bool):
        raise YtmError("script.json must answer realistic_ai and made_for_kids with true or false")
    description = "\n\n".join(filter(None, [script["description"].strip(), " ".join(script.get("hashtags", []))]))
    problems = []
    if any(c in script["title"] + description for c in "<>"):
        problems.append("YouTube rejects < and > in titles and descriptions")
    if len(description.encode()) > 5000:
        problems.append("description is over 5,000 bytes")
    if sum(len(t) + (2 if " " in t else 0) + 1 for t in script.get("tags", [])) > 500:
        problems.append("tags are over 500 characters")
    status = {"privacyStatus": visibility, "selfDeclaredMadeForKids": script["made_for_kids"],
              "containsSyntheticMedia": script["realistic_ai"]}
    if publish_at:
        moment = when(publish_at)
        if moment < now() + dt.timedelta(minutes=20):
            problems.append("the scheduled time must be at least 20 minutes ahead")
        status.update(privacyStatus="private", publishAt=moment.strftime("%Y-%m-%dT%H:%M:%SZ"))  # YouTube makes it public then
    if problems:
        raise YtmError("; ".join(problems))
    body = {"snippet": {"title": script["title"], "description": description, "tags": script.get("tags", []), "categoryId": script["category"],
                        "defaultLanguage": config()["language"], "defaultAudioLanguage": config()["language"]}, "status": status}
    value = {"slug": slug, "channel_id": config().get("channel_id"), "video": _hash(path / "video.mp4"), "cover": _hash(path / "cover.jpg"),
             "body": body, "playlist": playlist}
    value["fingerprint"] = fingerprint(value)
    write_json(path / "publish.json", value)
    studio.review(slug)
    return value


def fingerprint(value):
    return hashlib.sha256(json.dumps({k: v for k, v in value.items() if k != "fingerprint"}, sort_keys=True).encode()).hexdigest()[:20]


def summary(value):
    status = value["body"]["status"]
    if status.get("publishAt"):
        local = parse_time(status["publishAt"]).astimezone(zoneinfo.ZoneInfo(config()["audience_timezone"]))
        result = f"PUBLIC on {local:%a %d %b %Y %H:%M} {config()['audience_timezone']} ({status['publishAt']})"
    else:
        result = f"{status['privacyStatus'].upper()} immediately"
    return (f"Video:       {value['slug']}\nTitle:       {value['body']['snippet']['title']}\nChannel:     {value['channel_id'] or 'NOT SET'}\n"
            f"Becomes:     {result}\nAI label:    {'realistic AI content declared' if status['containsSyntheticMedia'] else 'not needed (clearly unrealistic / production help)'}\n"
            f"For kids:    {'yes' if status['selfDeclaredMadeForKids'] else 'no'}\nPlaylist:    {value['playlist'] or '-'}\nFingerprint: {value['fingerprint']}")


def approve(slug, code):
    """Record the owner's yes. The session hook makes a person confirm this command every time."""
    value = _verified_plan(slug)
    if code != value["fingerprint"]:
        raise YtmError(f"That is not the current plan. Current fingerprint: {value['fingerprint']}")
    write_json(folder(slug) / "approval.json", {"fingerprint": code, "approved": now().isoformat(timespec="seconds"),
                                                "expires": (now() + dt.timedelta(days=config()["limits"]["approval_valid_days"])).isoformat(timespec="seconds")})
    return value


def _verified_plan(slug):
    path = folder(slug)
    value = read_json(path / "publish.json")
    if not value:
        raise YtmError(f"No plan yet. Run: python3 -m ytm plan {slug}")
    if value["fingerprint"] != fingerprint(value) or value["video"] != _hash(path / "video.mp4") or value["cover"] != _hash(path / "cover.jpg"):
        raise YtmError("The video, cover or upload text changed after planning. Plan and approve again.")
    if value["channel_id"] != config().get("channel_id"):
        raise YtmError("The project channel changed after planning. Plan and approve again.")
    return value


def approved(slug):
    value, approval = _verified_plan(slug), read_json(folder(slug) / "approval.json")
    if not approval or approval["fingerprint"] != value["fingerprint"]:
        raise YtmError(f"Not approved. After the owner says yes: python3 -m ytm approve {slug} {value['fingerprint']}")
    if parse_time(approval["expires"]) < now():
        raise YtmError("The approval has expired. Ask again.")
    if not value["channel_id"]:
        raise YtmError("channel/config.json has no channel_id yet, so there is nowhere to publish.")
    if value["channel_id"] in blocked_channels():
        raise YtmError("Refused: that channel is blocked for this project.")
    return value


def _record(slug, value, video_id, route):
    ledger = read_json(LEDGER, [])
    status = value["body"]["status"]
    ledger.append({"slug": slug, "video_id": video_id, "title": value["body"]["snippet"]["title"], "route": route, "uploaded": today(),
                   "goes_public": status.get("publishAt") or (today() if status["privacyStatus"] == "public" else None),
                   "format": load(slug)["format"], "structure": load(slug)["structure"]})
    write_json(LEDGER, ledger)


def already(slug):
    return next((e for e in read_json(LEDGER, []) if e["slug"] == slug), None)


def publish(slug):
    """Upload an approved package with the official API."""
    if already(slug):
        raise YtmError(f"'{slug}' was already uploaded as {already(slug)['video_id']}")
    value, path = approved(slug), folder(slug)
    channel = api.require_target_channel()
    say(f"Uploading to {channel['title']}...")
    video_id = api.upload_video(path / "video.mp4", value["body"])["id"]
    _record(slug, value, video_id, "youtube-data-api")  # recorded first, so a later failure can never cause a second upload
    for label, step in (("cover", lambda: api.set_thumbnail(video_id, path / "cover.jpg")),
                        ("playlist", lambda: value["playlist"] and api.add_to_playlist(value["playlist"], video_id))):
        try:
            step()
        except YtmError as error:
            say(f"  Uploaded, but the {label} step failed: {error}")
    return video_id


def handoff(slug):
    """For connectors (Publora, Windsor, vidIQ): the approved fields to pass on, after the same gate."""
    value = approved(slug)
    if already(slug):
        raise YtmError(f"'{slug}' was already uploaded")
    return {"channel_id": value["channel_id"], "video": str(folder(slug) / "video.mp4"), "cover": str(folder(slug) / "cover.jpg"),
            **value["body"]["snippet"], **value["body"]["status"], "playlist": value["playlist"]}


def record(slug, video_id):
    """Log an upload made through a connector."""
    _record(slug, approved(slug), video_id, "connector")
