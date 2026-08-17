# Engineering OS

**An opt-in engineering workflow that installs into four AI coding CLIs at once — and stays completely out of the way until you ask for it.**

[![CI](https://github.com/venysssssssssss/engineering-os/actions/workflows/ci.yml/badge.svg)](https://github.com/venysssssssssss/engineering-os/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)

Engineering OS is a single dependency-free Python file. It writes thin, native adapters
for [Claude Code](https://claude.com/claude-code), [OpenCode](https://opencode.ai),
Google Antigravity, and [Codex CLI](https://developers.openai.com/codex/cli) — one shared
doctrine, four idiomatic implementations. It never mirrors the same config blindly across
tools, and it never turns itself on.

---

## Why this exists

Most "AI engineering harnesses" have three problems:

| Problem | What Engineering OS does |
| --- | --- |
| Always-on prompts that bloat every request | **OFF by default.** Zero behavioral change until you type `/engineer`. |
| "Read-only mode" that is just a polite request | **Technically enforced.** A hook returns a deny decision for mutating tools. |
| The agent declares its own work complete | **Only the verifier may accept.** Reviewers report findings, never verdicts. |

It also refuses to claim a model ran based on config alone — model routing claims require
recorded runtime evidence (see [docs/telemetry.md](docs/telemetry.md)).

---

## Platform support

| Platform | Status |
| --- | --- |
| **Linux** | Supported — CI green on Python 3.10–3.13 |
| **macOS** | Supported — CI green on Python 3.10–3.13 |
| **Windows (WSL)** | Supported — it is Linux |
| **Windows (native)** | **Not supported yet** — 36/40 tests pass on a `windows-latest` probe |

Native Windows status is measured, not assumed. On a `windows-latest` CI probe, 36 of 40
tests pass. The 4 that fail are POSIX assumptions in the test harness — executing a `.py`
helper via its shebang, a POSIX absolute path, and `chmod 0o755`, which Windows ignores.

**The install lifecycle itself is unverified on Windows**: the round-trip CI step is skipped
once the unit tests fail, so nobody has yet observed a full install/uninstall there. Treat
native Windows as unsupported until that runs green.

Known work required beyond the test harness:

- Hook commands hardcode `python3`. It exists on GitHub's runners via `setup-python`, but a
  typical Windows install ships `python` / `py` instead.
- The Dual-Graph wrapper uses `os.execve` and a POSIX venv layout (`venv/bin/…`, not
  `venv/Scripts/…`).
- The GrapeRoot launcher patch targets a bash script.

None are unfixable, and they are listed rather than papered over. Contributions welcome —
see [CONTRIBUTING.md](CONTRIBUTING.md).

**On Windows, use WSL.** Install a distro, run the quickstart inside it, and everything
below applies unchanged.

---

## Quickstart

Requires **Python 3.10+**. No pip install, no dependencies, no virtualenv.

```bash
git clone https://github.com/venysssssssssss/engineering-os.git
cd engineering-os

# 1. See exactly what would change — writes nothing
python3 engineering_os.py dry-run

# 2. Install (backs up every file it touches)
python3 engineering_os.py install

# 3. Verify
python3 engineering_os.py doctor
```

Then restart your CLI and try it:

```
/engineer add rate limiting to the upload endpoint
```

Nothing else in your session changes. A prompt without explicit activation behaves
exactly as it did before installation.

**Changed your mind?**

```bash
python3 engineering_os.py uninstall   # restores every backup, refuses to clobber your edits
```

---

## How activation works

Engineering OS is inert until the **current** request explicitly activates it. Activation
never carries over to the next prompt.

| Input | Result |
| --- | --- |
| `/engineer <request>` | `IMPLEMENT` |
| `/engineer-readonly <request>` | `STRICT_READ_ONLY` |
| `Activate Engineering OS and refactor the parser` | `IMPLEMENT` |
| `Ative o Engineering OS em modo somente leitura` | `STRICT_READ_ONLY` |
| `Fix this typo` | **OFF** |
| `Engineering OS exists in this repo` | **OFF** (mention, not imperative) |
| `Do not activate Engineering OS` | **OFF** (negation) |
| `/engineering-guidelines` | **OFF** (requires an exact command boundary) |

Check any string yourself:

```bash
echo "/engineer fix the auth bug" | python3 engineering_os.py classify
# {"active": true, "contract": "IMPLEMENT", "request": "fix the auth bug", "source": "command"}
```

Full rules and the false-positive test matrix: [docs/activation.md](docs/activation.md).

---

## What gets installed

Every path is derived from `$HOME` at install time — nothing is hardcoded.

| Host | Adapter written | Native mechanism used |
| --- | --- | --- |
| **Claude Code** | `~/.claude/` | `UserPromptSubmit` hook, subagents, slash commands |
| **OpenCode** | `~/.config/opencode/` | TypeScript `chat.message` plugin, agents, commands |
| **Antigravity** | `~/.gemini/` | plugin manifest, TOML commands, agents |
| **Codex CLI** | `~/.codex/` | `config.toml` sections, `hooks.json`, TOML agents |

Ten specialist roles are installed per host — `architect`, `backend`, `frontend`, `uiux`,
`data-engineering`, `data-science-ml`, `security`, `reviewer`, `verifier`, `readonly`.
They are **selectively invoked**, not a standing committee: at most three per stage, and
only when a role clears the value threshold.

Per-host file inventory: [docs/hosts.md](docs/hosts.md).

---

## Safety model

Engineering OS edits files in your home directory, so it treats that as a trust boundary:

- **Backups before writes.** Every pre-existing file is copied to `~/.engineering-os/backups/<timestamp>/`.
- **Atomic installs with rollback.** If any write fails mid-install, every file already written
  is restored to its prior state and new backups are cleaned up. No half-installed tree.
- **Managed blocks.** Your `CLAUDE.md` / `AGENTS.md` / `GEMINI.md` keep all their content;
  Engineering OS owns only a delimited block inside them, and rewriting it is idempotent.
- **Integrity checking.** `doctor` re-hashes every installed file and reports tampering.
- **Uninstall refuses to overwrite manual edits.** If you hand-edited a managed file,
  `uninstall` raises a conflict instead of silently discarding your work.

`STRICT_READ_ONLY` is enforced in code, not by instruction. It blocks writes, edits,
notebook edits, git mutation, graph scans, graph memory, and edit registration — and it
**fails closed**: an unrecognized shell command, any shell metacharacter (`|;&><\`` , newline,
`$(...)`), or an unparseable command is treated as a mutation and denied.

```bash
echo '{"tool":"bash","payload":{"command":"ls .;rm -rf x"}}' \
  | python3 -c 'import json,sys,engineering_os as e; d=json.load(sys.stdin); print(e.is_persistent_mutation(d["tool"],d["payload"]))'
# True
```

Details: [docs/read-only.md](docs/read-only.md).

---

## Command reference

| Command | Purpose |
| --- | --- |
| `dry-run` | List every file that would change. Writes nothing. |
| `install` | Install all four adapters, atomically, with backups. |
| `doctor` | Per-host configuration state, file integrity, runtime calibration state. |
| `uninstall` / `restore` | Restore backups and remove managed content. |
| `calibrate` | Run the static behavioral suite (activation, isolation, precedence). Exit 1 on failure. |
| `classify [--context]` | Classify a prompt from stdin. `--context` emits the doctrine when active. |
| `hook {claude,codex}` | Hook entry point. Reads a JSON event on stdin. |
| `telemetry --contract <c>` | Append a runtime-evidence record. Rejects fabricated evidence. |
| `graph-build --root --out` | Build a Dual-Graph projection excluding ignored files. |

All commands accept `--home` where relevant, so you can install into a throwaway directory:

```bash
python3 engineering_os.py install --home /tmp/sandbox-home
python3 engineering_os.py doctor  --home /tmp/sandbox-home
```

---

## Verify before you trust it

```bash
python3 -m unittest discover -v   # 40 tests, no dependencies
python3 engineering_os.py calibrate
```

The calibration suite asserts the properties that matter: default-off isolation, explicit
activation, false-positive rejection, negation handling, zero-mutation read-only, project
policy precedence over Engineering OS, and that asking for "deep" or "complete" analysis
never waives a project's retrieval caps.

---

## Optional integrations

Engineering OS composes with tools you may already use, and degrades cleanly when they are absent:

- **Dual-Graph / GrapeRoot** — graph-based retrieval. If a launcher is present it is patched
  to use the native MCP registration; if not, that step is skipped.
- **Skills** (Caveman, Hallmark, Impeccable, Ponytail, Superpowers) — forwarding stubs are
  written so each host discovers skills natively. Superpowers supplies methodology, Ponytail
  controls complexity, Caveman controls communication, Hallmark sets visual direction,
  Impeccable handles UI implementation and accessibility.

None are required. Engineering OS has zero runtime dependencies.

---

## Documentation

| Doc | Contents |
| --- | --- |
| [doctrine.md](docs/doctrine.md) | The doctrine text injected on activation |
| [architecture.md](docs/architecture.md) | Design principles and module map |
| [activation.md](docs/activation.md) | Activation grammar and false-positive matrix |
| [read-only.md](docs/read-only.md) | `STRICT_READ_ONLY` enforcement rules |
| [routing.md](docs/routing.md) | Depth, risk scoring, specialist selection |
| [hosts.md](docs/hosts.md) | Per-host file inventory |
| [lifecycle.md](docs/lifecycle.md) | dry-run / install / doctor / uninstall internals |
| [telemetry.md](docs/telemetry.md) | Runtime evidence and anti-fabrication rules |
| [acceptance-criteria.md](docs/acceptance-criteria.md) | The contract this implementation is held to |

---

## Status and scope

Engineering OS is a policy and installation layer. It shapes how an agent classifies,
routes, and reports work; it does not itself call any model. Adapters are written against
each host's documented extension surface — when a host changes that surface, the adapter for
that host needs updating, which is why `doctor` reports per-host state instead of assuming.

Codex CLI requires reviewing and trusting custom hooks via `/hooks` after installation.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). The rule that matters: behavioral changes need a
test, and no change may weaken default-off isolation, read-only enforcement, or the
reviewer/verifier separation.

## License

MIT — see [LICENSE](LICENSE).
