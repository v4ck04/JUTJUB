"""Command line: python3 -m ytm <command>. Exit code 1 means the message says what to fix."""
import argparse
import json
import os
import sys

from .core import YtmError, read_json, say, table


def _status():
    from . import api, audio, ideas, publish, radar, studio
    from .core import DATA, PACKAGES, SECRETS, blocked_channels, config
    settings, quota = config(), read_json(DATA / "quota.json", {})
    say(f"Channel: {settings['channel_name'] or settings['status']} ({settings['channel_id'] or 'no channel_id yet'})")
    say(f"Never touched: {', '.join(blocked_channels().values()) or 'none'}")
    snapshots = sorted(p.stem for p in radar.SNAPSHOTS.glob("*.json"))
    say(f"Niche radar: {snapshots[-1] if snapshots else 'never run'} | New ideas: {len(ideas.ranked('new'))} | Uploaded: {len(read_json(publish.LEDGER, []))}")
    for path in sorted(PACKAGES.glob("*/script.json")):
        qa = read_json(path.parent / "qa.json")
        stage = ("uploaded" if publish.already(path.parent.name) else "approved" if (path.parent / "approval.json").exists() else
                 "planned" if (path.parent / "publish.json").exists() else "checked" if qa and qa["passed"] else "in progress")
        say(f"  {path.parent.name}: {stage}")
    say(f"YouTube API key: {'set in environment' if os.environ.get('YOUTUBE_API_KEY') else 'not in environment (a proxy secret would not show here; test with `ytm key`)'}")
    say(f"Channel sign-in: {'yes' if (SECRETS / 'token.json').exists() else 'no'} | Quota used today: {list(quota.values())[0] if quota else 'none'}")
    try:
        left = audio.balance()
        say(f"ElevenLabs: {left['plan']}, {left['left']:,} credits left")
    except YtmError as error:
        say(f"ElevenLabs: not reachable ({error})")


def build():
    parser = argparse.ArgumentParser(prog="ytm", description="YouTube manager toolkit")
    sub = parser.add_subparsers(dest="command", required=True, metavar="command")
    def add(name, help_text, *arguments):
        command = sub.add_parser(name, help=help_text)
        for flags, options in arguments:
            command.add_argument(*flags.split(), **options)
    slug = ("slug", {})
    add("status", "what exists and what is connected")
    add("key", "test the YouTube Data API key (uses 1 quota unit)")
    add("login", "sign in to the channel with a code on your phone")
    add("playlists", "list the signed-in channel's playlists")
    add("radar", "niche research", ("action", {"choices": ["scan", "import", "report"]}), ("niche", {"nargs": "?"}), ("file", {"nargs": "?"}),
        ("--drop", {"nargs": "*", "default": [], "help": "off-topic video ids to leave out"}), ("--days", {"type": int, "default": 45}))
    add("rivals", "competitor tracking", ("action", {"choices": ["add", "pull", "report"]}), ("channel_id", {"nargs": "?"}), ("--note", {"default": ""}))
    add("ideas", "idea bank", ("action", {"choices": ["add", "list", "pick", "mark", "report"]}), ("target", {"nargs": "?"}), ("value", {"nargs": "?"}),
        ("-n", {"type": int, "default": 10}))
    add("new", "start a video package", ("title", {}), ("--idea", {}))
    add("lint", "check the script", slug)
    add("prompts", "write the visual prompt sheet", slug)
    add("audio", "make voice, music and effects", slug)
    add("render", "render the video", slug, ("--draft", {"action": "store_true", "help": "storyboard cards where pictures are missing"}))
    add("sheet", "contact sheet of the rendered video", slug)
    add("qa", "technical checks on the finished video", slug)
    add("review", "write PACKAGE.md for approval", slug)
    add("plan", "prepare the exact upload, nothing goes online", slug, ("--visibility", {"default": "private", "choices": ["private", "unlisted", "public"]}),
        ("--at", {"help": "'2027-01-05 17:00' in the audience time zone"}), ("--playlist", {}))
    add("approve", "record the owner's yes for one exact plan", slug, ("fingerprint", {}))
    add("publish", "upload an approved package", slug)
    add("handoff", "approved upload fields for a connector", slug)
    add("record", "log an upload made through a connector", slug, ("video_id", {}))
    add("learn", "channel analytics", ("action", {"choices": ["import", "report", "retention", "next"]}), ("target", {"nargs": "?"}), ("file", {"nargs": "?"}))
    return parser


