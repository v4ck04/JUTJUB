"""Official YouTube Data + Analytics API client.

Public research needs only an API key: set YOUTUBE_API_KEY, or (cloud sessions) save a network
secret for youtube.googleapis.com with header X-Goog-Api-Key and the proxy adds it.
Channel access uses Google's device flow, so it works without a local browser.

Quota facts (developers.google.com/youtube/v3/determine_quota_cost, checked 2026-12-27):
100 search.list calls/day, 100 videos.insert calls/day, 10,000 units/day for everything else.
"""
import datetime as dt
import json
import os
import time
import urllib.parse
from pathlib import Path

from .core import DATA, SECRETS, HttpError, YtmError, blocked_channels, config, http, now, read_json, say, write_json

DATA_API = "https://youtube.googleapis.com/youtube/v3"
UPLOAD_API = "https://www.googleapis.com/upload/youtube/v3"
ANALYTICS_API = "https://youtubeanalytics.googleapis.com/v2/reports"
SCOPE = "https://www.googleapis.com/auth/youtube"
LIMITS = {"search": 100, "upload": 100, "units": 10_000}
KEY_HELP = ("No working YouTube API key. Create one at console.cloud.google.com (enable 'YouTube Data API v3', then "
            "Credentials > API key), and set YOUTUBE_API_KEY or save it as a network secret for "
            "youtube.googleapis.com with header X-Goog-Api-Key. See README > Setup.")


# ---------- quota ledger ----------
def _quota_day():
    return (now() - dt.timedelta(hours=8)).strftime("%Y-%m-%d")  # quota resets at midnight Pacific


def spend(bucket, amount=1):
    path = DATA / "quota.json"
    day, ledger = _quota_day(), read_json(path, {})
    used = ledger.get(day, {"search": 0, "upload": 0, "units": 0})
    if used[bucket] + amount > LIMITS[bucket]:
        raise YtmError(f"Daily YouTube quota for '{bucket}' would be exceeded ({used[bucket]}/{LIMITS[bucket]}). "
                       "It resets at midnight Pacific time.")
    used[bucket] += amount
    write_json(path, {day: used})
    return used


# ---------- public data ----------
def get(path, params, bucket="units", token=None):
    spend(bucket)
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    if not token and os.environ.get("YOUTUBE_API_KEY"):
        headers["X-Goog-Api-Key"] = os.environ["YOUTUBE_API_KEY"]
    query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    try:
        return http("GET", f"{DATA_API}/{path}?{query}", headers)
    except HttpError as error:
        if not token and error.status in (400, 401, 403) and "quota" not in str(error).lower():
            raise YtmError(f"{KEY_HELP} (YouTube said: {error})") from None
        raise


