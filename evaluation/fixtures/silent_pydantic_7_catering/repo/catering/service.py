from typing import Dict, Any
from catering.models import CateringOrder, DietaryInfo

def create_order_quote(raw_order: Dict[str, Any]) -> Dict[str, Any]:
    order = CateringOrder.parse_obj(raw_order)
    subtotal = sum(item.quantity * item.unit_price for item in order.items)
    discount = subtotal * (order.discount_pct / 100.0)
    total = subtotal - discount + order.delivery_fee

    data = order.dict(by_alias=True)
    data['subtotal'] = round(subtotal, 2)
    data['total_due'] = round(total, 2)
    return data

def update_dietary_requirements(raw_diet: Dict[str, Any]) -> Dict[str, Any]:
    diet = DietaryInfo.parse_obj(raw_diet)
    return diet.dict(by_alias=True)

def duplicate_order_with_changes(raw_order: Dict[str, Any], new_id: str, new_contact: str) -> Dict[str, Any]:
    order = CateringOrder.parse_obj(raw_order)
    cloned = order.copy(update={'order_id': new_id, 'contact_number': new_contact})
    return cloned.dict()
