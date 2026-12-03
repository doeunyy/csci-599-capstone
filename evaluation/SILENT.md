# Rules for the evaluation of silent changes

Written on 2026-12-03, before the applications existed.

**Why another round.** Rounds 2 to 4 showed no difference between TraceLock and an ordinary test-driven agent. In round 4 the visible tests failed right after the upgrade, which guides any agent. TraceLock was built for the other case: the upgrade changes behavior and no test notices. This round measures only that case. We chose the condition after seeing the earlier results, so this round does not replace them, and it says nothing about upgrades whose tests fail.

**Question.** When the repository's tests still pass after the upgrade, how often does each agent restore the old behavior?

**Applications.** Up to six (three for Pydantic, three for NumPy), written by `gemini-3.8-flash` without any information about TraceLock (`evaluation/generate_fixtures.py silent`). The first version of each that meets every condition is kept. All conditions are checked by code and none involves an agent:

1. Visible and hidden tests pass on the old version.
2. After a bare upgrade all visible tests still pass, and at least 3 hidden tests fail.
3. Hidden tests do not import the library and do not test exceptions. In earlier rounds such tests could not be passed by any migration.

Nobody reads the hidden tests before the run.

**Configurations.** Test-driven agent and TraceLock without memory, three repeats each, same model and limits. As in rounds 1, 2 and 4, TraceLock also gets 4 to 6 recorded calls per application. The test-driven agent has no use for them. They differ from the inputs of the hidden tests.

**Metrics.** Primary: runs where every hidden test passes. Also: share of hidden tests, runs reported as successful that are not, cost.

**Limits.** Generation stops at $0.50 and the runs at $0.90. Missing runs are reported as missing.

**Freeze.** The agent is the one of round 4, version `5e6076402625`. The result is published whatever it is.

## Amendments

- 2026-12-03, after the runs on the first application: generation had stopped with a timeout of the model API after one application (`silent_pydantic_3_clinic`). The outcome of the other five was not recorded. Generation starts again for those five with the same conditions, less thinking per request to avoid timeouts, and a limit of $0.25. The remaining runs stop at $0.40, so that the whole round stays below $1.50. The agent is unchanged, and the results of the first application stay.
