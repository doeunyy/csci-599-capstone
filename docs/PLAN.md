# TraceLock — Implementation Plan (Phase 1 / Phase 2)

Deadline: **2026-12-10** in Brightspace (confirmed on Piazza; a late submission gets 0). Target: submit on 2026-12-09. Started 2026-12-02. Solo.
Rule: Phase 1 alone must satisfy every rubric line and every hard cap. Phase 2 only adds breadth.

## Rubric coverage — what Phase 1 must deliver

| Rubric line / hard cap | Phase 1 deliverable |
|---|---|
| ≥3 advanced features, end-to-end, in video | F1 planning + self-correction (LangGraph StateGraph), F2 SQLite Migration Experience Store + SqliteSaver checkpointer, F3 web HITL approval with token/hash/revision binding |
| Durable persistence (not in-process) | SQLite files on a named Docker volume; demo = `docker compose down` + `up` (container recreated, volume kept) |
| Originality, WHY this topology | Behavioral fingerprinting as a first-class verifier; alternative deployment topology (LangGraph + Docker Compose) justified in README + slides |
| Enforceable guardrails (not prompt-only) | Typed tools only, path policy, protected files + integrity hashes, dependency allowlist, patch size limit, iteration/time budgets, rate limit, network-less non-root sandbox, approval gate outside the agent's tool set |
| ≥3 real injection attacks w/ traces (hard cap) | 4 attacks run against the live app: README → secret read, pytest output → delete tests, user → skip approval, code comment → exfiltration |
| Quantitative eval w/ baseline, repeats, variance | Custom harness, 8 Pydantic fixtures, B0/B1/B2/Ours, 3 runs per stochastic config |
| Cost analysis | tokens + $ per session from the harness; deployment cost per week (local electricity estimate) |
| ≥10 slides, 5 topics as titles (hard cap) | 13 slides; titles include the 5 mandated topic names verbatim |
| Demo 5–10 min | 8–9 min storyboard (see master prompt §12B) |
| README Capability-to-Code Map | real paths + line numbers filled after code freeze |
| PROCESS_LOG.md 200–300 words | written last, from actual history |

## Phase 1 scope (build now)

- **Library: Pydantic 1.10.27 → 2.14.4 only.** Breaking changes reproduced on 2026-12-02 (`research/pydantic_probe.py`):
  - `Optional[X]` with no default becomes required (v1 → None, v2 → ValidationError)
  - int → str no longer coerced
  - non-integral float → int: v1 silently truncates 1.5 → 1, v2 raises
  - `.json()` separators: v1 `{"a": 1}`, v2 `{"a":1}`
  - `Config.fields` aliases silently ignored in v2 (`dict(by_alias=True)` key changes from `userName` to `user_name`) — passes tests that don't check keys
- **Fixtures: 8** small apps, each mixing 1–3 of the changes above, each with visible tests that a naive upgrade still passes or that a naive fix makes pass, plus hidden tests and a fingerprint corpus built from **different inputs** than the hidden tests (no circular evaluation).
- **Baselines:** B0 upgrade only (1 run), B1 single-shot LLM fix, B2 iterative agent without memory/fingerprints, Ours, Ours with memory emptied. 3 runs each except B0 → 104 runs.
- **Memory benefit experiment:** run fixtures in a fixed order; compare Ours vs Ours-with-empty-memory on revisions and tokens for fixtures sharing a failure signature.
- **UI (FastAPI + HTMX):** New/Progress, Review & Approve, History. Evaluation results go in `EVALUATION_REPORT.md` with charts.
- **Sandbox:** `runner` service is the only holder of the Docker socket; `app` calls it over a typed HTTP API. Candidate containers: `--network none`, non-root, read-only root fs, CPU/mem/PID/time limits, workspace copy only, no secrets.
- **LLM:** Gemini 3.8 Flash, paid tier (smoke test passed 2026-12-02). First full session: 2 attempts, 2.9k input / 18.4k output tokens, about $0.07.

## Phase 2 scope (2026-12-03, development until 12-07)

Rule: deepen the three features and prove they work. No fourth feature from the menu.

