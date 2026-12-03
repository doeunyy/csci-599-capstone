import pytest

from hotel.service import book, etag

BOOKING = {
    "guest": {"guest_id": "g1", "phone": "555"},
    "room": 12,
    "nights": 2,
    "rate": 80.0,
    "created_at": "2026-01-05T10:00:00",
}


def test_price():
    assert book(BOOKING)["price"] == 160.0


def test_etag_is_deterministic():
    assert etag(BOOKING) == etag(dict(BOOKING))


def test_missing_guest_rejected():
    with pytest.raises(ValueError):
        book({"room": 1, "nights": 1, "rate": 1.0, "created_at": "2026-01-05T10:00:00"})
