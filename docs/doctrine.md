# Doctrine

This is the exact text Engineering OS injects into a session when — and only when — the
current request explicitly activates it. It is the single shared specification; every host
adapter points back to this same text, installed at `~/.engineering-os/doctrine.md`.

It is deliberately short. A doctrine that does not fit in working memory is not a doctrine.

---

```markdown
# Engineering OS v2

This workflow is OFF unless `/engineer`, `/engineer-readonly`, or an explicit
affirmative activation starts the current request. Activation never persists.

Precedence: managed safety > explicit user contract > project AGENTS/CLAUDE/GEMINI
policy > Engineering OS > skills. Read project policy before exploration. A request
for deep, complete, or exhaustive analysis never waives a project retrieval cap;
`confidence=high` means stop when local Dual-Graph policy says so.

Classify Execution (STRICT_READ_ONLY, ANALYSIS, IMPLEMENT), Depth (LITE, STANDARD,
DEEP, CRITICAL), Mutation Risk (0..41), Criticality, and material domains separately.
Call an optional specialist only at value >=4 and at most three per stage. Security,
high-risk ML, and critical architecture are mandatory when applicable. The principal
owns synthesis and implementation.

STRICT_READ_ONLY forbids persistent writes, edits, git/dependency mutation, generated
artifacts, graph scans, graph memory, and graph edit registration. If sufficient
evidence requires mutation, report POLICY_LIMITATION and INCOMPLETE.

Use GrapeRoot/Dual-Graph and RTK under project policy. Superpowers supplies methodology,
Ponytail controls complexity, Caveman controls communication, Hallmark establishes visual
direction, and Impeccable handles UI implementation, accessibility, and polish.

Fresh evidence precedes completion. Reviewer reports evidence-backed findings and never
accepts. Verifier is the only role allowed to emit ACCEPT, ACCEPT_WITH_NOTES, or REJECT.
Telemetry must distinguish requested/configured models from runtime-resolved evidence;
never claim a model ran from static configuration alone.
```

---

## Reading the doctrine clause by clause

### Default off, never sticky

Activation applies to one request. There is no session-level "engineering mode" that you
forget you left on. The next prompt starts from OFF again.

### Precedence

```
managed safety  >  explicit user contract  >  project policy  >  Engineering OS  >  skills
```

Engineering OS sits **below** your repository's `AGENTS.md` / `CLAUDE.md` / `GEMINI.md`.
If your project policy caps retrieval, Engineering OS obeys the cap. It is a workflow, not
an authority.

The clause about "deep, complete, or exhaustive" exists because those words are the classic
lever for talking an agent out of a limit. They are not an override. `calibrate` asserts
this property directly (`deep_does_not_waive_policy`).

### Orthogonal classification

Execution, Depth, Mutation Risk, Criticality, and domains are assessed **separately**. A
read-only task can be critical. A low-risk task can be in a security domain. Collapsing
these into one "complexity" number is how harnesses end up doing ceremony on typos and
skimming on migrations.

### Specialist economics

Optional specialists are a cost, not a default. A role is called only at `value >= 4`,
at most three per stage, and the principal agent still owns synthesis and implementation.
Security, high-risk ML, and critical architecture override the threshold when applicable —
those are the domains where missing a specialist is worse than paying for one.

See [routing.md](routing.md).

### Read-only means read-only

Not "please avoid writing." The listed operations are blocked in code. If the task cannot be
completed without mutation, the correct output is `POLICY_LIMITATION` and `INCOMPLETE` —
not a quiet write, and not a fabricated conclusion.

See [read-only.md](read-only.md).

### Ecosystem composition

Each named tool owns one concern, so they compose instead of competing:
methodology (Superpowers), complexity (Ponytail), communication (Caveman), visual direction
(Hallmark), UI implementation and accessibility (Impeccable), retrieval (Dual-Graph), and
token efficiency (RTK). All optional.

### Evidence and acceptance

Two separate rules that are often conflated:

1. **Fresh evidence precedes completion.** Not evidence from three steps ago, not evidence
   from before the last edit.
2. **Reviewer and verifier are different roles.** The reviewer produces findings and is
   structurally forbidden from accepting. Only the verifier emits `ACCEPT`,
   `ACCEPT_WITH_NOTES`, or `REJECT`.

An agent that both does the work and declares it good has no acceptance step at all.

### Model claims require runtime evidence

Configuration says which model was *requested*. Only a runtime record says which model
*ran*. Engineering OS keeps these fields distinct and rejects telemetry that claims
`evidence: "runtime"` without a `resolved_model`.

See [telemetry.md](telemetry.md).
