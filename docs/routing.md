# Routing: depth, risk, and specialists

Engineering OS classifies each activated request along **independent** axes, then spends
specialist calls only where they earn their cost.

## Orthogonal axes

| Axis | Values |
| --- | --- |
| Execution | `STRICT_READ_ONLY`, `ANALYSIS`, `IMPLEMENT` |
| Depth | `LITE`, `STANDARD`, `DEEP`, `CRITICAL` |
| Mutation Risk | integer `0..41` |
| Criticality | assessed separately |
| Material domains | which of the ten roles are actually relevant |

They are assessed separately because they genuinely vary independently: a read-only audit
can be critical, a low-risk change can be squarely in a security domain. Collapsing them
into one "complexity score" produces ceremony on typos and skimming on migrations.

## Depth from mutation risk

`depth_for_risk(risk)` — boundaries are fixed and tested, not tuned per session:

| Risk | Depth |
| --- | --- |
| `0–9` | `LITE` |
| `10–20` | `STANDARD` |
| `21–30` | `DEEP` |
| `31–41` | `CRITICAL` |

Out-of-range input raises `ValueError`. A silently clamped risk score is a lie about how
carefully the work was done.

```python
>>> import engineering_os as eos
>>> [eos.depth_for_risk(r) for r in (0, 9, 10, 20, 21, 30, 31, 41)]
['LITE', 'LITE', 'STANDARD', 'STANDARD', 'DEEP', 'DEEP', 'CRITICAL', 'CRITICAL']
```

Boundary stability is pinned by `test_risk_depth_boundaries_are_stable` — exactly the values
that drift when someone "improves" the thresholds.

## Specialist selection

A specialist is scored, not assumed:

```python
value = unique + risk + evidence - cost
```

| Term | Meaning |
| --- | --- |
| `unique` | knowledge the principal agent does not already have |
| `risk` | how badly this domain fails when handled naively |
| `evidence` | how much verifiable evidence the role can produce |
| `cost` | tokens, latency, and coordination overhead |

```python
selected = [s for s in candidates if s.mandatory or s.value >= 4][:3]
```

Two rules, both deliberate:

- **Threshold `value >= 4`** — a specialist must be clearly worth more than its overhead.
  Marginal calls are how a workflow degenerates into agent soup.
- **Cap of 3 per stage** — a hard ceiling, applied after filtering. Ten roles exist so the
  *right* three are available, not so all ten run.

The principal agent always owns synthesis and implementation. Specialists advise; they do
not fragment ownership of the work.

## Mandatory roles

`mandatory=True` bypasses the value threshold — but **not** the cap of three. It applies to:

- security
- high-risk ML
- critical architecture

These are the domains where the cost of a missed specialist exceeds the cost of a
redundant one.

```python
>>> import engineering_os as eos
>>> weak = eos.Specialist("frontend", unique=1, risk=1, evidence=1)   # value 3 → skipped
>>> sec  = eos.Specialist("security", mandatory=True)                 # value 0 → included
>>> [s.name for s in eos.select_specialists([weak, sec])]
['security']
```

## The ten roles

| Role | Domain |
| --- | --- |
| `architect` | architecture, contracts, distributed state, failure modes |
| `backend` | APIs, persistence, transactions, concurrency, queues, integrations |
| `frontend` | frontend architecture, state, rendering, accessibility, performance |
| `uiux` | information architecture, hierarchy, flows, responsive design, usability |
| `data-engineering` | ETL, SQL, lineage, grain, idempotency, reprocessing |
| `data-science-ml` | statistics, leakage, evaluation, modeling, explainability, MLOps |
| `security` | threat models, auth, tenancy, untrusted input, injection, secrets |
| `reviewer` | adversarial correctness review — **findings only, never acceptance** |
| `verifier` | fresh evidence and the **sole** formal acceptance verdict |
| `readonly` | strict read-only analysis with zero persistent mutation |

## Reviewer / verifier separation

This separation is the point of the whole role system, so it is structural rather than
advisory:

- The **reviewer** produces evidence-backed findings. It may never emit a verdict.
- The **verifier** gathers fresh evidence and is the only role that may emit `ACCEPT`,
  `ACCEPT_WITH_NOTES`, or `REJECT`.

An agent that reviews its own work and declares it good has performed no acceptance step at
all. Splitting the roles means the verdict comes from a fresh look at fresh evidence.

## Verifying

```bash
python3 -m unittest test_engineering_os.RoutingTests -v
```
