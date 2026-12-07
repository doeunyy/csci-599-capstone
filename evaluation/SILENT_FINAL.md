# Rules for re-running the silent-change evaluation with the final agent

Written on 2026-12-06, before any run.

**Why.** Rounds 5 and 6 ([SILENT.md](SILENT.md)) were run with agent versions `5e6076402625` and `e1b62bc57687`. Since then the agent
changed: among other things, it now fills optional fields and arguments that no recorded call set (`optional_inputs.fill`). That change
was made after looking at why `silent_pydantic_4_rentals` failed in round 6. All ten applications are therefore development data now.
This is a re-run of the same cases with the final agent, not an evaluation on new applications.

**Question.** On the ten applications of rounds 5 and 6, how often does each agent restore the old behavior with the final code?

**Applications.** Exactly the ten of rounds 5 and 6: `silent_pydantic_1_tickets`, `silent_pydantic_2_parcels`, `silent_pydantic_3_clinic`,
`silent_pydantic_4_rentals`, `silent_pydantic_7_catering`, `silent_numpy_1_print`, `silent_numpy_2_water`, `silent_numpy_4_loans`,
`silent_numpy_6_marathon`, `silent_numpy_7_dosage`. The other four folders starting with `silent_` are left out with `--skip`.

**Configurations.** Test-driven agent (B2) and TraceLock without memory, three repeats each, 60 runs, same model and limits as before.

**Metrics.** Primary: runs where every hidden test passes. Also: runs reported as successful that are not, share of hidden tests, mean
cost, per application. Shown next to the numbers of rounds 5 and 6, which stay unchanged.

**Limits.** At most $1.00. The harness checks its budget only before a run starts and runs up to eight at once, so it gets `--budget 0.85`.
Missing runs are reported as missing.

**Freeze.** Agent version `92ebd2c04081`, the version of the final adversarial runs. The result is published whatever it is.

**Command.**

```bash
uv run python -m evaluation.harness --group silent --configs "B2 test-driven agent" "TraceLock without memory" --budget 0.85 \
  --skip silent_pydantic_8_kennel silent_pydantic_10_repairs silent_pydantic_11_garden silent_pydantic_12_choir \
  --out evaluation/results/eval-silent-final
```

## Amendments

- 2026-12-06, after the runs: two rows record agent version `5ab31727b812`. A new module was briefly placed in `app/` during the runs and moved out again; nothing that ran imported it, so the agent that ran was `92ebd2c04081` throughout.
