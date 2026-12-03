"""One-time approval tokens bound to a run, an exact patch and a repository revision."""
import hashlib
import secrets
import time
from pathlib import Path

from app.db import connect

TTL_S = 15 * 60

SCHEMA = """
CREATE TABLE IF NOT EXISTS approval_tokens (
    token_sha256 TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    patch_sha256 TEXT NOT NULL,
    revision TEXT NOT NULL,
    expires_at REAL NOT NULL,
    used_at REAL
)"""


class ApprovalError(Exception):
    pass


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class ApprovalGate:
    def __init__(self, path: Path):
        self.path = path
        with connect(path) as db:
            db.execute(SCHEMA)

    def issue(self, run_id: str, patch_sha256: str, revision: str) -> str:
        token = secrets.token_urlsafe(32)
        with connect(self.path) as db:
            db.execute("DELETE FROM approval_tokens WHERE run_id=? AND used_at IS NULL", (run_id,))
            db.execute("INSERT INTO approval_tokens VALUES (?,?,?,?,?,NULL)",
                       (_hash(token), run_id, patch_sha256, revision, time.time() + TTL_S))
        return token

    def redeem(self, token: str, run_id: str, patch_sha256: str, revision: str) -> None:
        """Consume the token, or raise. A single UPDATE makes double use impossible."""
        with connect(self.path) as db:
            used = db.execute(
                "UPDATE approval_tokens SET used_at=? WHERE token_sha256=? AND run_id=? AND patch_sha256=?"
                " AND revision=? AND used_at IS NULL AND expires_at>?",
                (time.time(), _hash(token), run_id, patch_sha256, revision, time.time()),
            ).rowcount
        if not used:
            raise ApprovalError("approval token is invalid, expired, already used, or for a different patch or revision")
