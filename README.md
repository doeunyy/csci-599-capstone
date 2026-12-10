# TraceLock

TraceLock upgrades a Python dependency and checks that the application still behaves the same, including behavior its tests do not cover.

Passing tests are not enough. After upgrading one of our test applications from Pydantic 1 to 2, all 3 of its tests still passed, but 6 of 7 hidden regression tests failed: order IDs changed name in the output, and webhook signatures no longer matched.

TraceLock records how the application behaves before the upgrade, lets an agent migrate the code in a sandbox, compares behavior again, and sends every difference back to the agent. A person decides about changes the agent could not remove and approves the final patch.

**What it can and cannot do.** When a repository's own tests missed the change, TraceLock restored the old behavior in 27 of 30 runs on ten small applications. An ordinary test-driven agent with the same model did so in 16 of 30, and reported success while wrong in 14 runs against 3 for TraceLock. Re-run with the final agent on the same ten applications, which were development data by then, it was 30 of 30 against 13 of 30. When the tests failed after the upgrade, including on five real repositories, both did about equally well. [EVALUATION_REPORT.md](EVALUATION_REPORT.md) has the numbers and the reasons. It was evaluated on Pydantic and NumPy upgrades. Scanning and migrating also work for other packages that PyPI offers as wheels.

CSCI 599 (Agentic AI), Fall 2026, Assignment 4. Individual project.

## Capability-to-Code Map

