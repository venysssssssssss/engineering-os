# Host adapters

Engineering OS installs **75 files** across four CLIs plus a shared core. Every path is
derived from `$HOME` at install time — nothing is hardcoded, which is why
`--home /tmp/sandbox` works for a full trial run.

The guiding rule: **one doctrine, four native implementations**. The same policy is
expressed through each host's own extension mechanism rather than copied as an identical
blob. A Claude hook, an OpenCode TypeScript plugin, an Antigravity plugin manifest, and a
Codex TOML section are not interchangeable, and pretending otherwise produces adapters that
work properly nowhere.

See the exact list any time, without writing anything:

```bash
python3 engineering_os.py dry-run --home /tmp/sandbox
```

---

## Shared core — `~/.engineering-os/`

| File | Purpose |
| --- | --- |
| `eos.py` | The installed copy of the tool. Hooks invoke this path. |
| `doctrine.md` | The doctrine text injected on activation. |
| `VERSION` | Installed version. |
| `dual-graph-stdio.py` | Optional Dual-Graph MCP stdio wrapper, git-root aware. |
| `state.json` | Install manifest: per-file backup pointer + SHA-256. |
| `backups/<timestamp>/` | Pre-install copies of every file that already existed. |
| `telemetry.jsonl` | Runtime evidence records (append-only, created on first record). |

Also written: `~/.agents/skills/engineer/SKILL.md`, a cross-host skill entry point.

---

## Claude Code — `~/.claude/`

| Path | Notes |
| --- | --- |
| `settings.json` | `UserPromptSubmit` hook → `python3 ~/.engineering-os/eos.py hook claude`. Merged into existing settings, never replaced. |
| `CLAUDE.md` | A **managed block** only. Your own content is preserved. |
| `commands/engineer.md` | `/engineer` — activates `IMPLEMENT` for one request. |
| `commands/engineer-readonly.md` | `/engineer-readonly` — delegates to `eng-readonly`. |
| `agents/eng-*.md` | Ten subagents (`architect` … `readonly`). |
| `engineering-os/hooks/activate.py` | Hook shim. |
| `~/.claude.json` | Registers the `dual-graph` MCP server globally and removes stale per-project duplicates. |

The hook is what makes default-off cheap: it runs `classify --context`, which prints the
doctrine **only** when the prompt activates. An ordinary prompt injects nothing.

## OpenCode — `~/.config/opencode/`

| Path | Notes |
| --- | --- |
| `opencode.json` | Registers `dual-graph` as a local MCP. Merged into existing config. |
| `AGENTS.md` | Managed block only. |
| `plugins/engineering-os.ts` | TypeScript `chat.message` plugin; shells out to `eos.py classify --context` and appends the doctrine only when active. |
| `commands/engineer{,-readonly}.md` | Slash commands bound to the right agent. |
| `agents/engineering.md` | Primary engineering agent. |
| `agents/eng-*.md` | Ten specialist agents. |
| `skills/{caveman,hallmark,impeccable}/SKILL.md` | Forwarding stubs to canonical skills. |

## Antigravity — `~/.gemini/`

| Path | Notes |
| --- | --- |
| `config/config.json` | Enables the `engineering-os` plugin. Merged. |
| `GEMINI.md` | Managed block only. |
| `config/plugins/engineering-os/plugin.json` | Plugin manifest. |
| `config/plugins/engineering-os/commands/*.toml` | `engineer` and `engineer-readonly`. |
| `config/plugins/engineering-os/agents/eng-*.md` | Ten specialist agents. |
| `config/plugins/engineering-os/skills/engineering-os/SKILL.md` | Points at the doctrine. |
| `config/skills/{caveman,hallmark,impeccable}/SKILL.md` | Forwarding stubs. |
| `config/mcp_config.json` | Registers `dual-graph`. Merged. |

## Codex CLI — `~/.codex/`

| Path | Notes |
| --- | --- |
| `config.toml` | Managed sections only — other sections are left untouched. |
| `hooks.json` | Hook registration → `eos.py hook codex`. |
| `AGENTS.md` | Managed block only. |
| `agents/eng-*.toml` | Ten specialist agents in Codex's TOML format. |
| `prompts/engineer{,-readonly}.md` | Prompt entry points. |

> **Codex requires one manual step.** Custom hooks must be reviewed and trusted via `/hooks`
> after installation or changes. `doctor` surfaces this as a standing warning — it is Codex's
> security model working as intended, not a defect.

---

## Merge behavior

Engineering OS never blindly overwrites a config you already own.

- **JSON configs** (`settings.json`, `opencode.json`, `config.json`, `mcp_config.json`,
  `.claude.json`) are read, merged, and rewritten. Existing keys survive. Hook merging is
  idempotent — installing twice does not duplicate a hook entry.
- **Policy files** (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`) get a delimited managed block.
  Everything outside the markers is yours and is preserved verbatim. Re-installing replaces
  only the block. Pinned by `test_managed_block_preserves_user_content_and_is_idempotent`.
- **`config.toml`** has only its managed sections replaced.
- **The GrapeRoot launcher**, if present, is patched once with a guarded marker. If its
  expected structure is missing, install raises `InstallConflict` rather than corrupting the
  file with a bad edit.

## Optional dependencies

Skill stubs are forwarding pointers to canonical skills (Caveman, Hallmark, Impeccable). If
you do not have those skills installed, the stub simply points at a path that does not exist
and the host ignores it. Dual-Graph registration is likewise inert without Dual-Graph
installed.

Engineering OS itself has **zero runtime dependencies** — standard library only.

## Partial setups are fine

You do not need all four CLIs. Adapters are written for every host regardless, and `doctor`
reports which hosts are actually present:

```json
"claude": { "configured": true, "executable": "/home/you/.local/bin/claude" }
```

Config for a CLI you have not installed is a few unread files in your home directory.
