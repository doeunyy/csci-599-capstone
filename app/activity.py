"""What TraceLock did and when, also while nobody was looking. Sends an alert when a scheduled check finds something new."""
import os
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx

from app.db import connect
from app.github import plain

SCHEMA = """
CREATE TABLE IF NOT EXISTS activity (
    id INTEGER PRIMARY KEY, at REAL NOT NULL, kind TEXT NOT NULL, project TEXT NOT NULL, text TEXT NOT NULL,
    scheduled INTEGER NOT NULL, failed INTEGER NOT NULL, seconds REAL NOT NULL, alerted INTEGER NOT NULL DEFAULT 0
)"""
DAY_S = 24 * 3600
KEEP_S = 60 * DAY_S


def send_alert(text: str) -> bool:
    """Post to the webhook from the settings (Slack, Discord or compatible). Never raises."""
    address = os.environ.get("ALERT_WEBHOOK_URL", "")
    if not address:
        return False
    key = "content" if (urlparse(address).hostname or "").endswith("discord.com") else "text"
    try:
        return httpx.post(address, json={key: text[:1500]}, timeout=15).is_success
    except (httpx.HTTPError, httpx.InvalidURL):
        return False


class Activity:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        with connect(db_path) as db:
            db.execute(SCHEMA)
            db.execute("DELETE FROM activity WHERE at<?", (time.time() - KEEP_S,))

    def note(self, kind: str, project: str, text: str, scheduled: bool = False, failed: bool = False, seconds: float = 0, alert: bool = False) -> None:
        sent = alert and send_alert(f"TraceLock, {plain(project)}: {' '.join(plain(part) for part in text.split('; '))}")
        with connect(self.db_path) as db:
            db.execute("INSERT INTO activity (at, kind, project, text, scheduled, failed, seconds, alerted) VALUES (?,?,?,?,?,?,?,?)",
                       (time.time(), kind, project, text[:1000], scheduled, failed, seconds, sent))

    def recent(self, limit: int = 200) -> list[dict]:
        with connect(self.db_path) as db:
            return [dict(r) for r in db.execute("SELECT * FROM activity WHERE kind!='Guardrail' ORDER BY id DESC LIMIT ?", (limit,))]

    def refused(self, limit: int = 200) -> list[dict]:
        """Requests to the web page that a guardrail refused."""
        with connect(self.db_path) as db:
            return [dict(r) for r in db.execute("SELECT * FROM activity WHERE kind='Guardrail' ORDER BY id DESC LIMIT ?", (limit,))]

    def operation(self, days: int = 7) -> dict:
        """How reliably scheduled checks ran: how many, how many failed, and the longest pause between two."""
        with connect(self.db_path) as db:
            rows = [dict(r) for r in db.execute("SELECT at, failed FROM activity WHERE scheduled=1 AND at>? ORDER BY at", (time.time() - days * DAY_S,))]
        times = [r["at"] for r in rows]
        return {"days": days, "checks": len(rows), "failed": sum(r["failed"] for r in rows), "since": times[0] if times else 0,
                "longest_pause_s": max((b - a for a, b in zip(times, times[1:])), default=0)}
