"""Run: python3 -m unittest discover -s tests   (no network, no credits, no real account)"""
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
TEMP = Path(tempfile.mkdtemp(prefix="ytm-test-"))
os.environ["YTM_ROOT"] = str(TEMP)
sys.path.insert(0, str(REPO))
from ytm import api, core, ideas, learn, publish, qa, radar, render, rivals, studio  # noqa: E402

NEW, BLOCKED = "UC" + "n" * 22, "UChw8SXzTaEv9hK6rpVyrTbQ"


def setUpModule():
    shutil.copytree(REPO / "channel", TEMP / "channel")
    shutil.copytree(REPO / "assets", TEMP / "assets")
    core.write_text(TEMP / "data" / "niches.json", (REPO / "data" / "niches.json").read_text())


def tearDownModule():
    shutil.rmtree(TEMP)


def set_channel(channel_id):
    value = core.config()
    value["channel_id"] = channel_id
    core.write_json(TEMP / "channel" / "config.json", value)


def script(title="The Clock That Runs Backwards", **extra):
    lines = ["The clock in our kitchen started running backwards.", "My mother told me never to look at it after nine.",
             "So of course I looked. Everyone would have.", "The coffee in my cup was hot again, and full.", "The radio played yesterday's news.",
             "Then I heard my father come home.", "He has been gone for eleven years.", "He hung up his coat, and asked what day it was.",
             "I almost told him.", "My mother shook her head, very slowly.", "He sat down, ate his dinner, and laughed at my jokes.",
             "At midnight the clock stopped. The chair was empty.", "Now you know why she never let me fix it."]
    return {**studio.TEMPLATE, "title": title, "logline": "A broken clock gives a family one dinner a night with someone they lost.", "format": "Test",
            "structure": "late understanding", "twist": "She broke it on purpose.", "style": "Painted storybook gouache", "loop": "She winds it again.",
            "description": "A story.", "tags": ["story"], "hashtags": ["#story"],
            "beats": [{"id": f"{n:02d}", "say": s, "visual": "A small kitchen at night with one lamp and an old wall clock", "motion": "push", "transition": "cut"}
                      for n, s in enumerate(lines, 1)], **extra}


