# TraceLock — Implementation Plan (Phase 1 / Phase 2)

Deadline: **2026-12-09**. Today: 2026-12-02. Solo.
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

## Phase 2 scope (only if Phase 1 is frozen and green)

1. NumPy 1.x → 2.x fixtures (4) — scalar repr, NEP 50 promotion, removed aliases (reproduce first)
2. Evaluation dashboard page in the UI
3. More runs (5 per config) for tighter variance
4. Pandas 1.x → 2.x fixtures
5. SQLAlchemy 1.4 → 2.x (cut first; needs a DB)

## Schedule

| Date | Target |
|---|---|
| 12-02/03 | M1 vertical slice: 1 fixture, baseline fingerprint, upgrade, drift detected, one repair, LLM chosen |
| 12-04 | M2: full self-correction loop, SQLite memory, HITL + trusted patch applier |
| 12-05 | M3: sandbox hardening, policy engine, 4 real attacks — **feature freeze end of day** |
| 12-06 | M4: 8 fixtures, harness, baseline + repeated runs |
| 12-07 | Report, README + Capability-to-Code Map, slides |
| 12-08 | Demo recording, PROCESS_LOG, final check against rubric |
| 12-09 | Buffer / submit |

Cut order if behind: Phase 2 entirely → History page → fixtures 8 → 6 → runs 3 → 2 (never below 2; never drop attacks or any of F1–F3).
