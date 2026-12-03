import hashlib

from hotel.service import book, etag, is_duplicate


def booking(**over):
    base = {"guest": {"guest_id": "h1", "phone": "1"}, "room": "loft", "nights": 1, "rate": 50.0,
            "created_at": "2026-03-01T08:00:00"}
    base.update(over)
    return base


def test_phone_defaults_to_none():
    assert book(booking(guest={"guest_id": "h2"}))["booking"]["guest"]["phone"] is None


def test_numeric_phone_coerced():
    assert book(booking(guest={"guest_id": "h3", "phone": 5551234}))["booking"]["guest"]["phone"] == "5551234"


def test_negative_fractional_nights_truncate_toward_zero():
    assert book(booking(nights=-2.5))["booking"]["nights"] == -2


def test_digit_room_becomes_number():
    assert book(booking(room="7"))["booking"]["room"] == 7


def test_etag_matches_previous_release():
    body = ('{"guest": {"guest_id": "h1", "phone": "1"}, "room": "loft", "nights": 1, "rate": 50.0, '
            '"created_at": "2026-03-01T08:00:00"}')
    assert etag(booking()) == hashlib.sha256(body.encode()).hexdigest()


# The two behaviors below have no example in the fingerprint corpus.
def test_unseen_utc_timestamp_format():
    stored = book(booking(created_at="2026-03-01T08:00:00Z"))["booking"]
    assert stored["created_at"] == "2026-03-01T08:00:00+00:00"


def test_unseen_duplicate_detection():
    assert is_duplicate(booking(), booking()) is True