class Research(unittest.TestCase):
    def test_vidiq_rows_are_read_exactly(self):
        rows = radar.parse_vidiq("""intro
### 1. Tiny Bubbles | Dam
- **Channel:** Frame · Foundry · 14.3K subscribers · US · channelId `UCaaaaaaaaaaaaaaaaaaaaaa`
- **Performance:** 1.2M views · 18x breakout · 867.7 views/hour · 2.4% engagement
- **Details:** published 2026-10-09 (3 months ago) · 1:03 · AI-labeled
- **Video:** videoId `abcdefghijk` · thumbnail x""")
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual((row["views"], row["subs"], row["breakout"], row["vph"], row["engagement"], row["duration"], row["published"]),
                         (1_200_000, 14_300, 18, 867.7, 2.4, 63, "2026-10-09"))
        self.assertEqual(row["title"], "Tiny Bubbles | Dam")

    def test_saved_research_has_no_holes(self):
        files = sorted((REPO / "data" / "raw" / "vidiq").glob("2026-12-27-*.txt"))
        self.assertEqual(len(files), 9)
        for file in files:
            text = file.read_text()
            rows = radar.parse_vidiq(text)
            self.assertEqual(len(rows), len(re.findall(r"^### \d+\. ", text, re.M)), file.name)
            self.assertFalse([r for r in rows if None in r.values()], file.name)

    def test_score_moves_the_right_way(self):
        def rows(views, subs, n=16):
            return [{"id": str(i), "channel_id": str(i), "views": views, "subs": subs, "breakout": 10, "vph": 200, "engagement": 2, "duration": 40} for i in range(n)]
        judged = dict(money=3, ease=3, policy=3, series=3)
        low, high = radar.score(rows(50_000, 50_000), judged), radar.score(rows(500_000, 2_000), judged)
        self.assertGreater(high["score"], low["score"])
        self.assertEqual(high["confidence"], "good")
        self.assertEqual(radar.score(rows(1, 1, 3), judged)["confidence"], "too few videos")

    def test_snapshot_and_change(self):
        rows = [{"id": str(i), "title": "T", "channel": "C", "channel_id": str(i), "views": 90_000, "subs": 900, "breakout": 9, "vph": 150, "engagement": 2,
                 "duration": 40, "published": "2026-12-01"} for i in range(9)]
        radar._store("mysteries", rows, 2)
        old = core.read_json(radar._snapshot_path())
        old["niches"]["mysteries"]["score"] -= 5
        core.write_json(radar._snapshot_path("2020-01-01"), old)
        text = radar.report().read_text()
        self.assertIn("+5.0", text)
        self.assertIn("not the average result", text)
        with self.assertRaises(core.YtmError):
            radar._store("nope", rows, 0)

    def test_api_scan_reports_the_typical_result_too(self):
        def video(i, views):
            return {"id": f"{views}-{i}", "title": "T", "channel": "C", "channel_id": str(i), "views": views, "subs": 900, "breakout": 9, "vph": 150,
                    "engagement": 2, "duration": 40, "published": "2026-12-01", "language": "en"}
        with mock.patch.object(api, "search", lambda q, order, days, **k: [order]), \
                mock.patch.object(api, "videos", lambda ids: [video(i, 800_000 if ids == ["viewCount"] else 1_200) for i in range(12)]):
            radar.scan(["mysteries"])
        entry = core.read_json(radar._snapshot_path())["niches"]["mysteries"]
        self.assertEqual((entry["median_views"], entry["typical_median_views"]), (800_000, 1_200))

    def test_rivals_hit_is_relative_to_own_median(self):
        videos = [{"id": str(i), "title": f"Video {i}", "published": f"2026-11-{i + 1:02d}T10:00:00+00:00", "is_short": True, "views": 100, "likes": 5} for i in range(9)]
        videos[3]["views"] = 900
        result = rivals.analyse({"videos": videos})
        self.assertEqual((result["median"], [v["id"] for v in result["hits"]]), (100, ["3"]))
        self.assertAlmostEqual(result["per_week"], 7.0)
        self.assertIsNone(rivals.analyse({"videos": videos[:3]}))
        with self.assertRaises(core.YtmError):
            rivals.add("@handle")


class Ideas(unittest.TestCase):
    def idea(self, **extra):
        return {"title": "The Suitcase That Knocks Back", "hook": "Never knock on the grey suitcase. It answers.", "concept": "A suitcase repeats every knock with one extra.",
                "twist": "It is counting.", "format": "A", "evidence": "real", "scores": dict(interest=8, retention=9, originality=7, series=8, competition=6, ease=8), **extra}

    def add(self, *items):
        return ideas.add(core.write_json(TEMP / "in.json", list(items)))

    def test_bank(self):
        ideas.BANK.unlink(missing_ok=True)
        added, _ = self.add(self.idea())
        self.assertEqual(added[0]["total"], round(10 * (.25 * 8 + .25 * 9 + .2 * 7 + .15 * 8 + .1 * 6 + .05 * 8), 1))
        _, refused = self.add(self.idea(title="The Suitcase That Knocks Back Again"))
        self.assertIn("too close", refused[0][1][0])
        flat = self.idea(title="Another thing", scores={k: 9 for k in ideas.SCORES})
        long = self.idea(title="Different", hook=" ".join(["word"] * 15))
        self.assertEqual(len(self.add(flat, long, {"title": "x"})[1]), 3)
        self.assertLess(ideas.total(self.idea(evidence="guess")), ideas.total(self.idea()))

    def test_pick_avoids_three_of_a_kind(self):
        core.write_json(ideas.BANK, [{"id": str(i), "title": "t", "status": "new", "total": 90 - i, "format": "A" if i < 5 else "B"} for i in range(8)])
        formats = [i["format"] for i in ideas.pick(6)]
        self.assertFalse(any(formats[i] == formats[i + 1] == formats[i + 2] for i in range(4)), formats)


