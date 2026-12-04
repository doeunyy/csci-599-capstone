"""Open a pull request for an approved patch. Called only after a reviewer asks for it; the agent has no access to this module."""
import re

import httpx

from app.execution.changes import describe

SOURCE = re.compile(r"https://github\.com/([\w-]+)/([\w.-]+)/tree/([0-9a-f]{40})")
API = "https://api.github.com"


class PullRequestRefused(Exception):
    pass


def _plain(text: str) -> str:
    """Repository text must not mention people or add formatting in a pull request."""
    return re.sub(r"[^\w .,:()/<>=+-]", "", text)[:120]


def report(spec: dict, events: list[dict], tests_changed: list[str]) -> str:
    """What a maintainer needs to judge the upgrade, from the recorded trace."""
    baseline = next((e for e in events if e["event"] == "baseline"), {"observations": {}, "not_observed": []})
    checks = [e for e in events if e["event"] == "verify"]
    accepted = [(text, field) for e in events if e["event"] == "reviewed" for text, field in e["accepted"]]
    first, last = (checks[0], checks[-1]) if checks else ({"drift": [], "tests_passed": True}, {"drift": [], "tests_passed": True, "warnings": []})
    lines = [
        f"Upgrades **{spec['dependency']}** from {spec['from_version']} to {spec['to_version']}"
        + "".join(f", together with {n} {v}" for n, v in spec.get("together", {}).items()) + ".", "",
        "| Check | Upgrade only | This pull request |", "|---|---|---|",
        f"| Repository tests | {'pass' if first['tests_passed'] else 'fail'} | {'pass' if last['tests_passed'] else 'fail'} |",
        f"| Inputs that behave differently, of {len(baseline['observations'])} compared | {len({d['case'] for d in first['drift']})} | {len({d['case'] for d in last['drift']})} |", ""]
    if checks and first["drift"]:
        kinds = sorted({describe(d["signature"]) for d in first["drift"]})
        lines += ["**The upgrade alone would have changed:**", *(f"- {_plain(k)}" for k in kinds[:8]), ""]
    if accepted:
        lines += ["**Accepted by the reviewer:**", *(f"- {_plain(t)}" + (f" (field {_plain(f)})" if f else "") for t, f in accepted), ""]
    if last.get("warnings"):
        lines += [f"Invalid inputs fail differently in {len(last['warnings'])} ways. Check code that reads error details.", ""]
    if baseline["not_observed"]:
        lines += [f"Not compared, because nothing calls them: {', '.join(_plain(n) for n in baseline['not_observed'][:12])}.", ""]
    if tests_changed:
        lines += [f"Changed tests (syntax only, no assertions): {', '.join(_plain(t) for t in tests_changed)}.", ""]
    return "\n".join([*lines, "Prepared by TraceLock and approved by a person. The comparison is evidence about the inputs it ran, not a proof."])


def open_pull_request(token: str, source: str, patch: dict, branch: str, title: str, body: str, client: httpx.Client | None = None) -> str:
    """Commit exactly the approved files on a new branch, open the pull request and return its address."""
    match = SOURCE.fullmatch(source or "")
    if not match or not token:
        raise PullRequestRefused("this project was not imported from GitHub" if token else "set GITHUB_TOKEN in .env to open pull requests")
    owner, name, commit = match.groups()
    web = client or httpx.Client(base_url=API, timeout=60)
    web.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})

    def call(method: str, path: str, **data) -> dict:
        response = web.request(method, f"/repos/{owner}/{name}{path}", json=data or None)
        if response.status_code >= 400:
            raise PullRequestRefused(f"GitHub refused ({response.status_code}): {str(response.json().get('message', ''))[:200]}")
        return response.json()

    repository = call("GET", "")
    if not repository.get("permissions", {}).get("push"):
        raise PullRequestRefused("the token may not write to this repository. Import your own fork instead")
    tree = call("GET", f"/git/commits/{commit}")["tree"]["sha"]
    modes = {e["path"]: e["mode"] for e in call("GET", f"/git/trees/{tree}?recursive=1")["tree"] if e["type"] == "blob"}
    entries = [{"path": p, "mode": modes.get(p, "100644"), "type": "blob", "content": text} for p, text in patch["files"].items()]
    new_tree = call("POST", "/git/trees", base_tree=tree, tree=entries)["sha"]
    new_commit = call("POST", "/git/commits", message=title, tree=new_tree, parents=[commit])["sha"]
    call("POST", "/git/refs", ref=f"refs/heads/{branch}", sha=new_commit)
    return call("POST", "/pulls", title=title, head=branch, base=repository["default_branch"], body=body)["html_url"]
