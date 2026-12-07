import pytest

from app.execution import behavior


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(behavior, "PAUSE_S", 0)