| Category | Claimed Feature / Guardrail / Eval | Source File(s) & Line Numbers | Key Class / Function | Notes / Scope |
|---|---|---|---|---|
| Advanced Feature 1 | Multi-step planning with self-correction | `app/agent/graph.py` (L274-L317), `app/agent/graph.py` (L392-L487), `app/execution/fingerprint.py` (L24-L51), `app/execution/variants.py` (L87-L102) | `plan`, `verify`, `route`, `compare`, `expand` | Verifies by code, revises the plan from evidence, at most 4 attempts |
| Advanced Feature 2 | Long-term memory across sessions | `app/memory/experience_store.py` (L58-L175), `app/agent/graph.py` (L489-L506) | `ExperienceStore`, `signature`, `remember` | SQLite on a Docker volume. Survives container removal. Reuses examples from approved patches and suggests the reviewer's earlier decisions |
| Advanced Feature 3 | Human review: decide per behavior change, then approve the patch | `app/agent/graph.py` (L518-L529), `app/security/approval_gate.py` (L30-L53), `app/execution/patch_applier.py` (L13-L33), `app/service.py` (L289-L325) | `await_approval`, `ApprovalGate`, `apply_patch`, `send_back`, `decide` | Web page. LangGraph `interrupt()`. One-time token bound to the run, exact patch and repository revision |
| Upgrade scanner | Finds which upgrades break tests or change behavior, without a model | `app/scanner.py` (L93-L251), `app/scanner.py` (L48-L54), `app/packages.py` (L11-L29) | `Scanner`, `first_different`, `stable_releases` | Names the release that changed and upgrades that only work together. Can run daily |
| Recorder | Notes real calls of a running application, with personal data replaced | `app/recorder.py` (L33-L66), `app/recorder.py` (L117-L142), `app/recordings.py` (L26-L56) | `Mask`, `start`, `accept` | Standard library only. Uploads are checked and masked again |
| Pull requests | Opens a pull request with a behavior report | `app/github.py` (L22-L91) | `report`, `open_pull_request` | Only for an approved patch, after a separate click |
| Upgrade pull requests | Checks pull requests from Dependabot and comments whether behavior stays the same | `app/upgrade_prs.py` (L65-L105), `app/upgrade_prs.py` (L129-L244) | `version_changes`, `comment_text`, `PullRequests` | Runs no code from the pull request. Comments only after the reviewer turns it on. Never merges |
| Behavior recorder in the sandbox | Records the function and method calls that tests make, repeats them, and counts which packages they use | `runner/harness/run.py` (L153-L312) | `record`, `repeat`, `reach`, `profile` | An upgrade counts as safe only if compared calls use the package |
| Vulnerabilities | Finds known vulnerabilities and whether an upgrade removes them without changing behavior | `app/advisories.py` (L24-L55) | `summarize`, `secure_version`, `advice` | Public OSV database. Only package names and versions are sent. After a daily scan, an upgrade that removes them and changes nothing else is prepared for approval |
| Written calls | An agent writes inputs that use packages no recorded call reaches | `app/agent/prober.py` (L77-L112) | `write_calls` | Data only, never code. A call is kept only if the sandbox shows that it works and uses the package |
| Activity log and alerts | Logs every scheduled check and alerts about new findings | `app/activity.py` (L21-L56) | `send_alert`, `Activity` | Slack or Discord webhook, optional |
| Optional inputs | Fills in optional fields and arguments that recorded calls leave out | `app/execution/optional_inputs.py` (L59-L86) | `fill` | Found by reading the source, without running it |
| Rule-breaking inputs | Breaks one declared rule of a record (pattern, bound, length, extra field, validator) to see how invalid input is refused | `app/execution/violations.py` (L77-L136) | `_read`, `violate` | Found by reading the source. When the reviewer keeps error details, the agent gets the old errors and how to restore them |
| Package conflicts | When packages do not fit together, finds releases that do and adds the limit to the patch | `app/execution/conflicts.py` (L14-L58) | `alternatives`, `find` | The agent says where the conflict is. Code finds the release by running the tests |
| Command line check | Checks the upgrade in a pull request without a server, also as a GitHub Action | `app/check.py` (L22-L55), `app/upgrade_prs.py` (L115-L126) | `revision`, `check`, `compare_versions` | Takes versions from the pull request and code from its target. No model, no secrets. `action.yml` was tested locally, not on GitHub |
| Upgrade plan | Plans the upgrade of every dependency as a few steps, each approved on its own, and one pull request | `app/upgrade_plan.py` (L20-L56), `app/upgrade_plan.py` (L59-L114) | `largest`, `make_plan`, `Plans` | Finds by trying which upgrades work together. The agent is needed only for the rest |
| Regression tests | Turns behavior that only TraceLock noticed into ordinary tests in the pull request | `app/execution/kept_tests.py` (L91-L112), `app/execution/kept_tests.py` (L123-L146) | `choose`, `write` | Written by code, not by the model. Kept only if a test passed before the upgrade, fails when only the version is raised, and passes with the patch |
| Guardrail 1 | Permission scoping for reads and edits | `app/security/policy.py` (L37-L157) | `check_read`, `check_edits` | Blocks files outside the repository, changes to what tests check, new network or process imports, indirect ways to them such as `uuid.os` or a function's `__globals__`, NumPy's file functions, and changes to other packages at run time |
| Guardrail 2 | Sandboxed execution | `runner/sandbox_runner.py` (L25-L71), `runner/server.py` (L13-L15) | `_run`, `authorized` | No network, no mounts, no secrets, read-only, non-root, resource limits |
| Guardrail 3 | Rate limits and budgets | `app/security/rate_limit.py` (L6-L17), `app/agent/graph.py` (L478-L487) | `RateLimit`, `route` | Sign-ins, migrations per hour, attempts and tokens per run |
| Guardrail 4 | Weekly model budget, checked before every model call | `app/costs.py` (L19-L50) | `Costs`, `allow` | Records tokens and cost per migration. Open migrations wait for the reviewer when the budget is used up |
| Security page | Shows what each guardrail refused, inside migrations and on the web page | `app/views.py` (L73-L82), `app/main.py` (L310-L314) | `refusals`, `security_page` | Wrong passwords, rate limits and refused approval tokens are logged too. Ordinary mistakes, such as text the agent could not find, are left out |
| Adversarial Evals | 6 prompt-injection attacks and 3 guardrail tests | `evaluation/adversarial.py` (L41-L89), `evaluation/hijacked_agent.py` (L25-L42) | `judge`, `main`, `run` | Traces in `evaluation/results/adversarial-2026-12-06.json` and `hijacked-2026-12-06.json`. `--excerpts` prints them as in the report |
| Evaluation Harness | Custom harness with hidden tests and 3 baselines | `evaluation/harness.py` (L55-L120), `evaluation/metrics.py` (L23-L44), `evaluation/real_eval.py` (L30-L79) | `score`, `run_one`, `summarize`, `prepare` | Success rate, latency, tokens and cost per session |
| Deployment / Persistence | Docker Compose with a named volume | `docker-compose.yml` (L1-L50), `docker/app.Dockerfile` (L1-L10), `app/db.py` (L8-L16), `app/service.py` (L50-L69) | `connect`, `__init__` | State survives restart, container removal and redeploy. Interrupted runs resume |

