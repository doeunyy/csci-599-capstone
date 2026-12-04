"""Record what an application does, and compare it in another environment. Used by the agent and by the scanner."""
from app.execution import sandbox_client as sandbox
from app.execution.coverage import synthesize
from app.execution.fingerprint import compare, split_drift
from app.execution.variants import expand
from app.memory.experience_store import signature


def widen(files: dict[str, str], calls: list[dict]) -> list[dict]:
    """Recorded calls, inputs derived from them, and guesses for functions no call reaches."""
    return expand(calls) + synthesize(files, calls)


def stable_baseline(env: dict, files: dict[str, str], corpus: list[dict], recorded: list[dict]) -> tuple[dict, list[dict]]:
    """(observed outcome per call without what differs between two identical runs, the calls to repeat after an upgrade)

    Clocks and random ids differ between identical runs. Calls that hang or take long are not repeated at all.
    """
    first = {k: v for k, v in sandbox.profile(env, files, corpus).items() if not v.get("slow")}
    if not first:
        raise RuntimeError("baseline capture failed; refusing to continue without a fingerprint")
    corpus = [c for c in corpus if c["id"] in first]
    again = sandbox.profile(env, files, corpus)
    calls, known = {c["id"]: c["call"] for c in corpus}, {c["call"] for c in recorded}
    # A guessed call that already failed on the original application says nothing about its behavior.
    return {k: v for k, v in first.items() if again.get(k) == v and (calls[k] in known or v["exception"] is None)}, corpus


def differences(baseline: dict, observed: dict, recorded: list[dict]) -> tuple[list[dict], list[dict]]:
    """(differences that block an upgrade, changed failures of invalid inputs)"""
    drift, failures = split_drift(compare(baseline, observed), baseline, {c["id"] for c in recorded})
    return [{**d, "signature": signature(d)} for d in drift], failures
