# Rules for the evaluation of remembered reviewer decisions

Written on 2026-12-06, before any run with a model.

**Why.** Memory of worked examples showed no benefit (`evaluation/MEMORY.md`). Memory of reviewer decisions is a separate mechanism: when every behavior change left after an attempt is of a kind and field the reviewer accepted in an earlier migration of the same upgrade, the agent asks the reviewer at once instead of spending more attempts on it.

**Question.** How often would remembered decisions stop a run early, what would that save, and does stopping early cost correctness?

**Which decisions.** Fixed in advance, by meaning and not by results: a reviewer accepts changes where the application now accepts input it used to refuse ("Failed before (…), now accepted") and changes in the formatting of JSON text. Everything else is kept. Real reviewers may decide otherwise. That is why decisions are only suggestions.

**Part 1, replay, no model.** Every saved TraceLock run of the earlier evaluations is read again. A run would have stopped at the first check where the repository's tests pass and every remaining change is one of the accepted kinds. Saved: the attempts after it and their recorded cost. The patch at that point is rebuilt from the recorded edits and graded with the hidden tests. The rebuild is trusted only if it reproduces the recorded final grade of every such run.

**Part 2, live runs.** `pydantic_11_recipes`, where the replay found the most savings. Two configurations with the present agent: TraceLock with an empty memory, and TraceLock whose memory holds one decision, "Failed before (ValidationError), now accepted" with no field, accepted in `pydantic_02_bookings`. Two runs each, one at a time, alternating. No new run starts after $0.13, so the total stays below $0.20.

**Metrics.** Attempts, cost, whether the run asked early, hidden tests passed.

**Freeze.** The agent is not changed between the runs. The result is published whatever it is.

## Amendments

- 2026-12-06, after the runs: the third run started at $0.125, below the limit of $0.13, so the total was $0.19. The fourth run did not start. The live runs could not show a difference, because with the present agent the remembered decision never applied.
