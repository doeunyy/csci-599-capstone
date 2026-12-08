# Restoring Pydantic 1 error details when the reviewer asks for it

Written on 2026-12-06. Part 1 needs no model and is done. Part 2 costs money and runs only after the owner approves it; its rules
are fixed here before any run.

## Part 1: does the verifier see how invalid input is refused?

**Question.** On the six applications of round 2, how many changed refusals does the fingerprint see, before and after adding
inputs that break one declared rule of a record (`app/execution/violations.py`)?

**Method.** The 36 final TraceLock patches of round 2 are rebuilt from their traces. Each is compared with the original application
on the inputs the verifier used before and again with the new inputs added (`evaluation/errors_probe.py`). The hidden tests are
not read or run. Counted: inputs the old version refuses, how many of them are refused differently after the patch, and kinds of
change (old error codes, new error codes), which is how the reviewer sees them.

**Result** (2026-12-06, raw data `evaluation/results/eval-errors-probe/probe.json`):

| Application | Inputs refused by the old version, before | Added inputs it refuses | Kinds of change, before | New kinds |
|---|---|---|---|---|
| pydantic_09_invoices | 154 | 49 | 10 to 12 | 4 |
| pydantic_10_weather | 109 | 40 | 9 to 11 | 4 |
| pydantic_11_recipes | 167 | 43 | 12 to 14 | 3 |
| pydantic_12_fleet | 137 | 30 | 10 to 12 | 2 |
| pydantic_13_leave | 145 | 19 | 10 to 11 | 2 |
| pydantic_14_scores | 78 | 5 | 5 to 6 | 0 |

- The verifier already saw many changed refusals: 92% to 100% of the inputs the old version refuses are refused differently after
  the round 2 patches. These were mostly wrong types.
- What it did not see were the errors of the declared rules themselves. The new kinds are exactly these:
  `value_error.number.not_ge/not_gt/not_le` to `greater_than_equal/greater_than/less_than_equal`, `value_error.list.min_items` to
  `too_short`, `value_error.extra` to `extra_forbidden`, `value_error.str.regex` to `string_pattern_mismatch`, and a custom
  validator's message gaining the prefix "Value error, ".
- So seeing more was a real gap, but most of the remaining problem is restoring the old details, which part 2 addresses.

## Part 2 (only after approval): restoring them

**Change.** When the reviewer asks to keep error details (`strict_errors`), the agent gets, per changed refusal, the old and new
code, message and location, and one line of technique: raise `pydantic_core.PydanticCustomError(<old code>, <old message>)` from a
validator, and keep one error where the old version reported one. Nothing is specific to an application.

**Configurations.** "TraceLock, reviewer keeps error details" (`strict_errors` from the start) and the test-driven agent, on
pydantic_09 to pydantic_14, three repeats each. The default of TraceLock stays a warning, because maintainers of real repositories
changed error messages on purpose (round 3).

**Metrics.** Runs where every hidden test passes, share of hidden tests, reported success but wrong, cost. Reported as a separate
configuration next to round 2, which stays unchanged. `pydantic_10_weather` has one hidden test that reads a Pydantic 1 attribute
(`__fields__[...].required`); no allowed patch can pass it.

**Limits.** At most $2.00. In round 2 a TraceLock run on these applications cost $0.06 on average and at most $0.09, and keeping
error details may need more attempts. The harness checks its budget only before a run starts and runs up to eight at once, so it
gets `--budget 1.4`. Missing runs are reported as missing.

**Freeze.** Agent version `7d6e80fe41ad`, approved by the owner and frozen on 2026-12-06 before the first run. The result is published
whatever it is.

**Command.**

```bash
uv run python -m evaluation.harness --group pydantic --configs "B2 test-driven agent" "TraceLock, keeps error details" \
  --budget 1.4 --out evaluation/results/eval-errors
```

## Part 2 result (2026-12-06)

Raw data: `evaluation/results/eval-errors`. 36 runs, agent version `7d6e80fe41ad` throughout, $1.85.

| | Test-driven agent | TraceLock, keeps error details | Round 2: TraceLock / test-driven agent |
|---|---|---|---|
| Runs where every hidden test passes | 3 of 18 | 4 of 18 | 3 of 18 / 3 of 18 |
| Hidden tests passed | 67% | 72% | 69% / 63% |
| Reported success but wrong | 15 of 18 | 1 of 18 | 15 of 18 / 14 of 18 |
| Mean cost per run | $0.017 | $0.086 | $0.060 / $0.020 |

- **Restoring the old details mostly failed.** After four attempts 12 to 21 kinds of changed refusal were left in 17 of 18 runs. Only
  8 of 72 plans used `PydanticCustomError`; the others changed messages in other ways or not at all. In one run of
  `pydantic_14_scores` every changed refusal was restored, yet one hidden test still failed: the fingerprint does not see everything
  those tests check.
- **Honest reporting is what changed.** With error details binding, TraceLock reported success in 1 run (it was wrong there) and
  handed the other 17 to the reviewer as unfinished. That follows from the setting itself, as written after round 2.
- The policy refused nothing; the 10 "refused" attempts proposed no edits.