def search(query, order="viewCount", days=30, skip_recent_days=0, limit=50, region="US", language="en", duration="short"):
    after = (now() - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    before = (now() - dt.timedelta(days=skip_recent_days)).strftime("%Y-%m-%dT%H:%M:%SZ") if skip_recent_days else None
    data = get("search", {"part": "id", "type": "video", "q": query, "order": order, "maxResults": limit,
                          "publishedAfter": after, "publishedBefore": before, "regionCode": region,
                          "relevanceLanguage": language, "videoDuration": duration}, bucket="search")
    return [item["id"]["videoId"] for item in data.get("items", []) if item["id"].get("videoId")]


def _batched(path, part, ids):
    items = []
    ids = list(dict.fromkeys(ids))
    for start in range(0, len(ids), 50):
        items += get(path, {"part": part, "id": ",".join(ids[start:start + 50]), "maxResults": 50}).get("items", [])
    return items


def parse_iso_duration(text):
    import re
    match = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", text or "")
    days, hours, minutes, seconds = (int(x or 0) for x in match.groups())
    return days * 86400 + hours * 3600 + minutes * 60 + seconds


def videos(ids):
    """Video rows joined with channel size, in the same shape every other source is normalised to."""
    rows = _batched("videos", "snippet,statistics,contentDetails", ids)
    channels = {c["id"]: c for c in _batched("channels", "statistics", [r["snippet"]["channelId"] for r in rows])}
    result = []
    for row in rows:
        stats, snippet = row.get("statistics", {}), row["snippet"]
        channel = channels.get(snippet["channelId"], {}).get("statistics", {})
        views = int(stats.get("viewCount", 0))
        uploads = max(int(channel.get("videoCount", 1) or 1), 1)
        average = int(channel.get("viewCount", 0) or 0) / uploads
        age_hours = max((now() - dt.datetime.fromisoformat(snippet["publishedAt"].replace("Z", "+00:00"))).total_seconds() / 3600, 1)
        result.append({
            "id": row["id"], "title": snippet["title"], "channel": snippet["channelTitle"],
            "channel_id": snippet["channelId"], "views": views,
            "subs": None if channel.get("hiddenSubscriberCount") else int(channel.get("subscriberCount", 0) or 0),
            "published": snippet["publishedAt"][:10], "duration": parse_iso_duration(row["contentDetails"].get("duration")),
            "engagement": round(100 * (int(stats.get("likeCount", 0)) + int(stats.get("commentCount", 0))) / views, 2) if views else None,
            "vph": round(views / age_hours, 1), "breakout": round(views / average, 1) if average else None,
            "language": snippet.get("defaultAudioLanguage") or snippet.get("defaultLanguage"), "source": "youtube-data-api"})
    return result


# ---------- channel sign-in (OAuth device flow) ----------
def _client():
    client = read_json(SECRETS / "client.json")
    if client:
        client = client.get("installed") or client.get("web") or client
        return client["client_id"], client["client_secret"]
    if os.environ.get("YT_CLIENT_ID") and os.environ.get("YT_CLIENT_SECRET"):
        return os.environ["YT_CLIENT_ID"], os.environ["YT_CLIENT_SECRET"]
    raise YtmError("No OAuth client. Put the downloaded 'TVs and Limited Input devices' client JSON at "
                   "secrets/client.json (git-ignored). See README > Setup.")


def _form(url, fields):
    return http("POST", url, {"Content-Type": "application/x-www-form-urlencoded"}, urllib.parse.urlencode(fields).encode())


def _save_token(token):
    path = write_json(SECRETS / "token.json", token)
    path.chmod(0o600)


def login():
    client_id, client_secret = _client()
    device = _form("https://oauth2.googleapis.com/device/code", {"client_id": client_id, "scope": SCOPE})
    say(f"\nOn any phone or computer open  {device['verification_url']}  and enter the code  {device['user_code']}")
    say("Choose the Google account and the channel this project should manage. Waiting...\n")
    deadline, interval = time.time() + int(device["expires_in"]), int(device.get("interval", 5))
    while time.time() < deadline:
        time.sleep(interval)
        try:
            token = _form("https://oauth2.googleapis.com/token", {
                "client_id": client_id, "client_secret": client_secret, "device_code": device["device_code"],
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code"})
        except HttpError as error:
            text = str(error)
            if "slow_down" in text:
                interval += 5
                continue
            if "authorization_pending" in text:
                continue
            raise
        token["expires_at"] = time.time() + token["expires_in"] - 60
        _save_token(token)
        channel = my_channel()
        if channel["id"] in blocked_channels():
            (SECRETS / "token.json").unlink()
            raise YtmError(f"That is {channel['title']}, a blocked channel for this project. Sign-in was discarded.")
        return channel
    raise YtmError("The code expired before it was approved. Run login again.")


def access_token():
    token = read_json(SECRETS / "token.json")
    if not token:
        raise YtmError("Not signed in to a channel. Run: python3 -m ytm login")
    if token.get("expires_at", 0) < time.time():
        client_id, client_secret = _client()
        fresh = _form("https://oauth2.googleapis.com/token", {
            "client_id": client_id, "client_secret": client_secret,
            "refresh_token": token["refresh_token"], "grant_type": "refresh_token"})
        token.update(fresh, expires_at=time.time() + fresh["expires_in"] - 60)
        _save_token(token)
    return token["access_token"]


def my_channel():
    items = get("channels", {"part": "snippet,statistics", "mine": "true"}, token=access_token()).get("items", [])
    if not items:
        raise YtmError("The signed-in Google account has no YouTube channel.")
    return {"id": items[0]["id"], "title": items[0]["snippet"]["title"], "statistics": items[0]["statistics"]}


def require_target_channel():
    """The only door to write calls: the signed-in channel must be the configured one and never a blocked one."""
    channel, expected = my_channel(), config().get("channel_id")
    if channel["id"] in blocked_channels():
        raise YtmError(f"Refused: signed in to {channel['title']}, which is blocked for this project.")
    if not expected:
        raise YtmError(f"channel/config.json has no channel_id. Signed in to {channel['title']} ({channel['id']}); "
                       "set it there if that is the new channel.")
    if channel["id"] != expected:
        raise YtmError(f"Refused: signed in to {channel['title']} ({channel['id']}), but the project channel is {expected}.")
    return channel


# ---------- writes: only ytm.publish calls these ----------
def upload_video(path, body):
    if "privacyStatus" not in body.get("status", {}):
        raise YtmError("Refused: privacyStatus must be explicit (YouTube defaults to PUBLIC when it is missing).")
    size, token = Path(path).stat().st_size, access_token()
    spend("upload")
    _, headers, _ = http("POST", f"{UPLOAD_API}/videos?uploadType=resumable&part=snippet,status",
                         {"Authorization": f"Bearer {token}", "X-Upload-Content-Length": str(size),
                          "X-Upload-Content-Type": "video/mp4"}, body, want="response")
    location = next(v for k, v in headers.items() if k.lower() == "location")
    chunk, start = 8 * 1024 * 1024, 0
    with open(path, "rb") as handle:
        while start < size:
            handle.seek(start)
            part = handle.read(chunk)
            end = start + len(part) - 1
            for attempt in range(4):
                try:
                    status, _, answer = http("PUT", location, {"Content-Range": f"bytes {start}-{end}/{size}"}, part,
                                             timeout=600, want="response")
                    break
                except YtmError as error:
                    if attempt == 3 or getattr(error, "status", 500) < 500:
                        raise
                    time.sleep(2 ** (attempt + 1))
            start = end + 1
            say(f"  uploaded {100 * start // size}%")
    return json.loads(answer)


def set_thumbnail(video_id, image):
    kind = "image/png" if str(image).endswith("png") else "image/jpeg"
    spend("units", 50)
    return http("POST", f"{UPLOAD_API}/thumbnails/set?videoId={video_id}",
                {"Authorization": f"Bearer {access_token()}", "Content-Type": kind}, Path(image).read_bytes())


def add_to_playlist(playlist_id, video_id):
    spend("units", 50)
    return http("POST", f"{DATA_API}/playlistItems?part=snippet", {"Authorization": f"Bearer {access_token()}"},
                {"snippet": {"playlistId": playlist_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}}})


def playlists():
    items = get("playlists", {"part": "snippet,contentDetails", "mine": "true", "maxResults": 50}, token=access_token())
    return [{"id": p["id"], "title": p["snippet"]["title"], "videos": p["contentDetails"]["itemCount"]} for p in items["items"]]


# ---------- analytics ----------
def report(metrics, dimensions=None, start=None, end=None, filters=None, sort=None, limit=None):
    end = end or now().strftime("%Y-%m-%d")
    start = start or (now() - dt.timedelta(days=90)).strftime("%Y-%m-%d")
    query = {"ids": "channel==MINE", "startDate": start, "endDate": end, "metrics": metrics,
             "dimensions": dimensions, "filters": filters, "sort": sort, "maxResults": limit}
    data = http("GET", ANALYTICS_API + "?" + urllib.parse.urlencode({k: v for k, v in query.items() if v}),
                {"Authorization": f"Bearer {access_token()}"})
    names = [c["name"] for c in data.get("columnHeaders", [])]
    return [dict(zip(names, row)) for row in data.get("rows", [])]
