import hashlib
import json

from hotel.models import Booking


def book(payload):
    """Validate a booking and return its stored form with the price."""
    booking = Booking.parse_obj(payload)
    return {"booking": json.loads(booking.json()), "price": round(booking.nights * booking.rate, 2)}


def etag(payload):
    """Cache key: clients send it back, so it must stay stable across releases."""
    return hashlib.sha256(Booking.parse_obj(payload).json().encode()).hexdigest()


def is_duplicate(payload, stored):
    """True when a booking equals an already stored one."""
    return Booking.parse_obj(payload) == Booking.parse_obj(stored).dict()
