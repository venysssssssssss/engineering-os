# Contributing

## Setup

None. Python 3.10+, standard library only.

```bash
git clone https://github.com/venysssssssssss/engineering-os.git
cd engineering-os
python3 -m unittest discover -v
python3 engineering_os.py calibrate
```

## Before opening a PR

```bash
python3 -m unittest discover -v      # must be OK (40 tests)
python3 engineering_os.py calibrate  # must be 27/27, exit 0
```

Test lifecycle changes against a sandbox home, never your own:

```bash
rm -rf /tmp/eos-check && mkdir -p /tmp/eos-check
python3 engineering_os.py install   --home /tmp/eos-check
python3 engineering_os.py doctor    --home /tmp/eos-check
python3 engineering_os.py uninstall --home /tmp/eos-check
find /tmp/eos-check -type f | wc -l   # must be 0
```

## Non-negotiable invariants

A change that weakens any of these will not be merged, however convenient:

1. **Default off.** A prompt without explicit activation injects nothing and changes nothing.
2. **Zero false activation.** Mentions, questions, quotes, and negations stay off. Missing an
   activation costs a retyped prompt; a false activation silently changes behavior nobody asked
   to change.
3. **Read-only means read-only**, enforced in code and failing closed on ambiguity.
4. **Reviewer never accepts.** Only the verifier emits a verdict.
5. **No claim without evidence.** Especially model-routing claims — configuration is not proof.
6. **Never silently overwrite user config.** Backups, managed blocks, merge-don't-replace.
7. **Zero runtime dependencies.**

If you believe an invariant is wrong, open an issue arguing that first. Do not weaken it
inside an unrelated PR.

## Rules for changes

**Behavioral change requires a test.** Add it to the suite matching the invariant:
`ActivationTests`, `RoutingTests`, `ReadOnlyTests`, `LifecycleTests`, `RuntimeInterfaceTests`.

**Security-relevant changes need an adversarial test**, not a happy-path one. The read-only
metacharacter check exists because `ls .;rm -rf x` — no spaces around the separator — defeats
naive tokenizing. Write the test that would have caught the bug.

**Host adapters must stay native.** Use the host's real extension mechanism. Do not copy one
host's config shape into another because it is easier.

**New host support** needs: assets in `build_host_assets()`, required files in
`doctor_report()`, and lifecycle tests proving install/uninstall round-trips cleanly.

**Doc claims must be reproducible.** If you document output, run the command and paste what it
actually printed.

## Style

Match the existing file: type hints, `pathlib`, no new dependencies, no abstraction with a
single implementation. Keep functions small enough to test directly.

## Reporting bugs

Include your OS and Python version, which host CLI, the exact command, `doctor` output (redact
paths as needed), and expected vs. actual behavior.

**Security issues** — anything permitting mutation under `STRICT_READ_ONLY`, false activation,
or config destruction — open a GitHub security advisory rather than a public issue.
