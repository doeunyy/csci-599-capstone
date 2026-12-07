# Rules for the upgrade scan of real repositories

Written on 2026-12-03, before any candidate repository was examined.

**Question.** When a real project upgrades one dependency and all its tests still pass, how often does its behavior change anyway?
No model is involved. The scanner of the app runs unchanged.

**Selecting repositories.** `evaluation/scan_eval.py` searches GitHub for Python repositories (MIT, BSD or Apache license, 30 to 3000 stars)
whose last change was between 2023-07 and 2025-06, so that their dependencies have newer releases. Candidates are tried in an order
fixed by a hash of the repository name. The first 12 that meet every condition are used:

1. The app's importer accepts the repository. Application code has at most 150,000 characters.
2. In an environment from the date of the last change, at least 10 tests pass and at most 10% fail.
3. At least 10 calls can be recorded from the tests.
4. At least two direct runtime dependencies have a newer release.

**What is measured.** Every direct runtime dependency is upgraded alone to its newest release. Each upgrade is safe, breaks tests, changes
behavior silently (tests pass, recorded behavior differs), or could not be checked.

**Checking the findings.** Every silent change is reproduced and labeled by reading the code, with the reason published:

- *real*: a result that a caller or user receives is different.
- *cosmetic*: only the text form of an object or an internal detail of another package is different.
- *false*: the difference does not come from the upgrade (random values, time, the sandbox).

The labels come from the AI assistant that wrote the scanner, so the examples are published for others to judge.

**Limits.** Only behavior that the projects' own tests call is compared, with inputs derived from those calls. Twelve repositories are a small sample.
The result is published whatever it is. Defects found in the scanner are fixed afterwards, and both results are reported.

## Amendments

- 2026-12-03, before any scan ran: the first pass examined 148 repositories and accepted none. Two that met the conditions were rejected by a
  defect: outside Docker Compose, the function that lists installed packages was called with one argument too many. It was fixed and the selection
  started again with the same candidates, order and conditions.
- 2026-12-03, before any scan ran: while testing another feature we saw that the sandbox missed two kinds of calls: functions that a package
  imports into its own namespace, and methods. It also gave up when one call never returned, and called an upgrade safe when nothing had been
  compared. All four were fixed. The 8 repositories rejected because too few calls could be recorded were examined again.
- 2026-12-03, before any scan ran: the 1,470 candidates gave 9 repositories. The next pages of the same searches were added. The conditions did not change.
- 2026-12-03, **after a first scan**: all 43 upgrades of the 9 repositories came out as safe. Checking why, we found that the recorded calls used only
  about a quarter of the upgraded packages. "Safe" was therefore often an empty statement. The scanner now measures which packages the compared calls
  run, and reports the others as "tests pass, not used by any compared call". The result of these repositories is published as round 1.

## Round 2: published packages

Written after round 1 and before any repository of round 2 was examined.

Random GitHub repositories rarely had tests that use their dependencies: 1,470 candidates gave 9. Round 2 therefore starts from the packages that are
installed most from PyPI (public list by Hugo van Kemenade), in an order fixed by a hash of the package name. Candidates have a latest release between
2023-07 and 2025-06, at least one runtime dependency and a GitHub address. Conditions 1 to 3 stay. Condition 4 becomes: at least one direct runtime
dependency with a newer release is used by 5 or more compared calls. The first 25 that meet them are used.

**Primary metric.** Of the upgrades whose package is used by compared calls and that keep all tests passing, the share that changes behavior.

**Amendment, 2026-12-03, before any scan of round 2.** Of the first 61 candidates one was accepted. A third were rejected only because the importer
expected tests in a top-level `tests` folder. It now also accepts tests inside the package, in `test`, or next to the code, and single-module projects.
The selection started again in the same order with the same conditions.

**Amendment, 2026-12-04.** The 35 projects were scanned again after each fix: `scan-packages-first` (one false alarm), `scan-packages`, `scan-packages-third`
(optional inputs added, ten false alarms caused by time limits) and `scan-packages-final`. One more run in between could not check four projects because of an
error in the fix for the time limits; its files were replaced by the final run. The selection of projects never changed.
