# Telemetry and runtime evidence

Engineering OS treats "which model ran" as a claim that requires proof.

Configuration says which model was **requested**. Only a runtime record says which model
**resolved and executed**. These are different facts, and conflating them is how harnesses
end up advertising routing behavior they never actually verified.

Implemented in `record_runtime_evidence()`.

## The evidence field

Every telemetry record must declare its evidence class:

| `evidence` | Meaning |
| --- | --- |
| `runtime` | A host execution actually resolved this model. Requires `resolved_model`. |
| `configured` | This is what config requests. **Not** proof anything ran. |
| `unknown` | Neither established. |

Required fields: `run_id`, `host`, `agent`, `evidence`. Missing fields raise `ValueError`
listing exactly what is absent.

## Anti-fabrication rules

Three rules, all enforced in code:

1. **`evidence: "runtime"` without `resolved_model` is rejected.** You cannot claim a model
   ran without naming which one.
2. **Unknown evidence values are rejected.** No inventing a fourth confidence level.
3. **Read-only never writes.** Under `STRICT_READ_ONLY`, `record_runtime_evidence()` returns
   `False` and writes nothing. A read-only run leaves no trace, including its own logs.

Pinned by `test_runtime_telemetry_rejects_fabricated_evidence` and
`test_runtime_telemetry_is_persisted_but_readonly_never_writes`.

## Recording an event

```bash
echo '{"run_id":"r-1","host":"claude","agent":"eng-verifier",
       "evidence":"runtime","resolved_model":"claude-opus-4"}' \
  | python3 engineering_os.py telemetry --contract IMPLEMENT
```

```json
{
  "recorded": true
}
```

Records append to `~/.engineering-os/telemetry.jsonl` with a UTC `recorded_at` timestamp.
Append-only JSONL: one event per line, no rewriting of history.

Rejected example:

```bash
echo '{"run_id":"r-2","host":"claude","agent":"eng-reviewer","evidence":"runtime"}' \
  | python3 engineering_os.py telemetry --contract IMPLEMENT
# ValueError: runtime evidence requires resolved_model
```

## `runtime_calibration: PENDING`

`doctor` reports this until real runtime evidence exists — and it ships with a standing
warning:

> Runtime model claims remain pending until a host execution records resolved models.

`PENDING` on a fresh install is correct behavior, not a defect. Reporting "model routing
verified" because a config file names a model would be exactly the fabrication this design
rejects.

## Why this is strict

The failure mode is specific and common: a harness claims cost savings from routing cheap
work to smaller models, based entirely on what its configuration requests. The config is
overridden at runtime, or the routing never fires, and the claim was never true.

Splitting `configured` from `runtime` makes the difference unforgeable. If you have not
recorded runtime evidence, the honest answer is `PENDING`, and the tool says `PENDING`.

## Privacy

Telemetry is local-only. Nothing is transmitted anywhere. `~/.engineering-os/telemetry.jsonl`
is a plain file you can read, truncate, or delete at any time. There is no collection
endpoint and no network code in this project.