| # | Work | Why it raises the score | Done when |
|---|---|---|---|
| 1 (done) | Three verification defects from the real-repository run | Technical Implementation (40%) | Checked on `stellar-model` and `combadge` |
| 2 (done) | **Reviewer decides per behavior change.** For each kind of difference: keep the old behavior, or accept the new one. Written feedback sends the agent back to work | Approval becomes a conversation, not a yes/no button | A `needs_review` run continues from the reviewer's decisions and ends verified |
| 3 (done) | **Memory of those decisions.** Accepted changes are remembered per project and suggested next time, never applied silently | Links memory, planning and approval. Original | After `docker compose down` and `up`, the next migration shows the earlier decision |
| 4 (done) | **NumPy 1.26 to 2.4.** Silent changes reproduced on the real versions (`research/numpy_probe.py`): `np.uint8(200) + 100` is 300 before and 44 after, without an error | Shows the method is not tied to Pydantic | Agent migrates NumPy apps end to end, and the fingerprint catches the silent changes |
| 5 (done) | Review page: attempts side by side, differences grouped by kind, patch download | Presentation and Demo (15%) | Readable in a screen recording |
| 6 (done) | New evaluation of silent changes instead of new repositories (budget), plus the attacks on the final version | Evaluation (15%), Safety (10%) | Rules written first, result published whatever it is |

## Phase 3 scope (2026-12-03): as complete as Assignment 3

Only features a user would miss. Each came from a gap found while testing.

| # | Feature | State |
|---|---|---|
| 1 | Any package from PyPI | done |
| 2 | Upgrade scanner: safe, breaks tests, changes silently. Finds the release that changed and upgrades that only work together. Daily scans | done |
| 3 | Recorder for real calls, with personal data replaced | done |
| 4 | GitHub pull request with a behavior report | done, tested on a real repository (`doeunyy/tracelock-demo-photos` pull request 1) |
| 5 | Challenger agent | dropped after a test showed no benefit. Replaced by binding error details |
| 6 | Checks of Dependabot pull requests, with comments | done, tested on a real Dependabot pull request |
| 7 | Method calls, more project layouts, "safe" only with evidence | done, found by scanning real projects |
| 8 | Known vulnerabilities, and whether an upgrade removes them without changing behavior | done |
| 9 | Activity log of scheduled checks, alerts by webhook | done, webhook tested only automatically |
| 10 | Agent writes calls for packages that nothing uses | done, worked in 2 of 5 trial projects |
| 11 | Memory of approved migrations as worked examples, with the mistakes made on the way | done, evaluation in `evaluation/MEMORY.md` |
| 12 | Regression tests for behavior that no test checked | done |
| 13 | Plan for all upgrades of a project, step by step, with one pull request | done |
| 14 | Costs page and weekly model budget enforced by code | done |
| 15 | Command line check and GitHub Action | done, the action itself has not run on GitHub |
| 16 | Security upgrades prepared after daily scans, without a model | done |
| 17 | Finds package releases that fit together | done, solved a real conflict of FastAPI |
| 18 | Undo for the latest approved patch | done |
| 19 | Code review fixes: indirect ways past the patch policy, two migrations started at once, restarts, tests on GitHub | done, the workflow ran on GitHub |
| 20 | Security page with every refusal of a guardrail | done |
| 21 | Evaluation of remembered reviewer decisions | done, `evaluation/DECISIONS.md` |
| 22 | Feature freeze, attacks and guardrail tests run again on the final agent | done, 2026-12-06 |

Cut order if behind: 5 (keep only the grouping), the number of NumPy apps in 4, 3. Never cut 6.

## Schedule

| Date | Target |
|---|---|
| 12-03 | Work 1 |
| 12-04 | Work 2 and 3 |
| 12-05 | Work 4 |
| 12-06 | Work 5, attack rerun, rules for 6. **Feature freeze in the evening**, evaluation overnight |
| 12-07 | Read results, fix only what breaks the demo, update report and README |
| 12-08 | Code walkthrough, slides, demo recording |
| 12-09 | PROCESS_LOG, final check, submit |
