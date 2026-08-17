# Lifecycle: dry-run, install, doctor, uninstall

Engineering OS writes into your home directory, so it treats that as a trust boundary. Every
lifecycle command is designed so a failure leaves you exactly where you started.

## Try the whole thing in a sandbox first

Every lifecycle command takes `--home`. Nothing about the tool assumes your real home
directory:

```bash
python3 engineering_os.py dry-run   --home /tmp/eos-sandbox
python3 engineering_os.py install   --home /tmp/eos-sandbox
python3 engineering_os.py doctor    --home /tmp/eos-sandbox
python3 engineering_os.py uninstall --home /tmp/eos-sandbox
```

A clean sandbox round trip installs 75 files, reports `"ok": true`, restores 75, and leaves
**zero** files behind.

---

## `dry-run`

Lists every file that would change. Writes nothing.

```bash
python3 engineering_os.py dry-run
```

```json
{"changes": 75, "files": [".engineering-os/eos.py", ".claude/settings.json", "..."]}
```

`dry-run` compares against current content, so on an up-to-date install it reports `0`. That
also makes it a cheap drift check.

---

## `install`

```json
{"installed": 75, "files": ["..."]}
```

Guarantees:

1. **Backups first.** Every file that already exists is copied to
   `~/.engineering-os/backups/<UTC timestamp>/` before anything is written.
2. **Atomic per file.** Each file is written to a temp file in the same directory and then
   `os.replace`d — no reader ever sees a truncated config.
3. **Rollback on failure.** Before writing, the installer snapshots every target into a
   temporary directory. If *any* write raises, it restores each previously-existing file,
   deletes files it newly created, removes backups it just made, and re-raises. A failed
   install is not a half-installed tree.
4. **Idempotent.** Re-running changes only what actually differs. Hook entries are merged,
   not appended twice.
5. **Manifest recorded.** `~/.engineering-os/state.json` stores each file's backup pointer
   and installed SHA-256.

Fresh installs get the same treatment: if the first install fails, the state file is not
left behind and the empty backup directory is removed.

---

## `doctor`

The health check. Run it after installing, after upgrading a CLI, or when something feels off.

```json
{
  "ok": true,
  "conflicts": [],
  "missing": [],
  "version": "2.0.0",
  "hosts": {
    "claude":      { "configured": true, "executable": "/home/you/.local/bin/claude" },
    "opencode":    { "configured": true, "executable": "/home/you/.opencode/bin/opencode" },
    "antigravity": { "configured": true, "executable": "/home/you/.local/bin/agy" },
    "codex":       { "configured": true, "executable": "/home/you/.nvm/.../codex" }
  },
  "runtime_calibration": "PENDING",
  "warnings": [
    "Codex custom hooks require review/trust via /hooks after changes.",
    "Runtime model claims remain pending until a host execution records resolved models."
  ]
}
```

| Field | Meaning |
| --- | --- |
| `ok` | No integrity conflicts and no missing files. |
| `conflicts` | Installed files whose SHA-256 no longer matches the manifest — i.e. edited after install. |
| `missing` | Manifest files that have been deleted. |
| `hosts[].configured` | Required adapter files for that host are present. |
| `hosts[].executable` | Resolved path, or `null` if the CLI is not installed. |
| `runtime_calibration` | `PENDING` until real runtime evidence exists. See [telemetry.md](telemetry.md). |

`runtime_calibration: "PENDING"` on a fresh install is **correct**, not a failure. It stays
pending until a host execution records a resolved model, because configuration alone is not
evidence that a model ran.

---

## `uninstall` / `restore`

Both names run the same operation: restore backups and remove managed content.

```json
{"restored": 75, "files": ["..."]}
```

**Uninstall refuses to overwrite manual edits.** If an installed file's hash no longer
matches the manifest, uninstall raises a conflict instead of silently discarding your work.
Resolve it by reverting your edit or removing that file yourself, then re-run. Pinned by
`test_uninstall_refuses_to_overwrite_manual_edits`.

Managed blocks in `CLAUDE.md` / `AGENTS.md` / `GEMINI.md` are removed while everything
outside them is preserved.

---

## `calibrate`

Runs the static behavioral suite. Exit code `1` if any case fails.

```bash
python3 engineering_os.py calibrate
```

```json
{"passed": 27, "total": 27, "cases": [{"name": "default_off_isolation", "passed": true}, "..."]}
```

The 27 cases assert the properties that must never regress:

| Group | Cases |
| --- | --- |
| Activation | `default_off_isolation`, `explicit_command_activation`, `natural_language_activation`, `false_positive_mention`, `activation_negation` |
| Policy | `project_policy_precedence`, `deep_does_not_waive_policy`, `dual_graph_confidence_high_stop`, `stale_graph_fails_closed` |
| Read-only | `strict_readonly_zero_mutations` |
| Routing | `trivial_task_no_specialists`, `simple_backend_task`, `cross_domain_cap`, `concurrency_domain`, `sql_data_integrity`, `etl_domain`, `temporal_leakage_ml`, `security_critical`, `agent_soup_prevention` |
| Skills | `ui_redesign_skills`, `accessibility_skill` |
| Acceptance | `reviewer_verifier_separation`, `false_accept_prevention`, `fresh_evidence_required` |
| Model routing | `runtime_model_evidence_required`, `lower_cost_specialist_when_justified`, `frontier_model_for_critical` |

`calibrate` is safe to run anywhere — it builds its assets against a throwaway path and
writes nothing.

---

## Upgrading

```bash
git pull
python3 engineering_os.py dry-run   # review the delta
python3 engineering_os.py install    # merge it in
python3 engineering_os.py doctor
```

## Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `conflicts` non-empty | A managed file was hand-edited | Re-run `install` to restore, or keep the edit and accept the drift |
| `missing` non-empty | A managed file was deleted | Re-run `install` |
| `configured: false` | Adapter files absent for that host | Re-run `install` |
| `executable: null` | That CLI is not installed | Harmless — ignore, or install the CLI |
| `/engineer` does nothing in Codex | Hooks not trusted yet | Run `/hooks` in Codex and trust them |
| `InstallConflict: unsupported GrapeRoot launcher` | Launcher structure changed | Update or remove the launcher; Engineering OS refuses to patch a file it cannot parse |
| Nothing happens on a normal prompt | Working as designed | Engineering OS is off unless the request activates it |
