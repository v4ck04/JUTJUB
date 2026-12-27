#!/usr/bin/env python3
"""PostToolUse: keep every paid vidIQ research result in data/raw/vidiq, so credits are never spent twice on one answer."""
import datetime
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def text_of(value):
    if isinstance(value, str):
        try:
            inner = json.loads(value)
        except ValueError:
            return value
        return text_of(inner) if isinstance(inner, (dict, list)) else value
    if isinstance(value, list):
        return "\n".join(filter(None, map(text_of, value)))
    if isinstance(value, dict):
        for key in ("text", "content", "result"):
            if key in value:
                return text_of(value[key])
        return json.dumps(value, ensure_ascii=False)
    return ""


def main():
    try:
        event = json.load(sys.stdin)
        text = text_of(event.get("tool_response"))
        if len(text) < 200:
            return
        query = event.get("tool_input", {})
        label = str(query.get("keyword") or query.get("query") or query.get("category") or "all")
        name = f"{datetime.date.today()}-{event['tool_name'].split('vidiq_')[-1]}-{re.sub(r'[^a-z0-9]+', '-', label.lower()).strip('-')[:50]}.txt"
        folder = ROOT / "data" / "raw" / "vidiq"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text, encoding="utf-8")
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": f"Saved to data/raw/vidiq/{name}"}}))
    except Exception:
        return  # saving is a convenience and must never break research


if __name__ == "__main__":
    main()