def main(argv=None):
    a = build().parse_args(argv)
    c = a.command
    if c == "status":
        _status()
    elif c == "key":
        from . import api
        api.get("videos", {"part": "id", "id": "jNQXAC9IVRw"})
        say("The YouTube Data API key works.")
    elif c == "login":
        from . import api
        channel = api.login()
        say(f"Signed in to {channel['title']} ({channel['id']}). Put this id in channel/config.json if it is the new channel.")
    elif c == "playlists":
        from . import api
        say(table(["Id", "Title", "Videos"], [[p["id"], p["title"], p["videos"]] for p in api.playlists()]))
    elif c == "radar":
        from . import radar
        if a.action == "scan":
            radar.scan([a.niche] if a.niche else None, a.days)
        if a.action == "import":
            entry = radar.import_file(a.niche, a.file, a.drop)
            say(f"{a.niche}: score {entry['score']} from {entry['videos']} videos ({entry['confidence']})")
        else:
            say(radar.report())
    elif c == "rivals":
        from . import rivals
        if a.action == "add":
            say(f"Tracking {rivals.add(a.channel_id, note=a.note)}")
        elif a.action == "pull":
            say(f"Updated {len(rivals.pull())} channels")
        else:
            say(rivals.report())
    elif c == "ideas":
        from . import ideas
        if a.action == "add":
            added, refused = ideas.add(a.target)
            say(f"Added {len(added)}, refused {len(refused)}")
            for title, why in refused:
                say(f"  {title}: {'; '.join(why)}")
        elif a.action == "mark":
            say(f"{ideas.mark(a.target, a.value)['title']}: {a.value}")
        elif a.action == "report":
            say(ideas.report())
        else:
            rows = ideas.pick(a.n) if a.action == "pick" else ideas.ranked("new", a.n)
            say(table(["Score", "Title", "Hook", "Format", "Id"], [[i["total"], i["title"], i["hook"], i["format"], i["id"]] for i in rows]))
    elif c == "new":
        from . import ideas, studio
        made = studio.new(a.title, a.idea)
        if a.idea:
            ideas.mark(a.idea, "picked")
        say(f"packages/{made}/script.json")
    elif c in ("lint", "prompts", "review"):
        from . import studio
        if c == "lint":
            errors, warnings, facts = studio.lint(a.slug)
            say(json.dumps(facts))
            for line in [f"ERROR {e}" for e in errors] + [f"warning {w}" for w in warnings] or ["Script passes."]:
                say(line)
            return 1 if errors else 0
        say(studio.prompts(a.slug) if c == "prompts" else studio.review(a.slug))
    elif c == "audio":
        from . import audio
        audio.make(a.slug)
    elif c == "render":
        from . import render
        render.build(a.slug, a.draft)
    elif c == "sheet":
        from . import render
        say(render.sheet(a.slug))
    elif c == "qa":
        from . import qa
        result = qa.check(a.slug)
        for check in result["checks"]:
            say(f"{'ok  ' if check['ok'] else 'FAIL'} {check['name']}: {check['detail']}")
        for warning in result["warnings"]:
            say(f"warning {warning}")
        return 0 if result["passed"] else 1
    elif c in ("plan", "approve", "publish", "handoff", "record"):
        from . import publish
        if c == "plan":
            say(publish.summary(publish.plan(a.slug, a.visibility, a.at, a.playlist)))
            say("\nNothing is online. Show this to the owner and wait for a clear yes.")
        elif c == "approve":
            say("Approved:\n" + publish.summary(publish.approve(a.slug, a.fingerprint)))
        elif c == "publish":
            say(f"Uploaded: https://youtube.com/shorts/{publish.publish(a.slug)}")
        elif c == "handoff":
            say(json.dumps(publish.handoff(a.slug), indent=2, ensure_ascii=False))
        else:
            publish.record(a.slug, a.video_id)
            say("Recorded.")
    elif c == "learn":
        from . import learn
        if a.action == "import":
            count, origin = learn.ingest(a.target)
            say(f"Imported {count} videos from {origin}")
        elif a.action == "report":
            say(learn.report())
        elif a.action == "retention":
            say(learn.retention(a.target, a.file))
        else:
            rows, proven = learn.next_up()
            say(table(["Score", "Title", "Hook", "Format"], [[i["adjusted"], i["title"], i["hook"], i["format"]] for i in rows]))
            say("Adjusted by this channel's own results." if proven else "No channel results yet, so this is the idea score alone.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:  # output was cut short, for example by `| head`
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    except YtmError as error:
        print(f"Stopped: {error}", file=sys.stderr)
        sys.exit(1)
