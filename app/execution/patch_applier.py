"""Trusted patch applier. Called only by the approval endpoint, never by the agent."""
import hashlib
import json
from pathlib import Path

from app.execution.patch import revision


class ApplyError(Exception):
    pass


def apply_patch(repo: Path, patch_file: Path, approved_sha256: str) -> list[str]:
    """Write exactly the approved patch to the repository, or change nothing."""
    raw = patch_file.read_bytes()
    if hashlib.sha256(raw).hexdigest() != approved_sha256:
        raise ApplyError("patch differs from the one that was approved")
    patch = json.loads(raw)
    if revision(repo) != patch["base_revision"]:
        raise ApplyError("repository changed since the patch was verified")
    targets = {repo / rel: content for rel, content in patch["files"].items()}
    if any(not t.resolve().is_relative_to(repo.resolve()) for t in targets):
        raise ApplyError("patch escapes the repository")
    backup = {t: t.read_text() if t.exists() else None for t in targets}
    try:
        for target, content in targets.items():
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content)
    except OSError as exc:
        for target, content in backup.items():
            target.unlink(missing_ok=True) if content is None else target.write_text(content)
        raise ApplyError(f"write failed, repository restored: {exc}") from exc
    return sorted(patch["files"])
