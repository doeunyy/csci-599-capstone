"""Record what an application does, and compare it in another environment. Used by the agent and by the scanner."""
import time

from app.execution import sandbox_client as sandbox
from app.execution.coverage import synthesize
from app.execution.fingerprint import compare, split_drift
from app.execution.optional_inputs import fill
from app.execution.variants import expand
from app.execution.violations import violate
from app.memory.experience_store import signature


MAX_PASSES = 8
PAUSE_S = 1.1  # times are often given in seconds, so two runs within the same second would hide that a result contains one


def widen(files: dict[str, str], calls: list[dict]) -> list[dict]:
    """Recorded calls, inputs derived from them, optional inputs they leave out, records that break one declared rule,
    and guesses for functions no call reaches."""
    return expand(calls) + fill(files, calls) + violate(files, calls) + synthesize(files, calls)


def stable_baseline(env: dict, files: dict[str, str], corpus: list[dict], recorded: list[dict]) -> tuple[dict, list[dict]]:
    """(observed outcome per call without what differs between two identical runs, the calls to repeat after an upgrade)

    Clocks and random ids differ between identical runs. Calls that hang or take long are not repeated at all.
    """
    first, again, settled = {}, {}, False
    for attempt in range(MAX_PASSES):  # leaving out one call that hangs can make another one hang
        if attempt:
            time.sleep(PAUSE_S)
        first, again = again, {k: v for k, v in sandbox.profile(env, files, corpus).items() if not v.get("slow")}
        if not again:
            raise RuntimeError("baseline capture failed; refusing to continue without a fingerprint")
        finished = len(again) == len(corpus)
        if finished and settled:
            break
        settled = finished
        corpus = [c for c in corpus if c["id"] in again]
    calls, known = {c["id"]: c["call"] for c in corpus}, {c["call"] for c in recorded}
    # A guessed call that already failed on the original application says nothing about its behavior.
    return {k: v for k, v in first.items() if again.get(k) == v and (calls[k] in known or v["exception"] is None)}, corpus


def observe(env: dict, files: dict[str, str], corpus: list[dict], baseline: dict) -> dict:
    """Outcome per call after an upgrade. Calls that did not finish get a second chance alone: a busy machine is not a difference."""
    seen = sandbox.profile(env, files, corpus)
    missing = [c for c in corpus if c["id"] in baseline and c["id"] not in seen]
    if seen and missing:
        seen |= sandbox.profile(env, files, missing)
    return seen


def differences(baseline: dict, observed: dict, recorded: list[dict]) -> tuple[list[dict], list[dict]]:
    """(differences that block an upgrade, changed failures of invalid inputs)"""
    drift, failures = split_drift(compare(baseline, observed), baseline, {c["id"] for c in recorded})
    return [{**d, "signature": signature(d)} for d in drift], failures