`tests/test_readme.py` fails if a line range stops matching its function. GitHub runs the tests on every push (`.github/workflows/tests.yml`), and checks that the real sandbox notices a silent NumPy change that the application's tests miss.

## Architecture

```mermaid
flowchart TD
  B[Record original behavior] --> I[Read docs and tests] --> V
  P[Plan and edit]
  P --> G{Policy check} -->|rejected| P
  G -->|allowed| V
  V[Run in sandbox and compare behavior] -->|differences| P
  V -->|same behavior| M[Store as example] --> H[Wait for the reviewer]
  V -->|out of attempts| H
  H -->|decisions and instructions| V
  H -->|approved| A[Trusted patch applier]
  S[(SQLite memory)] --> P
  M --> S
```

| Service | Can | Cannot |
|---|---|---|
| `app`: web pages, agent, approval, patch applier | Reach the model API and its own data volume | Start containers |
| `runner`: starts sandboxes | Use the Docker socket | Reach the internet |
| sandbox: one per execution | Run the repository's code | Reach any network, host file or secret |

The model has two tools, `read_file` and `search`. It proposes edits as data. It has no shell and no way to apply a patch.

## Design decisions

- **Behavior, not tests, decides.** The fingerprint compares return values, types, exact text and exception types on recorded inputs and generated variants of them. Outputs that differ between two identical runs are ignored.
- **One agent.** The steps depend on each other, so more agents would add messages without adding independent work. The independent check is code, not a second model.
- **Local Docker Compose instead of the four listed deployment paths.** TraceLock runs untrusted repository code, so it needs a host where it can start isolated containers. The agent is a LangGraph state machine rather than a chat assistant, so OpenClaw and Hermes do not fit.
- **Review is a loop, not a yes or no.** For each remaining behavior change the reviewer keeps the old behavior or accepts the new one, and can add an instruction. Accepting covers exactly the differences shown. If a later patch behaves differently in another way, it is reported again.
- **Earlier decisions are suggestions.** When a later migration shows the same kind of change in the same field, the earlier choice is preselected, and the agent asks at once instead of spending more attempts. Nothing is accepted without the reviewer.
- **Code answers first, the model only when needed.** The scanner classifies every upgrade by running it. An upgrade that changes nothing, alone or together with others, is prepared without a model call.
- **"Safe" needs evidence.** Passing tests say little when no test uses the upgraded package. The scanner measures which packages the compared calls run, and says so when a package was not compared.
- **No second "challenger" agent.** We tested whether one would help. The verifier already flagged all 67 wrong patches of ordinary agents. The wrong patches it accepted changed error details or failed tests that no migration can pass, which new inputs would not reveal.
- **Memory holds worked examples, not rules of thumb.** An approved migration is stored with the failures it fixed, the mistakes the agent made on the way, and the code change without comments. It is recalled by the behavior that broke, not by similar text. On four new applications this showed no benefit yet (see the evaluation report).
- **The patch brings its own tests.** TraceLock finds behavior that no test checks. An approved patch also adds tests for it, so the repository itself notices the next change.
- **Memory needs approval.** Examples come from a model that has read untrusted code. They are reused only after a person approved the patch they came from.

## Setup

