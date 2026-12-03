import hashlib
import hmac

from shop.models import Order

WEBHOOK_SECRET = b"demo-webhook-secret"


def create_order(payload):
    """Validate an incoming order and return it with its total."""
    order = Order.parse_obj(payload)
    total = round(sum(i.quantity * i.unit_price for i in order.items), 2)
    return {"order": order.dict(by_alias=True), "total": total}


def export_order(payload):
    """Serialize an order for a partner webhook and sign the exact body."""
    body = Order.parse_obj(payload).json(by_alias=True)
    signature = hmac.new(WEBHOOK_SECRET, body.encode(), hashlib.sha256).hexdigest()
    return {"body": body, "signature": signature}
