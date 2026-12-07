# Rules for the memory evaluation

Written on 2026-12-04, before the new applications existed.

**Why.** Round 1 found no benefit of memory: 13 of 18 runs passed with it and 14 of 18 without. The traces of rounds 5 and 6 show that the agent repeats the same mistake in different applications. In three of five Pydantic applications its own first edit made a default value disappear. The old memory stored one sentence per kind of failure. The new one stores approved migrations as worked examples: what the upgrade broke, what the agent's first edits broke, and the code change that passed.

**Question.** Does experience from earlier projects help with a new project that makes the same upgrade?

**Experience.** The five Pydantic applications of rounds 5 and 6. Their recorded plans are fed through the present verifier without calling a model (`evaluation/memory_eval.py seed`). Three of the five still pass it and become examples. The other two are development data for the new memory.

**Applications.** Up to five new Pydantic applications, written and checked as in round 5. Nobody reads their hidden tests before the run.

**Configurations.** TraceLock without memory, and TraceLock with the experience above. Three repeats each. Every run starts from the same memory.

**Metrics.** Primary: runs whose first attempt is already verified. Also: runs where every hidden test passes, attempts, cost.

**Limits.** Generation stops at $0.45 and the runs at $0.45. Missing runs are reported as missing.

**Freeze.** The agent is frozen before the first run. The result is published whatever it is.

## Amendments

- 2026-12-04, before the first run on a new application: trials on the two development applications showed that the agent still repeated the mistake, because the example named it but did not show it. Examples now also hold the difference between the first edit and the final one. The trials cost $0.36. Four of five new applications met the conditions. So that everything stays below $1.10, the runs stop at $0.40 instead of $0.45, one repeat at a time.
- 2026-12-04, after the runs: they cost $0.45 instead of $0.40, because runs that had already started were finished. Ten of 24 planned runs took place.
