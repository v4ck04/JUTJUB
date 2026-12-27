"""Paths, config, HTTP and small helpers shared by every command."""
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(os.environ.get("YTM_ROOT") or Path(__file__).resolve().parent.parent)
DATA, PACKAGES, CHANNEL = ROOT / "data", ROOT / "packages", ROOT / "channel"
SECRETS, FONTS, REPORTS = ROOT / "secrets", ROOT / "assets" / "fonts", ROOT / "reports"


class YtmError(Exception):
    """An expected failure with a message the user can act on."""


class HttpError(YtmError):
    def __init__(self, status, message):
        super().__init__(f"HTTP {status}: {message}")
        self.status = status


def read_json(path, default=None):
    path = Path(path)
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def config():
    value = read_json(CHANNEL / "config.json")
    if value is None:
        raise YtmError(f"Missing {CHANNEL / 'config.json'}")
    return value


def blocked_channels():
    return config().get("blocked_channel_ids") or {}


def now():
    return dt.datetime.now(dt.timezone.utc)


def parse_time(text):
    value = dt.datetime.fromisoformat(str(text).strip().replace("Z", "+00:00"))
    return value if value.tzinfo else value.replace(tzinfo=dt.timezone.utc)


def today():
    return now().strftime("%Y-%m-%d")


def http(method, url, headers=None, data=None, timeout=90, want="json"):
    if isinstance(data, (dict, list)):
        data = json.dumps(data).encode()
        headers = {"Content-Type": "application/json", **(headers or {})}
    request = urllib.request.Request(url, method=method, data=data, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read()
            if want == "response":
                return response.status, dict(response.headers), body
            return json.loads(body or b"{}") if want == "json" else body
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", "replace")
        if want == "response" and error.code == 308:  # resumable upload: keep sending
            return error.code, dict(error.headers), body
        raise HttpError(error.code, _error_text(body)) from None
    except urllib.error.URLError as error:
        raise YtmError(f"Network problem reaching {url.split('?')[0]}: {error.reason}") from None


def _error_text(body):
    try:
        value = json.loads(body)
        detail = value.get("error") or value.get("detail") or value
        if isinstance(detail, dict):
            return str(detail.get("message") or detail)[:400]
        return str(detail)[:400]
    except ValueError:
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body))[:300]


def median(values):
    values = sorted(v for v in values if v is not None)
    if not values:
        return None
    middle = len(values) // 2
    return values[middle] if len(values) % 2 else (values[middle - 1] + values[middle]) / 2


def human(number):
    if number is None:
        return "-"
    for limit, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(number) >= limit:
            return f"{number / limit:.1f}".rstrip("0").rstrip(".") + suffix
    return f"{number:.0f}" if float(number).is_integer() or number >= 10 else f"{number:.1f}"


def parse_number(text):
    match = re.match(r"\s*([\d.,]+)\s*([KMB]?)", str(text), re.I)
    if not match:
        return None
    return float(match[1].replace(",", "")) * {"": 1, "K": 1e3, "M": 1e6, "B": 1e9}[match[2].upper()]


def trigrams(text):
    text = " " + re.sub(r"[^a-z0-9]+", " ", text.lower()).strip() + " "
    return {text[i:i + 3] for i in range(len(text) - 2)}


def similarity(a, b):
    a, b = trigrams(a), trigrams(b)
    return len(a & b) / len(a | b) if a and b else 0.0


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "untitled"


def table(headers, rows):
    def cell(value):
        return str(value if value is not None else "-").replace("|", "\\|").replace("\n", " ")
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    return "\n".join(lines + ["| " + " | ".join(cell(c) for c in row) + " |" for row in rows])


def say(*parts):
    print(*parts, file=sys.stdout, flush=True)
