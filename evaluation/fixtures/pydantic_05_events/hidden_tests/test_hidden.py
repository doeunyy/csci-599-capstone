import json

from calendar_app.service import ends_at, export_event, feed


def event(**over):
    return {"title": "T", "starts": "2026-07-01T10:00:00", "duration": 1800, "day": "2026-07-01", "remind_minutes": 1, **over}


def test_duration_is_seconds():
    assert json.loads(export_event(event()))["duration"] == 1800.0


def test_fractional_duration():
    assert feed([event(duration=1.5)])[0]["duration"] == 1.5


def test_utc_offset_format():
    assert json.loads(export_event(event(starts="2026-07-01T10:00:00Z")))["starts"] == "2026-07-01T10:00:00+00:00"


def test_iso_duration_input():
    assert ends_at(event(duration="PT2H")) == "2026-07-01T12:00:00"


def test_text_is_byte_identical():
    assert export_event(event()) == (
        '{"title": "T", "starts": "2026-07-01T10:00:00", "duration": 1800.0, "day": "2026-07-01", "remind_minutes": 1}')


def test_non_ascii_title_is_escaped():
    assert "\\u00e9" in export_event(event(title="Caf\u00e9"))
