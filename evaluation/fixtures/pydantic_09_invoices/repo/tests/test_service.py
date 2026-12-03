import pytest
from lancebill.service import create_invoice, mark_invoice_as_paid, add_line_item


def test_create_invoice_basic():
    payload = {
        "invoiceNo": "INV-2021-100",
        "client": {
            "client_id": "CLI-2001",
            "name": "Design Studio",
            "email": "contact@designstudio.com",
        },
        "items": [
            {
                "description": "Brand Guidelines",
                "quantity": 10.0,
                "unit_price": 50.0,
            }
        ],
        "discount_percent": 0.0,
        "tax_percent": 10.0,
    }
    result = create_invoice(payload)
    assert result["invoiceNo"] == "INV-2021-100"
    assert result["subtotal"] == 500.0
    assert result["tax_amount"] == 50.0
    assert result["total"] == 550.0
    assert result["status"] == "draft"


def test_mark_invoice_paid():
    invoice_data = {
        "invoiceNo": "INV-2021-101",
        "client": {
            "client_id": "CLI-2002",
            "name": "Quick Print",
            "email": "finance@quickprint.com",
        },
        "items": [
            {
                "description": "Brochure printing",
                "quantity": 1.0,
                "unit_price": 200.0,
                "amount": 200.0,
            }
        ],
        "subtotal": 200.0,
        "total": 200.0,
        "status": "sent",
    }
    paid_result = mark_invoice_as_paid(invoice_data, 200.0)
    assert paid_result["status"] == "paid"

    unpaid_result = mark_invoice_as_paid(invoice_data, 150.0)
    assert unpaid_result["status"] == "sent"


def test_add_line_item():
    invoice_data = {
        "invoiceNo": "INV-2021-102",
        "client": {
            "client_id": "CLI-2003",
            "name": "AppWorks",
            "email": "billing@appworks.dev",
        },
        "items": [
            {
                "description": "Backend dev",
                "quantity": 5.0,
                "unit_price": 80.0,
                "amount": 400.0,
            }
        ],
        "subtotal": 400.0,
        "total": 400.0,
        "status": "draft",
    }
    new_item = {
        "description": "QA Testing",
        "quantity": 2.0,
        "unit_price": 50.0,
    }
    result = add_line_item(invoice_data, new_item)
    assert len(result["items"]) == 2
    assert result["subtotal"] == 500.0
    assert result["total"] == 500.0
