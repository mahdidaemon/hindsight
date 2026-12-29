"""Each harness reader on a synthetic store of its real shape, then through mine and recall."""
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = "2026-09-01T10:00:0{}.000Z"


def lines(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write("".join(json.dumps(r) + "\n" for r in rows))


def codex_store(home, source="cli"):
    def item(kind, **more):
        return {"type": "event_msg", "timestamp": T.format(1),
                "payload": {"type": "item_completed", "item": {"type": kind, **more}}}
    lines(os.path.join(home, ".codex/sessions/2026/09/01/rollout-a.jsonl"), [
        {"type": "session_meta", "timestamp": T.format(0),
         "payload": {"cwd": "/tmp/demo", "source": source, "thread_source": "user"}},
        {"type": "response_item", "timestamp": T.format(0),
         "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "injected"}]}},
        item("UserMessage", content=[{"type": "text", "text": "rename the zebra module"}]),
        item("CommandExecution", command=["bash", "-lc", "ls"], parsed_cmd=[{"cmd": "ls"}]),
        item("AgentMessage", content=[{"type": "Text", "text": "zebra renamed"}])])


def pi_store(home):
    def message(**m):
        return {"type": "message", "timestamp": T.format(2), "message": m}
    lines(os.path.join(home, ".pi/agent/sessions/--tmp-demo--/1_b.jsonl"), [
        {"type": "session", "timestamp": T.format(0), "cwd": "/tmp/demo"},
        message(role="system", content="you are an agent"),
        message(role="user", content=[{"type": "text", "text": "paint the giraffe"}]),
        message(role="assistant", stopReason="aborted", content=[
            {"type": "text", "text": "painting"}, {"type": "toolCall", "name": "bash", "arguments": {"command": "ls"}}])])


def opencode_store(home):
    folder = os.path.join(home, ".local/share/opencode")
    os.makedirs(folder)
    db = sqlite3.connect(os.path.join(folder, "opencode.db"))
    db.executescript("""
        create table session_v2 (id text, parent_id text, directory text, title text, time_updated integer);
        create table session_message (id text, session_id text, type text, seq integer, time_created integer, data text);
        create table session_part (message_id text, session_id text, ordinal integer, data text);
    """)
    db.executemany("insert into session_v2 values (?,?,?,?,?)",
                   [("s1", None, "/tmp/demo", "Otter", 1), ("child", "s1", "/tmp/demo", "sub", 1)])
    rows = [("m1", "s1", "user", 1, {"text": "feed the otter"}), ("m2", "s1", "synthetic", 2, {"text": "injected"}),
            ("m3", "s1", "assistant", 3, {}), ("m4", "child", "user", 1, {"text": "subagent brief"})]
    db.executemany("insert into session_message values (?,?,?,?,1756720800000,?)",
                   [(a, b, c, d, json.dumps(e)) for a, b, c, d, e in rows])
    db.execute("insert into session_part values ('m3','s1',0,?)", (json.dumps({"type": "text", "text": "otter fed"}),))
    db.commit()
    db.close()


def agy_store(home):
    base = os.path.join(home, ".gemini", "antigravity-cli")
    os.makedirs(base, exist_ok=True)
    db = sqlite3.connect(os.path.join(base, "conversation_summaries.db"))
    db.executescript("""
        create table conversation_summaries (
            conversation_id text primary key, title text, workspace_uris text,
            parent_conversation_id text, spawner_conversation_id text,
            nesting_depth integer, non_top_level integer
        );
    """)
    db.executemany("insert into conversation_summaries values (?,?,?,?,?,?,?)", [
        ("a1", "Lemur fix", '["file:///tmp/demo"]', "", "", 0, 0),
        ("sub1", "", '["file:///tmp/demo"]', "a1", "a1", 1, 1),
        ("headless1", "", '["file:///tmp/demo"]', "", "", 0, 1),
    ])
    db.commit()
    db.close()
    lines(os.path.join(base, "brain/a1/.system_generated/logs/transcript.jsonl"), [
        {"type": "SYSTEM_MESSAGE", "source": "SYSTEM_SDK", "created_at": T.format(0), "content": "injected hook"},
        {"type": "USER_INPUT", "source": "USER_EXPLICIT", "created_at": T.format(1),
         "content": "<USER_REQUEST>\ndebug the lemur cache\n</USER_REQUEST>\n<ADDITIONAL_METADATA>\nnow\n</ADDITIONAL_METADATA>"},
        {"type": "PLANNER_RESPONSE", "source": "MODEL", "created_at": T.format(2),
         "thinking": "internal thoughts ignored", "content": "lemur cache fixed",
         "tool_calls": [{"name": "run_command", "args": {"CommandLine": '"git status"'}}]},
        {"type": "CHECKPOINT", "source": "SYSTEM", "created_at": T.format(3), "content": "compaction summary"},
    ])
    lines(os.path.join(base, "brain/sub1/.system_generated/logs/transcript.jsonl"), [
        {"type": "USER_INPUT", "source": "USER_EXPLICIT", "created_at": T.format(1), "content": "subagent prompt"},
    ])
    lines(os.path.join(base, "brain/headless1/.system_generated/logs/transcript.jsonl"), [
        {"type": "USER_INPUT", "source": "USER_EXPLICIT", "created_at": T.format(1), "content": "headless prompt"},
    ])


class Readers(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = self.tmp.name
        self.env = {"PATH": os.environ["PATH"], "HOME": self.home, "HINDSIGHT_DATA": os.path.join(self.home, "data")}

    def run_py(self, script, *args, **env):
        done = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", script), *args], capture_output=True,
                              text=True, env={**self.env, **env}, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def corpus(self):
        found = {}
        for folder, _, names in os.walk(os.path.join(self.home, "data", "corpus")):
            for name in names:
                with open(os.path.join(folder, name)) as f:
                    found[name] = json.load(f)
        return found

    def test_only_claude_code_is_read_by_default(self):
        codex_store(self.home)
        pi_store(self.home)
        self.run_py("mine.py", "mine")
        self.assertEqual(self.corpus(), {})

    def test_the_three_other_harnesses(self):
        codex_store(self.home)
        pi_store(self.home)
        opencode_store(self.home)
        agy_store(self.home)
        out = self.run_py("mine.py", "mine", HINDSIGHT_SOURCES="agy,codex,opencode,pi")
        self.assertIn("4 session(s)", out)
        found = self.corpus()
        said = {name.split("-")[0]: [e[1] for e in s["events"] if e[0] in "UAX"] for name, s in found.items()}
        self.assertEqual(said, {"agy": ["debug the lemur cache", "lemur cache fixed"],
                                "codex": ["rename the zebra module", "zebra renamed"],
                                "opencode": ["feed the otter", "otter fed"],
                                "pi": ["paint the giraffe", "interrupted", "painting"]})
        self.assertEqual(found["agy-a1.json"]["title"], "Lemur fix")
        self.assertNotIn("agy-sub1.json", found)
        self.assertNotIn("agy-headless1.json", found)
        self.assertTrue(all(s["project"] == "/tmp/demo" for s in found.values()))
        self.assertIn("0 session(s)", self.run_py("mine.py", "mine", HINDSIGHT_SOURCES="agy,codex,opencode,pi"))
        hit = self.run_py("recall.py", "zebra module", HINDSIGHT_SOURCES="agy,codex,opencode,pi")
        self.assertIn("Codex: zebra renamed", hit)
        agy_hit = self.run_py("recall.py", "lemur cache", HINDSIGHT_SOURCES="agy")
        self.assertIn("Antigravity: lemur cache fixed", agy_hit)
        self.assertNotIn("internal thoughts ignored", agy_hit)

    def test_agent_dir_memories_and_rules_are_indexed_and_deduplicated(self):
        agent = os.path.join(self.home, ".agent")
        os.makedirs(os.path.join(agent, "memory"), exist_ok=True)
        os.makedirs(os.path.join(agent, "rules"), exist_ok=True)
        mem_txt = "---\nname: quokka-fact\n---\nThe quokka server listens on port 9443.\n"
        with open(os.path.join(agent, "memory", "quokka.md"), "w") as f:
            f.write(mem_txt)
        with open(os.path.join(agent, "AGENTS.md"), "w") as f:
            f.write("# Global\nAlways use narwhal deploy script.\n")
        # Duplicate in ~/.claude to verify deduplication
        cmem = os.path.join(self.home, ".claude", "projects", "-tmp-demo", "memory")
        os.makedirs(cmem, exist_ok=True)
        with open(os.path.join(cmem, "quokka.md"), "w") as f:
            f.write(mem_txt)
        with open(os.path.join(self.home, ".claude", "CLAUDE.md"), "w") as f:
            f.write("# Global\nAlways use narwhal deploy script.\n")
        hit_mem = self.run_py("recall.py", "quokka port 9443", "--type", "memory", HINDSIGHT_SOURCES="agy,claude")
        self.assertIn("mem:~/.agent/memory/quokka.md", hit_mem)
        self.assertNotIn("2. ", hit_mem)
        self.assertNotIn(".claude", hit_mem)
        hit_rule = self.run_py("recall.py", "narwhal deploy", "--type", "rule", HINDSIGHT_SOURCES="agy,claude")
        self.assertIn("~/.agent/AGENTS.md", hit_rule)
        self.assertNotIn("2. ", hit_rule)
        self.assertNotIn("CLAUDE.md", hit_rule)

    @unittest.skipIf(sys.version_info < (3, 11), "config.toml needs tomllib")
    def test_agy_dir_from_config_toml_and_claude_rules_skipped_when_disabled(self):
        custom = os.path.join(self.home, "custom-agy")
        os.makedirs(custom, exist_ok=True)
        lines(os.path.join(custom, "brain/c1/.system_generated/logs/transcript.jsonl"), [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "created_at": T.format(1), "content": "fix capybara worker"},
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "created_at": T.format(2), "content": "capybara worker fixed"},
        ])
        os.makedirs(os.path.join(self.home, ".claude"), exist_ok=True)
        with open(os.path.join(self.home, ".claude", "CLAUDE.md"), "w") as f:
            f.write("# SecretRule\nUse platypus only when claude enabled.\n")
        cfg = os.path.join(self.home, "cfg")
        os.makedirs(cfg, exist_ok=True)
        with open(os.path.join(cfg, "config.toml"), "w") as f:
            f.write('sources = ["agy"]\nagy_dir = "~/custom-agy"\n')
        out = self.run_py("mine.py", "mine", HINDSIGHT_HOME=cfg)
        self.assertIn("1 session(s)", out)
        hit = self.run_py("recall.py", "capybara worker", HINDSIGHT_HOME=cfg)
        self.assertIn("Antigravity: capybara worker fixed", hit)
        no_claude = self.run_py("recall.py", "platypus", "--type", "rule", HINDSIGHT_HOME=cfg)
        self.assertNotIn("CLAUDE.md", no_claude)

    def test_the_id_recall_prints_opens_that_session(self):
        pi_store(self.home)
        opencode_store(self.home)
        sources = {"HINDSIGHT_SOURCES": "opencode,pi"}
        self.run_py("mine.py", "mine", **sources)
        hit = self.run_py("recall.py", "giraffe", **sources)
        sid = re.search(r"\(msg, \w[\w.-]*/(\S+) #", hit)[1]
        self.assertIn("paint the giraffe", self.run_py("recall.py", "--session", sid, **sources))

    @unittest.skipIf(sys.version_info < (3, 11), "config.toml needs tomllib")
    def test_data_dir_from_config_toml_expands_the_home(self):
        pi_store(self.home)
        folder = os.path.join(self.home, "instance")
        os.makedirs(folder)
        with open(os.path.join(folder, "config.toml"), "w") as f:
            f.write('sources = ["pi"]\ndata_dir = "~/private"\n')
        del self.env["HINDSIGHT_DATA"]
        self.run_py("mine.py", "mine", HINDSIGHT_HOME=folder)
        self.assertTrue(os.path.isdir(os.path.join(self.home, "private", "corpus")))

    def test_scripted_codex_runs_are_left_out(self):
        codex_store(self.home, source="exec")
        self.run_py("mine.py", "mine", HINDSIGHT_SOURCES="codex")
        self.assertEqual(self.corpus(), {})

    @unittest.skipIf(sys.version_info < (3, 11), "config.toml needs tomllib")
    def test_sources_from_config_toml_and_the_old_config_folder(self):
        pi_store(self.home)
        folder = os.path.join(self.home, "instance")
        os.makedirs(folder)
        with open(os.path.join(folder, "config.toml"), "w") as f:
            f.write('sources = ["pi"]\n')
        for variables in ({"HINDSIGHT_HOME": folder}, {"HINDSIGHT_CONFIG": folder},
                          {"HINDSIGHT_CONFIG": os.path.join(folder, "config.toml"), "HINDSIGHT_DATA": folder + "/d"}):
            self.assertIn("1 session(s)", self.run_py("mine.py", "mine", **variables))
            self.env["HINDSIGHT_DATA"] += "-next"


if __name__ == "__main__":
    unittest.main()
