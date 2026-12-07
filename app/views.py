"""Turns stored runs into what the pages show."""
import re
from datetime import UTC, datetime

from app.execution.changes import group


def brief(value, limit: int = 160) -> str:
    """One recorded value or outcome in a short readable form."""
    if isinstance(value, dict) and "exception" in value:
        value = f"{value['exception']}: {value.get('detail', '')}" if value["exception"] else value["output"]
    if isinstance(value, dict) and "dtype" in value:
        value = f"{value.get('value', value.get('values'))} ({value['dtype']})"
    text = str(value)
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def started(run: dict) -> str:
    return datetime.fromtimestamp(run["created_at"], UTC).strftime("%b %d, %H:%M UTC")


def prepare(events: list[dict]) -> list[dict]:
    """The trace with the differences of every check grouped by kind."""
    return [{**e, "groups": group(e["drift"])} if e["event"] == "verify" else e for e in events]


def progress(events: list[dict]) -> list[dict]:
    """One row per check, refused edit and reviewer decision."""
    rows, back = [], False
    for e in events:
        if e["event"] == "verify":
            label = f"Attempt {e['attempt']}" if e["attempt"] else "Version raised, code unchanged"
            rows.append({"label": "Checked again after your decision" if back else label,
                         "tests": e["tests_passed"], "differences": len(e["drift"]), "passed": e["passed"]})
            back = False
        elif e["event"] == "policy_rejected":
            rows.append({"label": f"Attempt {e['attempt']}", "note": f"Edit refused: {e['reason'][:140]}"})
        elif e["event"] == "not_repairable_here":
            rows.append({"label": f"Attempt {e['attempt']}", "note": "The agent says this cannot be repaired in the repository"})
        elif e["event"] == "nothing_to_change":
            rows.append({"label": f"Attempt {e['attempt']}", "note": "The agent has nothing more to change and asks you"})
        elif e["event"] == "reviewed":
            rows.append({"label": "Sent back by you", "note": e["instruction"] or ("Keep error codes and messages" if e.get("strict_errors") and not e["accepted"] else "") or f"{len(e['accepted'])} accepted, {len(e['kept'])} to keep"})
            back = True
    most = max((r.get("differences", 0) for r in rows), default=0)
    return [{**r, "width": round(100 * r["differences"] / most) if most and "differences" in r else 0} for r in rows]


def patch_files(diff: str) -> list[dict]:
    files = []
    for part in re.split(r"^(?=--- )", diff, flags=re.M)[1:]:
        lines = part.splitlines()
        body = lines[2:]
        files.append({"path": lines[1].removeprefix("+++ b/"), "lines": body,
                      "added": sum(x.startswith("+") for x in body), "removed": sum(x.startswith("-") for x in body)})
    return files


# Which code-enforced guardrail a refusal came from. Other refusals, such as text that was not found, are ordinary mistakes.
GUARDRAILS = [
    (r"outside the repository workspace", "Reads stay in the repository"),
    (r"tests are protected|only data classes|outside editable paths|path not allowed|escapes the workspace|is not a migration", "Tests and paths are protected"),
    (r"may not introduce|may not reach the system|may not change other packages", "Code a patch may not add"),
    (r"exceeds size limit", "Patch size limit"),
    (r"weekly model budget", "Weekly model budget"),
]


def guardrail(reason: str) -> str:
    return next((name for pattern, name in GUARDRAILS if re.search(pattern, reason)), "")


def refusals(runs: list[dict], trace) -> list[dict]:
    """What the guardrails refused inside migrations, the newest first. `trace` returns the events of a run."""
    found = []
    for run in runs:
        for e in trace(run["id"]):
            refused = e["event"] in ("policy_rejected", "model_unavailable") or e["event"] == "tool_call" and not e["allowed"]
            if refused and (name := guardrail(e.get("reason", ""))):
                found.append({"at": e.get("time", run["created_at"]), "guardrail": name, "project": run["project"], "run": run["id"],
                              "text": e["reason"] if e["event"] != "tool_call" else f"{e['tool']} {', '.join(map(str, e['args'].values()))}: {e['reason']}"})
    return sorted(found, key=lambda r: -r["at"])