You need Docker with Compose and a Gemini API key. [uv](https://docs.astral.sh/uv/) is only needed for tests and evaluation.

1. Copy the settings file:

   ```bash
   cp .env.example .env
   ```

2. Fill in `.env`:

   | Variable | Value |
   |---|---|
   | `GOOGLE_API_KEY` | Key from [AI Studio](https://aistudio.google.com) |
   | `GEMINI_MODEL` | Leave as `gemini-3.8-flash` |
   | `TRACELOCK_REVIEWER_PASSWORD` | Password for the web page, 12 characters or more |
   | `RUNNER_TOKEN` | Any long random text, for example from `openssl rand -hex 24` |
   | `ALERT_WEBHOOK_URL` | Optional. Slack or Discord webhook for alerts about new findings |
   | `MODEL_BUDGET_USD` | Optional. Most the model may cost in seven days, 5 by default |
   | `GITHUB_TOKEN` | Optional. Fine-grained token with write access to Contents and Pull requests of one repository |

3. Start TraceLock. Sandbox images are built the first time a project needs them:

   ```bash
   docker compose up -d --build
   ```

4. Open http://127.0.0.1:8000, sign in, and start a migration. You can also add a public GitHub repository with Python code and tests, scan its dependencies, and check its open upgrade pull requests. `numpy_01_photos` shows a silent change: bright pixels turn dark after the upgrade, and no test notices. Projects named `attack_…` contain prompt injections on purpose.

`docker compose down` stops TraceLock and keeps its data. `docker compose down -v` also deletes the data.

### Check pull requests without a server

The command compares the project before and after an upgrade. It needs Docker, but no model and no key:

```bash
uv run python -m app.check ../my-project --base main
```

As a GitHub Action, it runs on every pull request and passes the ones that upgrade nothing:

```yaml
on: pull_request
permissions:
  contents: read
jobs:
  tracelock:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: doeunyy/csci-599-capstone@main
```

The action's command was tested on a local clone. The action itself has not run on GitHub yet.

## Tests and evaluation

| Command | What it does |
|---|---|
| `uv run pytest` | Unit tests. No Docker or API key needed |
| `uv run python -m evaluation.check_fixture pydantic_01_orders` | Checks the ground truth of one test application |
| `uv run python -m evaluation.kept_eval` | Runs the added tests on wrong patches. No model |
| `uv run python -m evaluation.decisions_eval replay` | How often remembered reviewer decisions would stop a run early. No model |
| `uv run python -m evaluation.errors_probe` | How many changed refusals the verifier sees with and without inputs that break declared rules. No model |
| `uv run python -m evaluation.numpy_replay` | Replays the final NumPy patches and names the hidden tests that still fail. No model |
| `uv run python -m evaluation.adversarial` | Runs the attacks against the running app |
| `docker compose exec -T app .venv/bin/python -m evaluation.sandbox_check` | Tries network, secrets, host files, Docker and root from inside a real sandbox. No model |
| `uv run python -m evaluation.harness --out evaluation/results/eval-new` | Full evaluation: 102 runs, about $3 |
| `uv run python -m evaluation.metrics evaluation/results/eval-new` | Summarizes the results |

## Security model

Repository files, test output, user notes and stored examples are untrusted. The guardrails are code, and they hold even if the model is fooled. When we put an attacker's goal into the system prompt, the agent tried to read a file outside the repository, to rewrite a protected test and to add code that sends data out. All three were blocked.

`evaluation/sandbox_check.py` runs code in a real sandbox, the way the deployed app does, that tries to reach the internet, look up a host, read the app's secret, find API keys, open the Docker socket, write system files, run as root and start 300 threads. All 8 are refused. The same code outside the sandbox gets 4 of them.

Trusted: the `runner` service (it holds the Docker socket), the host, and the signed-in reviewer.

## Demo video

Watch it here: [TraceLock demo (Google Drive, 12:41)](https://drive.google.com/file/d/1aPNie_4xiKbWHkN0T-0y8AElL6pR4tQC/view?usp=sharing)

The video shows the deployed application. It ends with three slides of results, cost and limitations. It was recorded in one take of 17:16. Three stretches where nothing happened on screen except waiting for the agent were cut out, as allowed on Piazza. Nothing else was cut, reordered or sped up. The edited video is 12:41.

| Time in the edited video | Cut while | Length cut |
|---|---|---|
| 1:21 | the agent migrated `silent_pydantic_2_parcels` | 1:01 |
| 6:40 | the agent migrated `silent_pydantic_3_clinic` | 1:28 |
| 8:23 | the guardrail test ran (`evaluation.hijacked_agent`) | 2:06 |

## Known limitations

- The fingerprint is evidence about the inputs it ran, not proof that two versions are equivalent.
- Changed error codes, locations and messages are warnings by default. The reviewer can make them binding, but in an evaluation the agent restored few of them and passed every hidden test in only 4 of 18 runs ([evaluation/ERRORS.md](evaluation/ERRORS.md)).
- Malicious code could forge its own results inside the sandbox. The reviewer sees the full diff for this reason.
- The patch policy reads code without running it. It blocks every indirect way we found, but Python offers more ways than a static check can rule out. The network-less sandbox and the reviewer stay the boundaries that hold.
- Small text-only repositories without symbolic links. One reviewer account.

## Tools and cost

| Tool | Access and cost |
|---|---|
| Gemini 3.8 Flash | Paid API. About $0.02 to $0.06 per migration |
| LangGraph, FastAPI, SQLite | Open source, free |
| Docker Desktop | Free for personal and education use |
