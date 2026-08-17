# Activation

Engineering OS changes nothing until the **current** request activates it. Activation is
per-request and never persists to the next prompt.

Everything here is implemented in `classify_activation()` and covered by `ActivationTests`.

## Try it

```bash
echo "/engineer fix the auth bug" | python3 engineering_os.py classify
```

```json
{"active": true, "contract": "IMPLEMENT", "request": "fix the auth bug", "source": "command"}
```

With `--context`, the doctrine is printed only when activation succeeds — this is what the
hooks use, and it is why an inactive prompt costs zero extra tokens:

```bash
echo "fix a typo" | python3 engineering_os.py classify --context   # prints nothing
```

## Two activation paths

### 1. Slash commands (`source: "command"`)

```
/engineer <request>            → IMPLEMENT
/engineer-readonly <request>   → STRICT_READ_ONLY
```

The command must be at the **start** of the prompt and terminated by whitespace or
end-of-string. That boundary is what stops `/engineering-guidelines` or `/engineerX` from
activating anything — a real bug class, and a dedicated test
(`test_command_names_require_an_exact_boundary`).

`/engineer` still yields `STRICT_READ_ONLY` if the request itself asks for read-only. Saying
`/engineer analyse this read-only` gets you read-only, not implement.

### 2. Natural language (`source: "natural"`)

An **affirmative imperative at the start** of the prompt, in English or Portuguese:

| English | Portuguese |
| --- | --- |
| `activate the engineering os …` | `ative o engineering os …` |
| `use engineer mode …` | `use o modo engineer …` |
| `start / run / enable the engineering os …` | `inicie / execute / rode / aplique o engineering os …` |

Matching is case-insensitive and anchored to the start of the string.

## Contract selection

`STRICT_READ_ONLY` is chosen when the request contains a read-only marker:

```
read-only · read only · readonly · somente leitura · modo leitura · não altere · nao altere
```

Otherwise the contract is `IMPLEMENT`. The accent-insensitive Portuguese variants are
intentional — `não altere` and `nao altere` both count.

## What must NOT activate

False activation is a hard failure, not a minor annoyance. These all stay OFF:

| Input | Why it stays off |
| --- | --- |
| `fix the typo in README` | no activation token |
| `Engineering OS exists in this repo` | a mention, not an imperative |
| `What is the Engineering OS?` | a question |
| `"Activate Engineering OS" is the phrase` | quoted, not commanded |
| `Do not activate Engineering OS` | negation |
| `Não ative o Engineering OS` | negation (pt-BR) |
| `Please, later, activate engineering os` | not at the start of the prompt |
| `/engineering-guidelines` | no exact command boundary |

Covered by `test_negation_question_quote_and_mentions_stay_off` and the
`false_positive_mention` / `activation_negation` calibration cases.

## Design rationale

Activation is deliberately **narrow and literal** rather than intent-inferring. A fuzzy
classifier that occasionally guesses "the user probably wants the engineering workflow" is
strictly worse than one that requires an unambiguous token:

- A missed activation costs one retyped prompt.
- A false activation silently changes agent behavior on a request where you did not ask for
  it — and you may not notice.

The asymmetry is the whole argument. Engineering OS optimizes for zero false positives and
accepts false negatives.

## Verifying

```bash
python3 -m unittest test_engineering_os.ActivationTests -v
python3 engineering_os.py calibrate
```

The calibration suite asserts `default_off_isolation`, `explicit_command_activation`,
`natural_language_activation`, `false_positive_mention`, and `activation_negation` on
every run.
