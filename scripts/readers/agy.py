"""Antigravity CLI (agy): <agy dir>/brain/<id>/.system_generated/logs/transcript.jsonl, where <agy dir> is
$HINDSIGHT_AGY_DIR or ~/.gemini/antigravity-cli.

Checked against agy 1.6.5:
- USER_INPUT with source USER_EXPLICIT: human turn (unwraps <USER_REQUEST> and drops <ADDITIONAL_METADATA>).
- PLANNER_RESPONSE: model reply (`content`, skipping `thinking`) and `tool_calls`.
- SYSTEM_MESSAGE, GENERIC, CHECKPOINT: skipped.
- Optional conversation_summaries.db (read-only): supplies session title, workspace path (`workspace_uris`) and filters
  out subagent / non-top-level runs (`parent_conversation_id`, `spawner_conversation_id`, `nesting_depth`,
  `non_top_level`). Missing DB falls back cleanly to reading brain/*/transcript.jsonl directly.
"""
import glob
import json
import os
import re
import sqlite3
from urllib.parse import unquote, urlparse

from paths import PEERS
from . import common

USER_REQ = re.compile(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", re.S)
META_BLOCK = re.compile(r"<ADDITIONAL_METADATA>.*?</ADDITIONAL_METADATA>", re.S)
CTX_SUMMARY = re.compile(r"^\s*<CONTEXT_SUMMARY>.*</CONTEXT_SUMMARY>\s*$", re.S)


def home():
    return os.path.expanduser(os.environ.get("HINDSIGHT_AGY_DIR") or "~/.gemini/antigravity-cli")


def _clean_user(text):
    if not isinstance(text, str) or not text.strip():
        return ""
    if CTX_SUMMARY.match(text):
        return ""
    m = USER_REQ.search(text)
    if m:
        return m.group(1).strip()
    return META_BLOCK.sub("", text).strip()


def _first_workspace(raw):
    if not raw:
        return ""
    try:
        uris = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        return ""
    if not isinstance(uris, list):
        return ""
    for uri in uris:
        if not isinstance(uri, str):
            continue
        if uri.startswith("file://"):
            return unquote(urlparse(uri).path)
        if os.path.isabs(uri):
            return uri
    return ""


def _summaries(base):
    """Map conversation_id -> (title, cwd, skip) from conversation_summaries.db when present."""
    db_path = os.path.join(base, "conversation_summaries.db")
    if not os.path.isfile(db_path):
        return {}
    out = {}
    try:
        db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
        db.row_factory = sqlite3.Row
    except sqlite3.Error:
        return {}
    try:
        cols = {r[1] for r in db.execute("PRAGMA table_info(conversation_summaries)")}
        if "conversation_id" not in cols:
            return {}
        want = [c for c in ("conversation_id", "title", "workspace_uris", "parent_conversation_id",
                            "spawner_conversation_id", "nesting_depth", "non_top_level") if c in cols]
        for row in db.execute(f"SELECT {', '.join(want)} FROM conversation_summaries"):
            d = dict(row)
            skip = bool(
                (d.get("parent_conversation_id") or "")
                or (d.get("spawner_conversation_id") or "")
                or int(d.get("nesting_depth") or 0) > 0
                or int(d.get("non_top_level") or 0) != 0
            )
            out[d["conversation_id"]] = (str(d.get("title") or ""), _first_workspace(d.get("workspace_uris")), skip)
    except sqlite3.Error:
        return {}
    finally:
        db.close()
    return out


def _unquote(val):
    if not isinstance(val, str):
        return ""
    if len(val) >= 2 and val[0] == '"' and val[-1] == '"':
        try:
            decoded = json.loads(val)
            if isinstance(decoded, str):
                return decoded
        except ValueError:
            pass
    return val


def read(path, title="", cwd=""):
    s = common.Session()
    if cwd:
        s.meta["cwd"] = cwd
    if title:
        s.title(title)
    for row in common.jsonl(path):
        time = common.iso(row.get("created_at"))
        s.seen(time)
        rtype = row.get("type")
        if rtype == "USER_INPUT" and row.get("source") in ("USER_EXPLICIT", None, ""):
            text = _clean_user(row.get("content") or "")
            if text:
                s.user(text, time)
        elif rtype == "PLANNER_RESPONSE":
            s.agent(row.get("content") or "")
            for tc in row.get("tool_calls") or []:
                if not isinstance(tc, dict):
                    continue
                args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
                cmd = _unquote(args.get("CommandLine") or args.get("command") or "")
                s.tool(tc.get("name"), cmd)
    return s.done()


def _roots(machine):
    out = [(machine, home())]
    for peer_dir in sorted(glob.glob(os.path.join(PEERS, "*", "antigravity-cli"))):
        peer_name = os.path.basename(os.path.dirname(peer_dir))
        out.append((peer_name, peer_dir))
    return out


def transcripts(make, machine):
    for label, base in _roots(machine):
        brain = os.path.join(base, "brain")
        if not os.path.isdir(brain):
            continue
        meta = _summaries(base)
        for f in sorted(glob.glob(os.path.join(brain, "*", ".system_generated", "logs", "transcript.jsonl"))):
            cid = os.path.basename(os.path.dirname(os.path.dirname(os.path.dirname(f))))
            title, cwd, skip = meta.get(cid, ("", "", False))
            if skip:
                continue
            yield make("agy", label, "agy:" + f, "agy-" + cid, os.path.dirname(f), f,
                       "agy", lambda f=f: os.path.getsize(f),
                       lambda f=f, t=title, c=cwd: read(f, t, c))
