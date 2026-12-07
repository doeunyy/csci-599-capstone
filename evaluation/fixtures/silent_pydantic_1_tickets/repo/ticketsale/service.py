from typing import Dict, Any, List
from ticketsale.models import Order, CustomerProfile, TicketItem

def create_order(order_payload: Dict[str, Any]) -> Dict[str, Any]:
    order = Order.parse_obj(order_payload)
    bonus = len(order.items) * 10
    order.customer.loyalty_points = order.customer.loyalty_points + bonus
    return order.dict(by_alias=True)

def summarize_order(order_payload: Dict[str, Any]) -> Dict[str, Any]:
    order = Order.parse_obj(order_payload)
    total_base = sum(item.base_price for item in order.items)
    total_discount = sum(item.base_price * item.discount_rate for item in order.items)
    payable = total_base - total_discount + order.extra_fees
    
    # In pydantic v1, exclude with set of keys on nested dicts works
    data = order.dict(exclude={"customer": {"metadata": True}, "metadata": True})
    data["total_payable"] = payable
    return data

def batch_format_tickets(items_payload: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    items = [TicketItem.parse_obj(item) for item in items_payload]
    return [item.dict() for item in items]
