<div align="center">

<img src="docs/banner.svg" alt="hindsight: Cross-agent session search" width="520" />

# hindsight

**Search your Claude Code, Codex, OpenCode, Pi and Antigravity (`agy`) session history from one local CLI that your agents can use too. Past sessions, memories, notes and docs, with no dependencies.**

[![CI](https://github.com/mahdidaemon/hindsight/actions/workflows/ci.yml/badge.svg)](https://github.com/mahdidaemon/hindsight/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-3a9bff)](LICENSE)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3a9bff)
![Zero Dependencies](https://img.shields.io/badge/dependencies-stdlib%20only-30d158)
![Agents](https://img.shields.io/badge/agents-Antigravity%20%C2%B7%20OpenCode%20%C2%B7%20Codex%20%C2%B7%20Pi%20%C2%B7%20Claude%20Code-7c5cff)

<p>
  <a href="#install">Install</a> ·
  <a href="#use">Use</a> ·
  <a href="#supported-agents">Supported Agents</a> ·
  <a href="#optional-claude-code-plugin-hooks--learning-loop">Optional Plugin</a>
</p>

</div>

---

**A fresh agent session has no idea what you decided three weeks ago in another tool or on another machine. Hindsight indexes your local transcripts, memories and notes so any agent can search them on demand.**

Works out of the box as a standalone CLI + open `SKILL.md` across **Antigravity (`agy`), OpenCode, Codex, Pi, and Claude Code** (plus optional Claude Code hooks and `/hindsight:learn`).

- **Pull-first cross-session recall (recommended):** search past transcripts, `~/.agent/` and `~/.claude/` memories, rules and notes by keyword (BM25) or optional local embeddings. Zero per-turn latency, zero prompt bloat.
- **Multi-agent native readers:** reads each harness's native store directly (`agy` JSONL + SQLite summaries, `opencode` SQLite read-only, `codex` / `pi` / `claude` JSONL). Secrets are redacted before writing the corpus.
- **Optional Claude Code plugin (opt-in):** automatic prompt/research hooks, correction mining (`/hindsight:learn`) and skill freshness checks (`/hindsight:refresh`) remain available if you explicitly want them.

### Why pull-first (CLI / `SKILL.md`) over always-on hooks

Always-on prompt-injection hooks and automated rule-writing loops age poorly as frontier models improve:

- Automatic prompt hooks add latency on every turn and inject noisy context when similarity margins are tight.
- Unpruned rule-mining loops act as a one-way ratchet: every one-off fix becomes a permanent instruction that stays in context long after newer models stop making that mistake.

Running `hindsight` in **pull mode** (CLI + `agent-skill/hindsight/SKILL.md`, with an optional daily cron for `hindsight pull && hindsight recall --index`) keeps context clean: the agent writes a targeted search query only when a task actually references prior work.

## Install

Clone the repo and link `./hindsight` into your `PATH`:

```bash
git clone https://github.com/mahdidaemon/hindsight.git
ln -s "$PWD/hindsight/hindsight" ~/.local/bin/hindsight
hindsight install
```

Edit `~/.config/hindsight/config.toml` to enable the harnesses you use:

```toml
sources = ["agy", "opencode", "pi", "claude"]
doc_dirs = ["~/repos"]
note_dirs = ["~/Documents/notes"]
```

To let any agent (`agy`, OpenCode, Pi, Codex, Claude Code) call it on demand, point your skills directory at [agent-skill/hindsight](agent-skill/hindsight/SKILL.md).

## Use

Verify your stores and search past sessions, memories, rules and notes on demand:

```bash
hindsight doctor
hindsight recall "how did we set up the staging deploy"
hindsight recall "staging deploy password" --type msg,memory
hindsight recall "how did we handle rate limits" --project api --before 2026-09-01
hindsight recall --session 3f2a9c1e          # print one distilled session in full
hindsight recall --index                     # refresh the local index only
hindsight pull                               # rsync sessions/memories from peers in ~/.config/hindsight/peers
hindsight mine                               # distill new transcripts into the corpus
hindsight stats                              # share of your messages that correct agents, per week
```

## Supported Agents

| Source | Read from | Checked against |
|---|---|---|
| `agy` | `~/.gemini/antigravity-cli/brain/*/.system_generated/logs/transcript.jsonl` (+ `conversation_summaries.db` read-only) | agy 1.6.5; subagent and non-top-level runs are left out |
| `claude` | `~/.claude/projects/*/*.jsonl` | current |
| `codex` | `~/.codex/sessions/**/*.jsonl` | codex-cli 0.173.0; `codex exec` runs are left out |
| `opencode` | `~/.local/share/opencode/opencode.db`, read-only | opencode 2.6.7; subagent sessions are left out |
| `pi` | `~/.pi/agent/sessions/*/*.jsonl` | pi 1.10 |

Memories and rules under `~/.agent/` (`AGENTS.md`, `rules/*.md`, `skills/*/SKILL.md`, `memory/*.md`) and `~/.claude/` are indexed automatically and deduplicated by content hash.

## Works with

No server, no account, no required dependency: Python 3.9+ on macOS or Linux, and your own transcripts. Works with any OpenAI-compatible embeddings endpoint if you set one (without it, search uses BM25 keywords), with `ssh`/`rsync` peers if listed in `peers`, and with `gh` for optional skill upstream checks.

## Optional Claude Code Plugin (Hooks & Learning Loop)

If you use Claude Code and explicitly want automatic hooks or `/hindsight:learn` / `/hindsight:refresh`, install the plugin:

```text
/plugin marketplace add mahdidaemon/hindsight
/plugin install hindsight@hindsight
```

Note the trade-off before turning on `/hindsight:learn`: treat proposed rules conservatively and prune old rules regularly, or instruction files will accumulate stale workarounds. Nothing is written before you approve unless you configure an unattended policy.

| Optional plugin feature | What it does |
|---|---|
| `recall_hook.py` (`UserPromptSubmit`) | Searches on phrases like "do you remember" and optionally embeds every prompt (`HINDSIGHT_IMPLICIT=0` disables implicit injection). |
| `research_hook.py` (`PreToolUse`) | Embeds web-search / research-subagent queries to flag existing local notes (`HINDSIGHT_RESEARCH=0` disables it). |
| `learn_signal.py` + `/hindsight:learn` | Logs regex-detected corrections and drafts rule proposals; tracks rule outcomes in `predictions.jsonl` (`hindsight predictions review`). |
| `/hindsight:refresh` | Compares recently used skills against upstream changelogs and repos (`hindsight freshness due` / `upstream`). |

## How it works

1. **Mine.** `scripts/mine.py` distills each Claude Code, Codex, opencode and pi transcript into a small JSON file: your messages,
   the last words of each Claude reply, tool names, rejected tool calls, interruptions. The corpus outlives Claude
   Code's own transcript cleanup (`cleanupPeriodDays`). Secrets are redacted before anything is written.
2. **Index.** `scripts/recall.py` builds one document per user message (with the two previous messages of the day,
   because "do the same for the footer" means nothing alone), one per session, one per project memory, one per section of each rule file.
   Ranking is BM25 over keywords; with an embeddings endpoint configured it is fused with cosine similarity
   (reciprocal rank fusion), which rescues paraphrases.
3. **Detect.** `signals.py` scores each prompt with a small list of correction patterns (strong ones count 2, weak ones 1,
   two or more is a correction). It is deliberately broad: a false positive costs one log line, a miss loses a lesson.
4. **Digest.** `/hindsight:learn` reads corrections since the last pass, together with what Claude had just said, and
   decides per item: noise, project lesson, or global lesson. A lesson only goes global when it shows up in two
   different projects, or the user says it is universal; two corrections in the same project stay there. Claude
   proposes each one with its destination and writes nothing until you agree.
5. **Refresh.** `scripts/freshness.py` reads which skills each session used (Skill tool calls, `/skill` commands,
   scripts of `~/.claude/skills/<name>/` run from Bash; reading a skill's file does not count) and keeps one card
   per skill in your data directory: what can go stale, where to look, how often, when it was last checked. A skill
   is due once it was used after its last check and its interval has passed; at most 8 per pass, the rest stay due.
   `/hindsight:refresh` checks them in parallel and sorts each finding: mature (out for three weeks or announced
   stable, two independent sources including the official one), worth watching, or nothing.

The recall hook also answers to phrases such as "I told you" and "where were we". `/hindsight:learn` flags a rule that was
already written and still got ignored: that is the one to make automatic.

Every hook fails open: any error means silence, never a blocked prompt.

**Implicit recall** (`scripts/implicit.py`) covers the messages that do not say "do you remember": one embedding of the
message (about 20 ms warm), a dot product against the saved memories, notes and docs, and an injection of at most two
lines only when the best match passes the threshold and shares words with the message. With a cold embeddings model it gives up
after `HINDSIGHT_IMPLICIT_TIMEOUT` and adds nothing. It never blocks and never asks for anything.

## Semantic search (optional)

Keyword search needs nothing. For search by meaning, install numpy for the `python3` that runs the hooks
(`apt install python3-numpy`, `dnf install python3-numpy`, `brew install numpy`, or `pip install --user numpy`;
recent distributions refuse a plain `pip install` outside a virtualenv) and point Hindsight at an embeddings endpoint:

```bash
# Ollama
export HINDSIGHT_EMBED_URL=http://localhost:11434/v1/embeddings
export HINDSIGHT_EMBED_MODEL=nomic-embed-text
# llama.cpp:  llama-server -m embeddinggemma-300m-Q8_0.gguf --embeddings --port 8080
export HINDSIGHT_EMBED_URL=http://localhost:8080/v1/embeddings
# a hosted API
export HINDSIGHT_EMBED_URL=https://api.openai.com/v1/embeddings HINDSIGHT_EMBED_MODEL=text-embedding-3-small HINDSIGHT_EMBED_KEY=...
```

If the endpoint stops answering (or takes longer than `HINDSIGHT_QUERY_TIMEOUT`, 6 s), search falls back to keywords and
says so; documents without a vector are retried on the next search. Changing the model re-embeds everything.

> With a hosted endpoint, the text of your messages (already redacted) is sent to that provider. Use a local endpoint
> if your sessions are sensitive.

## Configuration

| Variable | Default | What it does |
|---|---|---|
| `HINDSIGHT_AGY_DIR` | `~/.gemini/antigravity-cli` | Antigravity CLI store directory (`brain/*/transcript.jsonl` + `conversation_summaries.db`). |
| `AGENT_CONFIG_DIR` | `~/.agent` | Agnostic harness directory (`AGENTS.md`, `rules/*.md`, `skills/*/SKILL.md`, `memory/*.md`). |
| `HINDSIGHT_EMBED_URL`, `HINDSIGHT_EMBED_MODEL`, `HINDSIGHT_EMBED_KEY` | unset | Embeddings endpoint (see above). |
| `HINDSIGHT_LANGS` | `en` | Languages of the correction and recall patterns: `en`, `fr`, or `en,fr`. Patterns live in `scripts/signals.py`; adding a language is one dict entry. |
| `HINDSIGHT_DOC_DIRS` | unset | Colon-separated directories whose `README.md`, `CLAUDE.md`, `AGENTS.md`, `docs/**/*.md` are indexed too (up to 4 levels deep; `SKILL.md` files included). |
| `HINDSIGHT_NOTE_DIRS` | unset | Colon-separated directories whose every `.md` file is indexed (type `note`: research notes, a wiki; hidden directories are skipped). |
| `HINDSIGHT_NOTE_SKIP` | unset | Regex: note paths that match are not indexed (raw archives, generated copies). |
| `HINDSIGHT_IMPLICIT` | on when `HINDSIGHT_EMBED_URL` is set | `0`, `off` or `false` disables implicit recall (see below). |
| `HINDSIGHT_IMPLICIT_THRESHOLD` | `0.85` | Minimum cosine similarity between your message and a saved note. The default was tuned on one model (embeddinggemma, whose cosines are bunched: a random message already scores about 0.80 against its best match); measure yours before trusting it. |
| `HINDSIGHT_IMPLICIT_MIN_SHARED` | `2` | The note must also share this many distinctive words (5 letters or more) with your message. |
| `HINDSIGHT_IMPLICIT_TIMEOUT` | `0.8` | Seconds to wait for the embeddings endpoint. On timeout nothing is added (and the model is warmed up in the background). |
| `HINDSIGHT_IMPLICIT_KINDS` | `memory,note,doc` | Document kinds searched (`msg`, `session`, `rule` are available but noisier). |
| `HINDSIGHT_IMPLICIT_MIN_WORDS` | `5` | Shorter messages, and messages starting with `/`, `!` or `<`, are ignored. |
| `HINDSIGHT_EXTRA_PROJECT_DIRS` | unset | Colon-separated extra `projects` directories (e.g. another machine's `~/.claude/projects`, synced). |
| `HINDSIGHT_DATA` | `~/.local/share/hindsight` | Where the corpus, index and signals live (one directory, mode 700, whichever process asks). |
| `HINDSIGHT_CONFIG` | `~/.config/hindsight` | Your own setup, all optional: `nudge.txt` (the reminder Claude gets when you correct it, instead of the default), `patterns.txt` (your own correction patterns, one regex per line, each counts as a strong marker), `policy.md` (your rules for `/hindsight:learn`: language, where each lesson goes, budgets, an unattended mode), `peers` (`name user@host` per line: `mine.py pull` copies those machines' sessions and memories so one search covers them all), `digest.d/` (executables whose output is appended to the digest, with `HINDSIGHT_SINCE` set), `secret-hashes` (SHA-256 of secrets to erase from the corpus, added by `mine.py secret`). |
| `HINDSIGHT_PREDICTIONS` | `<data dir>/predictions.jsonl` | The registry of rules and their expected effect (append only, one JSON object per line). |
| `HINDSIGHT_QUERY_TIMEOUT` | `6` | Seconds to wait for the embeddings endpoint when searching. |
| `HINDSIGHT_FRESHNESS` | `<data dir>/freshness.md` | The skill cards used by `/hindsight:refresh` (`freshness.py init` writes them). |

## Scope

- Owns the corpus and index of your past sessions, the correction log, the rule predictions and the skill freshness cards.
- Does not replace Claude Code's memory, and by default `/hindsight:learn` and `/hindsight:refresh` write nothing before you say yes.
- The hooks and `/hindsight:*` skills are optional and specific to Claude Code; the CLI and open `SKILL.md` read Antigravity (`agy`), Claude Code, Codex, opencode and pi.
- Works with an embeddings endpoint if set. Without it, search is keywords only and implicit recall is off.
- Works with `gh` if present (copied skills). Without it, that comparison does not run.
- Works with other machines over `ssh` and `rsync` if listed in `peers`. Without them, search covers this machine.

## Data sources

Links checked 2026-12-24.

- Sessions, project memories, rules and docs: local files (opencode: its local SQLite database, read-only).
- Embeddings: the OpenAI-compatible endpoint you set, local or hosted.
- Upstream of copied skills: official GitHub API through [`gh`](https://cli.github.com/manual/).
- Changelogs and docs during `/hindsight:refresh`: Claude's web tools.
- Reddit and X during `/hindsight:refresh`: a browser tool, if Claude has one, to read without API access (X API reads are [paid per use](https://docs.x.com/x-api/getting-started/pricing)). Reddit and X may restrict an account that automates their sites; their terms were not verified (pages refused the check).

## Privacy

Everything stays on your machine, in a directory only your user can read (everything the plugin writes is created with umask 077),
unless you configure a remote embeddings endpoint.
Redaction runs when a transcript is distilled and again when a document is indexed, always before anything is truncated.
It masks passwords written in prose ("password is ...", "the db password: ..."), `KEY=value` / `key: value` / JSON / quoted
forms whose name carries a secret word (`DB_PASS`, `PGPASSWORD`, `accessToken`...), `--token`/`--password` flags, `mysql -p`,
`sshpass -p`, `curl -u`, URLs with credentials, `Bearer`/`Basic` headers, Slack and Discord webhooks, well-known vendor
token shapes (`sk-`, `ghp_`, `AKIA`, `AIza`, `GOCSPX-`, `xox*`, `hf_`, `glpat-`, bot tokens, JWTs...), private keys
(even cut off), and long hex strings (git hashes included). Session titles, hook logs and search queries sent to an
embeddings endpoint are redacted too. The test suite checks each of these forms. It is a safety net, not a guarantee: do not rely on it to make a shared machine safe.

## Limits

- Claude's replies are kept only as their last 600 characters. For the rest, `recall.py --session` points to the raw
  transcript, until Claude Code deletes it.
- The correction detector is regex-based. It has no idea about sarcasm, and it only knows the languages you enable.
- Search quality with keywords alone depends on you using the same words. The recall skill tells Claude to
  reformulate for that reason; semantic search helps further.
- Transcripts of sessions run through the SDK or `claude -p` are skipped on purpose.
- `/hindsight:refresh` counts a skill as used when it is loaded, typed as `/skill`, or when one of its scripts is
  run with its path in command position; a script run as `cd <skill dir> && python3 run.py`, or only inside a
  sub-agent, is not counted.
- `/hindsight:refresh` reads Reddit and X only if Claude has a browser tool that can open them; without one it says
  what it could not reach and works from official sources. Comparing copied skills needs `gh`, logged in.

## Related work

- [Claude Code's built-in memory](https://code.claude.com/docs/en/memory) (`CLAUDE.md` and auto memory) stores what
  Claude decides to write down. Hindsight is the layer around it: it searches everything that was said, and it
  works on the rules themselves.
- [nicknisi/sessions](https://github.com/nicknisi/sessions) is a CLI that searches and mines sessions across several
  coding agents. Hindsight lives inside Claude Code instead (hooks inject results, skills drive the learning loop).

## Tests

```sh
python3 -m unittest discover -s tests
```

## License

MIT, see [LICENSE](LICENSE).

## Develop

```bash
python3 -m unittest discover -s tests -v          # no dependency
uv run --with numpy python -m unittest discover -s tests -v   # also runs the embeddings tests (fake endpoint)
claude plugin validate .
claude --plugin-dir .                              # try it without installing
```

GitHub Actions runs both test commands on Python 3.9 and 3.12. The tests use temporary directories and a fake embeddings endpoint.

Contributions welcome, especially pattern lists for more languages.
