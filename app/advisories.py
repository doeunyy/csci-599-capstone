"""Known vulnerabilities of installed packages, from the public OSV database. Only package names and versions are sent."""
import httpx
from packaging.version import InvalidVersion, Version

API = "https://api.osv.dev/v1/query"


def _fixed(vulnerability: dict, name: str, version: str) -> str:
    """The first release after `version` that no longer has the vulnerability, or an empty string."""
    found = []
    for affected in vulnerability.get("affected", []):
        if affected.get("package", {}).get("name", "").lower() != name:
            continue
        for limits in affected.get("ranges", []):
            for event in limits.get("events", []) if limits.get("type") == "ECOSYSTEM" else []:
                try:
                    if "fixed" in event and Version(event["fixed"]) > Version(version):
                        found.append(Version(event["fixed"]))
                except InvalidVersion:
                    continue
    return str(min(found)) if found else ""


def summarize(data: dict, name: str, version: str) -> list[dict]:
    """One entry per vulnerability. Databases publish the same one under several names."""
    found, seen = [], set()
    for v in sorted(data.get("vulns", []), key=lambda v: not v["id"].startswith("GHSA")):  # GitHub's entries carry a severity
        names = {v["id"], *v.get("aliases", [])}
        if not v.get("withdrawn") and not names & seen:
            seen |= names
            found.append({"id": next((n for n in sorted(names) if n.startswith("CVE")), v["id"]), "source": v["id"], "summary": (v.get("summary") or "")[:160],
                          "severity": (v.get("database_specific") or {}).get("severity", "").lower(), "fixed": _fixed(v, name, version)})
    return found


def advisories(name: str, version: str) -> list[dict]:
    response = httpx.post(API, json={"package": {"name": name, "ecosystem": "PyPI"}, "version": version}, timeout=30)
    response.raise_for_status()
    return summarize(response.json(), name, version)


def secure_version(found: list[dict]) -> str:
    """The lowest version without any of these vulnerabilities, or an empty string when one has no fix."""
    fixes = [a["fixed"] for a in found]
    return str(max(map(Version, fixes))) if fixes and all(fixes) else ""


def advice(upgrade: dict) -> str:
    """How an upgrade can remove the known vulnerabilities: "safe", "partial", "migrate", or "" when that is impossible."""
    secure = secure_version(upgrade["advisories"])
    if not secure or Version(upgrade["to_version"]) < Version(secure):
        return ""
    if upgrade["outcome"] not in ("breaks tests", "changes behavior silently"):
        return "safe"
    return "partial" if upgrade["last_same"] and Version(upgrade["last_same"]) >= Version(secure) else "migrate"
