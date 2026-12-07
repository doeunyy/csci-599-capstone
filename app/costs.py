"""What every model call costs, and a weekly budget that code enforces before each call."""
import time
from contextvars import ContextVar
from pathlib import Path

from app import llm
from app.db import connect

SCHEMA = """
CREATE TABLE IF NOT EXISTS model_calls (
    id INTEGER PRIMARY KEY, at REAL NOT NULL, purpose TEXT NOT NULL, project TEXT NOT NULL, run_id TEXT NOT NULL,
    model TEXT NOT NULL, input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL, usd REAL NOT NULL
)"""
WEEK_S = 7 * 24 * 3600

work: ContextVar[tuple[str, str, str]] = ContextVar("work", default=("Other", "", ""))  # (purpose, project, run)


class Costs:
    def __init__(self, db_path: Path, weekly_budget: float):
        self.db_path, self.weekly_budget = db_path, weekly_budget
        with connect(db_path) as db:
            db.execute(SCHEMA)

    def allow(self) -> None:
        """Called before every model call. Calls that already run are not cut off, so the last one can exceed the budget a little."""
        if (spent := self.spent(WEEK_S)) >= self.weekly_budget:
            raise llm.ModelUnavailable(f"The weekly model budget is used up (${spent:.2f} of ${self.weekly_budget:.2f}). "
                                       "Raise MODEL_BUDGET_USD or wait, then send the patch back to the agent.")

    def record(self, usage: dict) -> None:
        with connect(self.db_path) as db:
            db.execute("INSERT INTO model_calls (at, purpose, project, run_id, model, input_tokens, output_tokens, usd) VALUES (?,?,?,?,?,?,?,?)",
                       (time.time(), *work.get(), usage["model"], usage["input_tokens"], usage["output_tokens"], llm.price(usage)))

    def spent(self, seconds: float) -> float:
        with connect(self.db_path) as db:
            return db.execute("SELECT COALESCE(SUM(usd), 0) FROM model_calls WHERE at>?", (time.time() - seconds,)).fetchone()[0]

    def sessions(self) -> list[dict]:
        """One row per migration, and per project for other work, the newest first."""
        with connect(self.db_path) as db:
            return [dict(r) for r in db.execute(
                "SELECT MIN(at) AS at, purpose, project, run_id, COUNT(*) AS calls, SUM(input_tokens) AS input_tokens,"
                " SUM(output_tokens) AS output_tokens, SUM(usd) AS usd FROM model_calls GROUP BY purpose, project, run_id ORDER BY at DESC")]

    def summary(self) -> dict:
        migrations = [s["usd"] for s in self.sessions() if s["run_id"]]
        return {"week": self.spent(WEEK_S), "total": self.spent(float("inf")), "budget": self.weekly_budget,
                "migrations": len(migrations), "per_migration": sum(migrations) / len(migrations) if migrations else 0}
