#!/usr/bin/env python3
"""PreToolUse gate. Anything that publishes, edits or deletes on a real account needs a person's click,
in every permission mode, and nothing may reach a blocked channel. Unknown errors ask instead of allowing."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Matched on the end of the tool name, because connector prefixes differ between machines.
PUBLIC = re.compile(r"""(?:^|__)(?:
    create_post|update_post|delete_post|delete_media|prune_media_reference
  | company_(?:create|update|delete|schedule|unschedule|reschedule|recover)_post | company_request_post_approval
  | linkedin_create_(?:comment|reaction|reshare)|linkedin_delete_(?:comment|reaction)
  | vidiq_(?:update_video|update_video_thumbnail|social_post_publish|reply_to_comment|youtube_comment_remove|link_publish|update_competitors)
  | execute_action|upload_files|create_destination_task
  | orshot_(?:publish_social_post|publish_social_draft|update_social_post|discard_social_post|reply_social_comment|moderate_social_comment|send_social_message)
  | (?:youtube_)?(?:upload|update|delete|set|insert|schedule|publish)_(?:video|videos|thumbnail|playlist|playlist_item|comment|caption|captions|channel)\w*
)$""", re.X | re.I)
COMMAND = re.compile(r"\bytm(?:/__main__\.py)?[\"']?\s+(approve|publish|handoff)\b|ytm\.publish|ytm\s+import\s+.*\b(?:publish|api)\b|"
                     r"\b(?:upload_video|set_thumbnail|add_to_playlist)\s*\(|(?:videos|thumbnails|playlistItems)\b.*(?:-X|--request)\s*(?:POST|PUT|DELETE)|"
                     r"(?:-X|--request)\s*(?:POST|PUT|DELETE).*googleapis\.com/(?:upload/)?youtube", re.I | re.S)
SECRET = re.compile(r"secrets/(?:token|client)[\w.-]*\.json", re.I)


# The body of "cat > file <<'X'" is text being written, not a command. Bodies fed to any other program are still checked.
WRITTEN_TEXT = re.compile(r"(\b(?:cat|tee)\b[^\n|;&]*<<-?\s*(['\"])(\w+)\2[^\n|]*\n).*?\n\3(?=\n|$)", re.S)


def decide(event):
    tool, payload = event.get("tool_name", ""), event.get("tool_input") or {}
    text = json.dumps(payload)
    if tool in ("Read", "Edit", "Write", "NotebookEdit"):
        if SECRET.search(str(payload.get("file_path", ""))):
            return "deny", "Credential files are never opened or changed by Claude."
        return None
    acts = bool(PUBLIC.search(tool))
    if tool == "Bash":
        command = WRITTEN_TEXT.sub(r"\1", payload.get("command", ""))
        if SECRET.search(command) and re.search(r"\b(?:cat|less|head|tail|cp|curl|base64|xxd|open|print|read_text)\b", command):
            return "deny", "Credential files are never printed or copied."
        acts = bool(COMMAND.search(command))
    if not acts:
        return None
    blocked = json.loads((ROOT / "channel" / "config.json").read_text(encoding="utf-8")).get("blocked_channel_ids") or {}
    for channel, name in blocked.items():
        if channel in text:
            return "deny", f"Refused: this targets {name}."
    what = "This command approves or publishes a video." if tool == "Bash" else f"{tool.split('__')[-1]} changes something on a real account."
    return "ask", f"{what} Check the channel, title, visibility and time before you allow it."


def main():
    try:
        decision = decide(json.load(sys.stdin))
    except Exception as error:  # a broken gate must not become an open gate
        decision = ("ask", f"The publishing guard could not check this call ({type(error).__name__}). Look carefully before allowing it.")
    if decision:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision[0], "permissionDecisionReason": decision[1]}}))


if __name__ == "__main__":
    main()
