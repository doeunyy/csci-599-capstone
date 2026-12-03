import json

import pytest

from calendar_app.service import ends_at, export_event

EVENT = {"title": "Standup", "starts": "2026-04-01T09:00:00", "duration": 900, "day": "2026-04-01", "remind_minutes": 5}


def test_export_contains_title():
    assert json.loads(export_event(EVENT))["title"] == "Standup"


def test_end_time():
    assert ends_at(EVENT) == "2026-04-01T09:15:00"


def test_bad_date_rejected():
    with pytest.raises(ValueError):
        export_event({**EVENT, "day": "someday"})
