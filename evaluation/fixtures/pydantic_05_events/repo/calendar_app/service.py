import json

from calendar_app.models import Event


def export_event(payload):
    """JSON text consumed by the mobile app."""
    return Event.parse_obj(payload).json()


def ends_at(payload):
    event = Event.parse_obj(payload)
    return (event.starts + event.duration).isoformat()


def feed(payloads):
    return [json.loads(export_event(p)) for p in payloads]