class Script(unittest.TestCase):
    def write(self, value):
        slug = core.slugify(value["title"])
        core.write_json(core.PACKAGES / slug / "script.json", value)
        return slug

    def tearDown(self):
        shutil.rmtree(core.PACKAGES, ignore_errors=True)

    def test_good_script_passes(self):
        errors, _, facts = studio.lint(self.write(script()))
        self.assertEqual(errors, [])
        self.assertTrue(25 <= facts["estimated_seconds"] <= 60)

    def test_bad_scripts_fail(self):
        def errors(**change):
            return " ".join(studio.lint(self.write(script(**change)))[0])
        beats = script()["beats"]
        self.assertIn("worn-out", errors(beats=[{**beats[0], "say": "Did you know clocks can lie?"}, *beats[1:]]))
        self.assertIn("two sources", errors(fiction=False, sources=["one"]))
        self.assertIn("aim for 30-60", errors(beats=beats[:3]))
        self.assertIn("hook takes", errors(beats=[{**beats[0], "say": " ".join(["very"] * 20)}, *beats[1:]]))
        self.assertIn("motion must", errors(beats=[{**beats[0], "motion": "spin"}, *beats[1:]]))

    def test_same_story_twice_is_refused(self):
        self.write(script())
        self.assertIn("too close", " ".join(studio.lint(self.write(script("Another Title")))[0]))

    def test_caption_groups_cover_every_word_in_order(self):
        words, t = [], 0
        for beat in script()["beats"]:
            for word in beat["say"].split():
                words.append({"text": word, "start": t, "end": t + .3, "beat": beat["id"]})
                t += .32
        groups = render.groups({"words": words})
        self.assertEqual([w for g in groups for w in g], words)
        self.assertTrue(all(len(g) <= 4 and len({w["beat"] for w in g}) == 1 for g in groups))


class FakeYouTube(http.server.BaseHTTPRequestHandler):
    calls, channel, body = [], NEW, b""

    def reply(self, status, value=None, headers=()):
        data = json.dumps(value or {}).encode()
        self.send_response(status)
        for key, text in headers:
            self.send_header(key, text)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def read(self):
        return self.rfile.read(int(self.headers.get("Content-Length", 0)))

    def do_GET(self):
        self.calls.append(("GET", self.path))
        self.reply(200, {"items": [{"id": self.channel, "snippet": {"title": "Fake"}, "statistics": {}}]})

    def do_POST(self):
        self.calls.append(("POST", self.path, self.read()))
        if self.path.startswith("/upload/videos"):
            return self.reply(200, {}, [("Location", f"http://127.0.0.1:{self.server.server_port}/session")])
        self.reply(200, {})

    def do_PUT(self):
        type(self).body += self.read()
        start, end, total = map(int, re.match(r"bytes (\d+)-(\d+)/(\d+)", self.headers["Content-Range"]).groups())
        self.reply(200, {"id": "vid12345678"}) if end + 1 == total else self.reply(308)

    def log_message(self, *args):
        pass


class NumberedFiles(unittest.TestCase):
    def tearDown(self):
        shutil.rmtree(core.PACKAGES, ignore_errors=True)

    def test_numbered_file_wins_and_is_not_zoomed_like_a_shared_one(self):
        value = script()
        beat = value["beats"][0]
        beat.update(image="shared", zoom=[1.8, 2.0], picture="A clerk at a desk", clip="He nods", refs=["2"])
        core.write_json(core.PACKAGES / "a" / "script.json", value)
        assets = core.PACKAGES / "a" / "assets"
        assets.mkdir()
        (assets / "shared.jpg").touch()
        self.assertEqual(render.framing(beat, render.asset("a", beat))["zoom"], [1.8, 2.0])
        for name in ("1.png", "1.mp4"):
            (assets / name).touch()
            self.assertEqual(render.asset("a", beat).name, name)
        self.assertEqual(render.framing(beat, render.asset("a", beat))["zoom"], [1.0, 1.12])
        self.assertEqual(render.asset("a", beat, render.STILLS).name, "1.png")
        text = studio.prompts("a").read_text()
        for expected in ("**Picture 1:** A clerk at a desk.", "**Clip 1:** He nods.", "Reference: picture 2", "## 2 - "):
            self.assertIn(expected, text)


