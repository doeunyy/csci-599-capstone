import json

from inventory.models import Item


def add_item(payload):
    """Validate an item and return the JSON the storefront reads."""
    return json.loads(Item.parse_obj(payload).json())


def total_value(payload):
    """Stock value of one item across warehouses."""
    item = Item.parse_obj(payload)
    return float(item.price * sum(item.stock.values()))


def price_label(payload):
    return f"{Item.parse_obj(payload).category}: {Item.parse_obj(payload).price}"
