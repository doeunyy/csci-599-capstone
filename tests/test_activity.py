"""The log of what happened, and alerts about new findings."""
import httpx
import pytest

from app import activity
from app.activity import Activity


@pytest.fixture
def sent(monkeypatch):
    posts = []
    monkeypatch.setattr(activity.httpx, "post", lambda url, json, timeout: posts.append((url, json)) or httpx.Response(204))
    return posts


@pytest.mark.parametrize("address, key", [("https://discord.com/api/webhooks/1", "content"), ("https://hooks.slack.com/services/1", "text"),
                                          ("https://evil.example/?discord.com", "text")])
def test_alerts_use_the_format_of_the_service(tmp_path, monkeypatch, sent, address, key):
    monkeypatch.setenv("ALERT_WEBHOOK_URL", address)
    log = Activity(tmp_path / "a.db")
    log.note("Dependency scan", "shop", "numpy 2.0 breaks tests; @everyone `x`", scheduled=True, alert=True)
    assert sent == [(address, {key: "TraceLock, shop: numpy 2.0 breaks tests everyone x"})]
    assert log.recent()[0]["alerted"] == 1


def test_without_a_webhook_everything_is_only_logged(tmp_path, monkeypatch, sent):
    monkeypatch.delenv("ALERT_WEBHOOK_URL", raising=False)
    log = Activity(tmp_path / "a.db")
    log.note("Dependency scan", "shop", "x", alert=True)
    assert sent == [] and log.recent()[0]["alerted"] == 0


def test_a_broken_webhook_does_not_stop_the_check(tmp_path, monkeypatch):
    monkeypatch.setenv("ALERT_WEBHOOK_URL", "https://hooks.slack.com/x")

    def fail(*_, **__):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(activity.httpx, "post", fail)
    Activity(tmp_path / "a.db").note("Dependency scan", "shop", "x", alert=True)


def test_operation_reports_the_longest_pause_and_failures(tmp_path, monkeypatch):
    log = Activity(tmp_path / "a.db")
    for at, failed in ((1_000_000, False), (1_003_600, True), (1_010_800, False)):
        monkeypatch.setattr(activity.time, "time", lambda at=at: at)
        log.note("Pull request check", "shop", "x", scheduled=True, failed=failed)
    log.note("Migration", "shop", "started")  # not scheduled
    found = log.operation()
    assert (found["checks"], found["failed"], found["longest_pause_s"]) == (3, 1, 7200)