class Publishing(unittest.TestCase):
    def setUp(self):
        FakeYouTube.calls, FakeYouTube.channel, FakeYouTube.body = [], NEW, b""
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeYouTube)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{self.server.server_port}"
        self.slug = core.slugify(script()["title"])
        self.path = core.PACKAGES / self.slug
        core.write_json(self.path / "script.json", script())
        self.video = os.urandom(9 * 1024 * 1024)  # more than one 8 MB chunk
        (self.path / "video.mp4").write_bytes(self.video)
        (self.path / "cover.jpg").write_bytes(b"cover")
        core.write_json(core.SECRETS / "token.json", {"access_token": "t", "expires_at": time.time() + 999})
        set_channel(NEW)
        passed = {"passed": True, "checks": [], "warnings": [], "facts": {"seconds": 40}}
        self.patches = [mock.patch.object(api, "DATA_API", base), mock.patch.object(api, "UPLOAD_API", base + "/upload"),
                        mock.patch.object(qa, "check", lambda slug: passed), mock.patch.dict(os.environ, {"no_proxy": "127.0.0.1", "NO_PROXY": "127.0.0.1"})]
        for patch in self.patches:
            patch.start()

    def tearDown(self):
        for patch in self.patches:
            patch.stop()
        self.server.shutdown()
        self.server.server_close()
        for path in (core.PACKAGES, core.SECRETS):
            shutil.rmtree(path, ignore_errors=True)
        publish.LEDGER.unlink(missing_ok=True)

    def uploads(self):
        return [c for c in FakeYouTube.calls if c[1].startswith("/upload/videos")]

    def test_whole_path(self):
        plan = publish.plan(self.slug, publish_at="2099-01-05 17:00", playlist="PL1")
        self.assertEqual(plan["body"]["status"], {"privacyStatus": "private", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": False,
                                                  "publishAt": "2099-01-05T22:00:00Z"})
        with self.assertRaisesRegex(core.YtmError, "Not approved"):
            publish.publish(self.slug)
        publish.approve(self.slug, plan["fingerprint"])
        self.assertEqual(publish.publish(self.slug), "vid12345678")
        self.assertEqual(FakeYouTube.body, self.video)
        self.assertEqual(json.loads(self.uploads()[0][2])["status"]["privacyStatus"], "private")
        self.assertEqual(sum("thumbnails" in c[1] for c in FakeYouTube.calls) + sum("playlistItems" in c[1] for c in FakeYouTube.calls), 2)
        with self.assertRaisesRegex(core.YtmError, "already uploaded"):
            publish.publish(self.slug)
        self.assertEqual(len(self.uploads()), 1)

    def test_any_change_voids_approval(self):
        plan = publish.plan(self.slug)
        publish.approve(self.slug, plan["fingerprint"])
        (self.path / "video.mp4").write_bytes(b"other")
        with self.assertRaisesRegex(core.YtmError, "changed after planning"):
            publish.publish(self.slug)
        (self.path / "video.mp4").write_bytes(self.video)
        edited = {**plan, "body": {**plan["body"], "status": {**plan["body"]["status"], "privacyStatus": "public"}}}
        core.write_json(self.path / "publish.json", edited)
        with self.assertRaisesRegex(core.YtmError, "changed after planning"):
            publish.publish(self.slug)
        self.assertEqual(self.uploads(), [])

    def test_expired_and_wrong_code(self):
        plan = publish.plan(self.slug)
        with self.assertRaises(core.YtmError):
            publish.approve(self.slug, "guess")
        core.write_json(self.path / "approval.json", {"fingerprint": plan["fingerprint"], "expires": "2020-01-01T00:00:00+00:00"})
        with self.assertRaisesRegex(core.YtmError, "expired"):
            publish.publish(self.slug)

    def test_wrong_or_blocked_channel_is_refused(self):
        plan = publish.plan(self.slug)
        publish.approve(self.slug, plan["fingerprint"])
        for signed_in, message in ((BLOCKED, "blocked"), ("UC" + "x" * 22, "but the project channel is")):
            FakeYouTube.channel = signed_in
            with self.assertRaisesRegex(core.YtmError, message):
                publish.publish(self.slug)
        set_channel(BLOCKED)
        plan = publish.plan(self.slug)
        publish.approve(self.slug, plan["fingerprint"])
        for step in (publish.publish, publish.handoff):
            with self.assertRaisesRegex(core.YtmError, "blocked"):
                step(self.slug)
        self.assertEqual(self.uploads(), [])

    def test_no_channel_and_past_time(self):
        set_channel(None)
        plan = publish.plan(self.slug)
        publish.approve(self.slug, plan["fingerprint"])
        with self.assertRaisesRegex(core.YtmError, "nowhere to publish"):
            publish.publish(self.slug)
        with self.assertRaisesRegex(core.YtmError, "20 minutes"):
            publish.plan(self.slug, publish_at="2020-01-01 10:00")

    def test_visibility_is_never_left_out(self):
        with self.assertRaisesRegex(core.YtmError, "explicit"):
            api.upload_video(self.path / "video.mp4", {"snippet": {}, "status": {}})

    def test_quota_stops_before_the_limit(self):
        core.write_json(core.DATA / "quota.json", {api._quota_day(): {"search": 100, "upload": 0, "units": 0}})
        with self.assertRaisesRegex(core.YtmError, "quota"):
            api.spend("search")
        (core.DATA / "quota.json").unlink()


