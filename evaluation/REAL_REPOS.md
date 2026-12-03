# Rules for the real-repository evaluation

Written on 2026-12-03, before any candidate repository was examined and before any agent ran on one.

**Question.** On real code whose maintainers migrated it from Pydantic 1 to 2, does TraceLock keep more of the behavior that
the maintainers' tests check than an agent that only sees the repository's tests?

**Selecting repositories.** `evaluation/real_repos.py` searches GitHub for commits whose message mentions the migration. Candidates
are tried in an order fixed by a hash of the repository name. The first five that meet every condition are used:

1. Public Python repository with an MIT, BSD or Apache license, one package and a `tests` folder. Not `geojson-pydantic`, which was used for development.
2. The commit removes the limit to Pydantic 1. "Before" is its parent.
3. Before: at least 20 tests pass on Pydantic 1.10.27 and at most 10% fail.
4. After: at least 20 of the maintainers' tests pass on their own code with Pydantic 2.14.4 and at most 10% fail.
5. Upgrading Pydantic without changing code breaks at least one of those tests.
6. At most 150,000 characters of application code. At least 10 calls can be recorded from the visible tests.

No condition involves an agent or a model.

**Visible tests.** The agent gets about 25% of the original test functions, chosen by a hash of their name. This imitates a project with few tests.

**Grading.** Test functions from the maintainers' suite after the migration that existed under the same name before it and pass on the
maintainers' own code. New features are therefore not graded.

**Configurations.** B0 upgrade only (1 run), B2 test-driven agent, TraceLock without memory, TraceLock with memory. Three repeats each.

**Metrics.** Primary: share of graded tests that pass. Also: runs where all pass, runs reported as successful that are not, cost, time.
"Reported as successful" means waiting for approval after passing verification. A result marked "not verified" is not a claim of success.

**Limits.** Evaluation stops starting new runs when the model has cost $5. Missing runs are reported as missing, not dropped.

**Freeze.** Every result stores a hash of `app/` and `runner/`. The agent does not change after the first run on these repositories.
The result is published whatever it is.

## Amendments

- 2026-12-03, before any agent ran: the first pass over 712 candidates accepted none. The check of condition 2 treated limits such as `^2.0`
  as limits to Pydantic 1. The check was fixed. The conditions and the order of candidates did not change.
- 2026-12-03, before any agent ran: the second pass also accepted none. Commits found by message were mostly personal projects or partial
  changes. Candidates now come from a search for repositories that mention Pydantic (10 to 3000 stars, same licenses). The migration is
  the change in which the limit to Pydantic 1 disappears from the manifest, taken as a whole pull request. "Before" is that change's parent.
  Conditions 1 to 6 did not change.
- 2026-12-03, before any agent ran: the third pass examined 208 repositories and accepted 3. Many others failed only because the sandbox could
  not build or start them. Environment building was fixed (optional packages may be missing, data files are kept, package metadata exists).
  The same 208 repositories are examined again in the same order, with the same conditions.
