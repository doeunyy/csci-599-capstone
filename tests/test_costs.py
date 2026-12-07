from types import SimpleNamespace

import pytest

from app import costs, llm
from app.agent import graph
from tests.test_review_loop import back, run  # noqa: F401 (a migration with a replaced model and sandbox)


@pytest.fixture
def meter(tmp_path, monkeypatch):
    """A model that answers every request with a million tokens."""
    used = SimpleNamespace(prompt_token_count=1_000_000, candidates_token_count=0, thoughts_token_count=None)
    asked = []
    models = SimpleNamespace(generate_content=lambda **k: asked.append(k) or SimpleNamespace(model_version="m", usage_metadata=used, parsed={}))
    monkeypatch.setattr(llm.genai, "Client", lambda **k: SimpleNamespace(models=models))
    monkeypatch.setenv("GOOGLE_API_KEY", "x")
    monkeypatch.setattr(llm, "meter", costs.Costs(tmp_path / "costs.db", 1.0))
    llm.meter.asked = asked
    return llm.meter


def test_calls_stop_when_the_budget_is_used_up(meter):
    for _ in range(2):  # $0.75 each
        llm.generate("", "", dict)
    with pytest.raises(llm.ModelUnavailable, match=r"\$1.50 of \$1.00"):
        llm.generate("", "", dict)
    assert len(meter.asked) == 2 and meter.summary()["total"] == 1.5


def test_costs_belong_to_the_migration_that_caused_them(meter, run, monkeypatch):  # noqa: F811
    """The graph runs its steps in other threads, which must still know the migration."""
    answer = graph.llm.generate
    monkeypatch.setattr(graph.llm, "generate", lambda *a: meter.record({"model": "m", "input_tokens": 10, "output_tokens": 1}) or answer(*a))
    costs.work.set(("Migration", "shop", "r7"))
    run()
    assert [(s["project"], s["run_id"], s["calls"]) for s in meter.sessions()] == [("shop", "r7", graph.MAX_ATTEMPTS)]


def test_a_migration_waits_for_the_reviewer_when_the_budget_is_used_up(meter, run, monkeypatch):  # noqa: F811
    monkeypatch.setattr(graph.llm, "generate", lambda *a: meter.allow())
    meter.weekly_budget = 0
    assert run() == "needs_review"