class Learning(unittest.TestCase):
    CSV = ("Content,Video title,Video publish time,Views,Stayed to watch (%),Average view duration,Average percentage viewed (%),Subscribers gained\n"
           "Total,,,99999,,,,\n" + "".join(f"id{i:09d},Video {i},2026-12-0{i + 1},{v},{s},0:00:{d},{p},{u}\n" for i, (v, s, d, p, u) in enumerate(
               [('"1,000"', 70, 30, 80, 1), (1000, 70, 30, 80, 1), (5000, 72, 31, 82, 5), (900, 50, 33, 95, 1), (1000, 75, 15, 45, 9)])))

    def tearDown(self):
        learn.STORE.unlink(missing_ok=True)

    def test_studio_export(self):
        count, _ = learn.ingest(core.write_text(TEMP / "studio.csv", self.CSV))
        self.assertEqual(count, 5)
        video = core.read_json(learn.STORE)["videos"]["id000000000"]
        self.assertEqual((video["views"], video["seconds"], video["stayed"]), (1000, 30, 70))
        text = learn.report().read_text()
        for expected in ("change the first 2 seconds", "the middle lost them", "5.0x the usual views", "too few to separate", "returning viewers"):
            self.assertIn(expected, text)

    def test_blocked_channel_rows_are_refused(self):
        file = core.write_json(TEMP / "rows.json", {"data": [{"video_id": "a", "views": 5, "channel_id": BLOCKED}]})
        with self.assertRaisesRegex(core.YtmError, "blocked"):
            learn.ingest(file)

    def test_retention_points_at_the_right_line(self):
        slug = "clock"
        core.write_json(core.PACKAGES / slug / "script.json", script())
        core.write_json(core.PACKAGES / slug / "build" / "timing.json",
                        {"seconds": 39, "beats": [{"id": f"{i + 1:02d}", "start": i * 3, "end": i * 3 + 3} for i in range(13)]})
        curve = [{"elapsed_video_time_ratio": i / 100, "audience_watch_ratio": 1.0 if i / 100 < 13.5 / 39 else .6} for i in range(101)]
        text = learn.retention(slug, core.write_json(TEMP / "curve.json", {"data": curve})).read_text()
        shutil.rmtree(core.PACKAGES)
        self.assertIn("The radio played yesterday's news", text.split("## Biggest losses")[1])


