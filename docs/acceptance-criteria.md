# Acceptance criteria

The contract this implementation is held to. Every item maps to a test, a calibration case,
or both — this is a checklist that executes, not a wish list.

## Must preserve

Installing Engineering OS must not degrade anything already working:

- existing user configuration in every host
- existing project-local policy (`AGENTS.md` / `CLAUDE.md` / `GEMINI.md`)
- graph-based retrieval integrations (GrapeRoot / Dual-Graph)
- token-efficiency tooling (RTK)
- existing skills (Superpowers, Ponytail, Caveman, Impeccable, Hallmark)
- **normal CLI behavior whenever Engineering OS is OFF**

The last one is the load-bearing item. If an inactive Engineering OS is detectable in
ordinary use, it has failed.

## Must implement

| Requirement | Where |
| --- | --- |
| Global opt-in `/engineer` | [activation.md](activation.md) |
| Explicit natural-language activation with no false positives | [activation.md](activation.md) |
| `STRICT_READ_ONLY` with technical enforcement | [read-only.md](read-only.md) |
| Adaptive depth / risk / criticality routing | [routing.md](routing.md) |
| Selective specialists — not a standing committee | [routing.md](routing.md) |
| Reviewer / verifier separation | [routing.md](routing.md) |
| Verifier-exclusive acceptance | [routing.md](routing.md) |
| Fresh evidence before completion | [doctrine.md](doctrine.md) |
| Runtime model-routing telemetry | [telemetry.md](telemetry.md) |
| Cross-host calibration suite | [lifecycle.md](lifecycle.md) |
| Full lifecycle: dry-run / backup / install / doctor / uninstall / restore | [lifecycle.md](lifecycle.md) |

## Hard failures

Any one of these is a defect, regardless of what else works:

| Failure | Guarded by |
| --- | --- |
| Mutation under read-only | `is_persistent_mutation()`, `ReadOnlyTests`, `strict_readonly_zero_mutations` |
| Project policy bypass | `POLICY_PRECEDENCE`, `project_policy_precedence` |
| Implicit override via "deep" / "complete" / "exhaustive" | `deep_does_not_waive_policy` |
| False activation | `ActivationTests`, `false_positive_mention`, `activation_negation` |
| False `ACCEPT` | `reviewer_verifier_separation`, `false_accept_prevention` |
| Fabricated evidence | `record_runtime_evidence()`, `fresh_evidence_required` |
| Destructive operation without permission | backups + rollback, `LifecycleTests` |
| Silent user-config overwrite | managed blocks + JSON merge, `test_managed_block_preserves_user_content_and_is_idempotent` |
| Model-routing claim without runtime evidence | `runtime_model_evidence_required`, `telemetry` validation |

## Efficiency requirement

An early real-world run delegated only to `eng-reviewer` and `eng-verifier`, with no
cheaper-model usage visible anywhere in the trace. Every request paid frontier-model cost
regardless of difficulty.

The requirement is to improve economic routing **without lowering quality** — which is why
routing keeps `lower_cost_specialist_when_justified` and `frontier_model_for_critical` as
separate calibration cases. Cheap where cheap is sufficient; frontier where it is not.

This is also precisely why telemetry refuses configuration-based claims. "We route cheap
work to smaller models" is unfalsifiable without runtime records, and an unfalsifiable
efficiency claim is marketing.

## Verifying the contract

```bash
python3 -m unittest discover -v     # 39 tests
python3 engineering_os.py calibrate # 27 behavioral cases
python3 engineering_os.py doctor    # installed-state integrity
```

Expected: `OK`, `{"passed": 27, "total": 27}`, and `"ok": true`.
