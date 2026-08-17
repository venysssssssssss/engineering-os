# Architecture

## Design principles

**One doctrine, four native adapters.**
The alternative — copying one configuration into every tool — produces adapters that work
properly nowhere. A Claude `UserPromptSubmit` hook, an OpenCode TypeScript plugin, an
Antigravity plugin manifest, and a Codex TOML section are genuinely different mechanisms.
The shared artifact is the *doctrine*; each host expresses it idiomatically.

**Off by default, enforced structurally.**
Default-off is not a setting — it is the absence of injected context. The hook runs
`classify --context`, which prints the doctrine only on activation. A non-activating prompt
injects nothing and costs nothing.

**Fail closed.**
Read-only enforcement, shell classification, GrapeRoot launcher patching, and telemetry
validation all reject on ambiguity rather than guessing. An unparseable command is a
mutation; an unrecognized launcher raises `InstallConflict` instead of a corrupting edit.

**Separate what varies independently.**
Execution, Depth, Risk, Criticality, and domain are orthogonal axes, not one score.

**No dependencies.**
Standard library only, single file. A workflow tool that breaks on a transitive dependency
upgrade is worse than no workflow tool.

**Claims require evidence.**
Reviewer cannot accept; verifier owns the verdict. Model routing claims require recorded
runtime evidence, never configuration.

## Layout

```
engineering-os/
├── engineering_os.py        # everything: policy, hooks, installer, CLI
├── test_engineering_os.py   # 39 unittest tests, no dependencies
└── docs/
```

Single-file on purpose. It is installed to `~/.engineering-os/eos.py` and invoked by hooks
in four different runtimes; a package with relative imports would make that fragile for no
benefit at this size.

## Module map

| Section | Contents |
| --- | --- |
| **Doctrine** | `DOCTRINE`, `ROLE_DESCRIPTIONS`, `POLICY_PRECEDENCE` |
| **Classification** | `Activation`, `classify_activation()`, activation/read-only regexes |
| **Routing** | `Specialist`, `depth_for_risk()`, `select_specialists()` |
| **Enforcement** | `is_persistent_mutation()`, allowlists, `hook_response()` |
| **Config merging** | `remove_managed_block()`, `replace_managed_block()`, `merge_command_hook()`, `_replace_toml_section()` |
| **Installer** | `Installer` (dry-run/install/uninstall), `_atomic_write()`, `_sha256()`, `verify_installation()` |
| **Host assets** | `build_host_assets()` and the per-host agent renderers |
| **Graph** | `graph_source_files()`, `create_graph_projection()`, `build_clean_graph()`, `patch_graperoot_launcher()` |
| **Diagnostics** | `doctor_report()`, `run_static_calibration()`, `record_runtime_evidence()` |
| **CLI** | `main()` |

## Request flow

```
user prompt
   │
   ▼
host hook  ──►  eos.py classify --context
   │
   ├── not activated ──►  print nothing  ──►  normal CLI behavior, zero overhead
   │
   └── activated ──────►  print doctrine + contract
                              │
                              ▼
                     classify axes (execution, depth, risk, criticality, domains)
                              │
                              ▼
                     select specialists (value >= 4, mandatory override, cap 3)
                              │
                              ├── STRICT_READ_ONLY ──► tool calls filtered by
                              │                        is_persistent_mutation()
                              ▼
                     principal implements and synthesizes
                              │
                              ▼
                     reviewer → findings only
                     verifier → ACCEPT / ACCEPT_WITH_NOTES / REJECT
```

## Installation flow

```
build_host_assets(home)      # render all 75 files in memory, merging existing configs
        │
        ▼
Installer.dry_run()          # diff against disk; report only
        │
        ▼
Installer.install()
        ├── snapshot every target to a temp dir  (rollback source)
        ├── copy pre-existing files to backups/<timestamp>/
        ├── atomic-write each asset  (temp file + os.replace)
        ├── write state.json  (backup pointer + installed SHA-256 per file)
        └── on ANY exception ─► restore snapshots, delete new files,
                                remove fresh backups, re-raise
```

Note the ordering: assets are fully rendered *before* anything is written, so a rendering
error cannot produce a partial install at all.

## Config merging strategy

| Format | Strategy |
| --- | --- |
| JSON | Parse, merge keys, re-serialize. Existing keys survive; hook merge is idempotent. |
| Markdown policy | Delimited managed block; content outside markers preserved verbatim. |
| TOML | Managed sections replaced; other sections untouched. |
| Shell launcher | Single guarded patch with a marker; `InstallConflict` if structure is unrecognized. |

## Testing strategy

39 unittest tests, grouped by invariant rather than by function:

| Suite | Guards |
| --- | --- |
| `ActivationTests` | Command boundaries, natural language, negation/question/quote rejection |
| `RoutingTests` | Value threshold, stage cap, mandatory override, depth boundaries |
| `ReadOnlyTests` | Mutating tools blocked, allowlist honored, shell fails closed on metacharacters |
| `LifecycleTests` | Backups, atomicity, rollback, idempotence, managed-block preservation, uninstall conflict refusal |
| `RuntimeInterfaceTests` | CLI surface, doctor integrity/tamper detection, hook injection, telemetry validation |

Plus `calibrate` — 27 static behavioral cases runnable in production, not just in CI. The
distinction matters: unit tests prove the code is correct in a test harness; calibration
proves the installed policy still behaves correctly on the machine it is installed on.

## Known limits

- **Adapters track documented extension surfaces.** When a host changes its plugin or hook
  API, that adapter needs an update. This is why `doctor` reports per-host state rather than
  assuming success.
- **Enforcement is a policy boundary, not a sandbox.** It blocks mutation at the tool-call
  boundary of a participating host. It is not a defense against a hostile process. Use OS
  isolation for untrusted code.
- **Codex hooks require manual trust** via `/hooks` — Codex's security model, surfaced as a
  standing `doctor` warning.
- **Aggressive read-only classification** denies some harmless piped shell reads. Correct
  trade for a zero-mutation contract.