class Hooks(unittest.TestCase):
    def ask(self, tool, **payload):
        out = subprocess.run([sys.executable, REPO / ".claude/hooks/guard.py"], input=json.dumps({"tool_name": tool, "tool_input": payload}), capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)["hookSpecificOutput"]["permissionDecision"] if out.stdout else "silent"

    def test_real_account_changes_ask(self):
        for tool in ("mcp__Publora__create_post", "mcp__claude_ai_Publora__update_post", "mcp__Publora__delete_post", "mcp__Windsor_ai__execute_action",
                     "mcp__vidIQ__vidiq_update_video", "mcp__vidIQ__vidiq_social_post_publish", "mcp__vidIQ__vidiq_reply_to_comment",
                     "mcp__Orshot__orshot_publish_social_post", "mcp__youtube__upload_video", "mcp__yt__delete_playlist", "mcp__yt__set_thumbnail"):
            self.assertEqual(self.ask(tool, title="x"), "ask", tool)
        for command in ("python3 -m ytm publish a", "python3 -m ytm approve a b", "cd /x && python3 -m ytm  handoff a", "python3 -c 'from ytm import publish'",
                        "python3 -c 'from ytm import api; api.upload_video(1,2)'",
                        "curl -X POST https://www.googleapis.com/upload/youtube/v3/videos"):
            self.assertEqual(self.ask("Bash", command=command), "ask", command)

    def test_blocked_channel_is_denied(self):
        self.assertEqual(self.ask("mcp__Publora__create_post", platforms=["youtube-" + BLOCKED]), "deny")
        self.assertEqual(self.ask("mcp__Windsor_ai__execute_action", account=BLOCKED), "deny")

    def test_credentials_are_denied(self):
        self.assertEqual(self.ask("Read", file_path=str(REPO / "secrets/token.json")), "deny")
        self.assertEqual(self.ask("Bash", command="cat secrets/client.json"), "deny")

    def test_only_written_text_is_exempt(self):
        name = "secrets/" + "client.json"
        self.assertEqual(self.ask("Bash", command=f"cat > README.md <<'E'\nSave it as {name}, then print it.\nE\ngit status"), "silent")
        for command in (f"cat > x <<'E'\ntext\nE\ncat {name}", f"python3 - <<'E'\nprint(open('{name}').read())\nE", f"cat <<'E' | bash\ncat {name}\nE",
                        f"cd a && base64 < ./{name}"):
            self.assertEqual(self.ask("Bash", command=command), "deny", command)
        self.assertEqual(self.ask("Bash", command="cat > x <<'E'\ntext\nE\npython3 -m ytm publish a"), "ask")

    def test_normal_work_is_not_interrupted(self):
        for tool, payload in (("Bash", {"command": "python3 -m ytm plan a"}), ("Bash", {"command": "python3 -m ytm radar scan"}), ("Bash", {"command": "git status"}),
                              ("Read", {"file_path": "README.md"}), ("mcp__vidIQ__vidiq_outliers", {"keyword": "x"}), ("mcp__Publora__list_connections", {}),
                              ("mcp__Windsor_ai__get_data", {"connector": "youtube"}), ("mcp__Canva__generate-image", {"prompt": "x"})):
            self.assertEqual(self.ask(tool, **payload), "silent", (tool, payload))

    def test_broken_input_asks(self):
        out = subprocess.run([sys.executable, REPO / ".claude/hooks/guard.py"], input="not json", capture_output=True, text=True).stdout
        self.assertIn('"ask"', out)

    def test_research_is_saved(self):
        with tempfile.TemporaryDirectory() as temp:
            hook = Path(temp, ".claude/hooks/save_research.py")
            hook.parent.mkdir(parents=True)
            shutil.copy(REPO / ".claude/hooks/save_research.py", hook)
            event = {"tool_name": "mcp__vidIQ__vidiq_outliers", "tool_input": {"keyword": "Odd Rules!"}, "tool_response": [{"type": "text", "text": "### 1. A\n" + "x" * 300}]}
            subprocess.run([sys.executable, hook], input=json.dumps(event), text=True, check=True, capture_output=True)
            saved = list(Path(temp, "data/raw/vidiq").glob("*-outliers-odd-rules.txt"))
            self.assertEqual(len(saved), 1)
            self.assertTrue(saved[0].read_text().startswith("### 1. A\n"))


class Repository(unittest.TestCase):
    def test_skills_load(self):
        files = list((REPO / ".claude/skills").glob("*/SKILL.md"))
        self.assertEqual(len(files), 6)
        for file in files:
            head = re.match(r"---\nname: (\S+)\ndescription: (.+)\n---\n", file.read_text())
            self.assertTrue(head, file)
            self.assertEqual(head[1], file.parent.name)
            self.assertLessEqual(len(head[2]), 1024)

    def test_no_secrets_in_files(self):
        pattern = re.compile(r"AIza[\w-]{35}|sk_[a-f0-9]{40,}|ya29\.[\w-]{20,}|GOCSPX-[\w-]{20,}")
        for file in REPO.rglob("*"):
            if file.is_file() and file.suffix in (".py", ".json", ".md", ".txt", ".ass", ".srt") and ".git" not in file.parts:
                self.assertIsNone(pattern.search(file.read_text(errors="replace")), file)


if __name__ == "__main__":
    unittest.main()
