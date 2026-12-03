from typing import Any, Dict
from lancebill.models import Invoice, InvoiceItem


def create_invoice(payload: Dict[str, Any]) -> Dict[str, Any]:
    invoice = Invoice.parse_obj(payload)
    return invoice.dict(by_alias=True)


def apply_client_discount(invoice_data: Dict[str, Any], discount_percent: float) -> Dict[str, Any]:
    invoice = Invoice.parse_obj(invoice_data)
    updated = invoice.copy(update={"discount_percent": discount_percent})
    recalculated = Invoice.parse_obj(updated.dict(by_alias=True))
    return recalculated.dict(by_alias=True)


def mark_invoice_as_paid(invoice_data: Dict[str, Any], amount_received: float) -> Dict[str, Any]:
    invoice = Invoice.parse_obj(invoice_data)
    if amount_received >= invoice.total:
        updated = invoice.copy(update={"status": "paid"})
        return updated.dict(by_alias=True)
    return invoice.dict(by_alias=True)


def generate_invoice_summary(invoice_data: Dict[str, Any]) -> Dict[str, Any]:
    invoice = Invoice.parse_obj(invoice_data)
    return invoice.dict(
        include={"invoice_number": True, "total": True, "status": True, "client": {"name": True, "email": True}},
        by_alias=False,
    )


def add_line_item(invoice_data: Dict[str, Any], item_data: Dict[str, Any]) -> Dict[str, Any]:
    invoice = Invoice.parse_obj(invoice_data)
    new_item = InvoiceItem.parse_obj(item_data)
    items_list = [item.dict() for item in invoice.items]
    items_list.append(new_item.dict())
    updated_data = invoice.dict(by_alias=True)
    updated_data["items"] = items_list
    recalculated = Invoice.parse_obj(updated_data)
    return recalculated.dict(by_alias=True)
