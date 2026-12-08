# Rules for the NumPy evaluation

Written on 2026-12-03, before the applications existed.

**Question.** After an upgrade from NumPy 1.26.4 to 2.4.0, does TraceLock keep more behavior that the visible tests do not check than an agent that only sees those tests?

**Applications.** Six, written by `gemini-3.8-flash` without any information about TraceLock (`evaluation/generate_fixtures.py`). The first version of each that passes the ground-truth check is kept. Nobody reads the hidden tests before the run. `numpy_01_photos` was written by Claude Code during development, so it is not graded. It only gives the memory its earlier experience.

**Configurations.** Test-driven agent, TraceLock without memory, TraceLock. Three repeats each. The same model and the same limits for all.

**Metrics.** Primary: runs where every hidden test passes. Also: share of hidden tests, runs reported as successful that are not, cost.

**Freeze.** The agent does not change after the first run on these applications. The result is published whatever it is.

## Amendments

- 2026-12-03, before any agent ran: two repeats instead of three, to stay within the model budget.
- 2026-12-06, after the results, written before the replay: a post-hoc view. Rebuild each graded run's final patch from its trace (`evaluation/numpy_replay.py`) and run the hidden tests again. The replay is valid only if every rebuilt run passes as many hidden tests as recorded. A hidden test counts as impossible only if its own body uses a name NumPy 2 removed. The original numbers stay the primary result.
