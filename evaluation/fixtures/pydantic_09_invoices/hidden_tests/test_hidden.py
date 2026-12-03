import pytest
from pydantic import ValidationError
from lancebill.service import (
    create_invoice,
    apply_client_discount,
    mark_invoice_as_paid,
    generate_invoice_summary,
)


def test_allow_population_by_field_name():
    payload = {
        "invoice_number": "INV-2021-901",
        "client": {
            "client_id": "CLI-9001",
            "name": "Field Name Client",
            "email": "client@example.com",
        },
        "items": [
            {"description": "Consulting", "quantity": 1.0, "unit_price": 100.0}
        ],
    }
    result = create_invoice(payload)
    assert result["invoiceNo"] == "INV-2021-901"
    assert "invoice_number" not in result


def test_anystr_strip_whitespace():
    payload = {
        "invoiceNo": "INV-2021-902",
        "client": {
            "client_id": "  CLI-9002  ",
            "name": "   Alice Walker   ",
            "email": "  alice@freelance.org  ",
        },
        "items": [
            {
                "description": "  Documentation review  ",
                "quantity": 2.0,
                "unit_price": 50.0,
            }
        ],
    }
    result = create_invoice(payload)
    assert result["client"]["client_id"] == "CLI-9002"
    assert result["client"]["name"] == "Alice Walker"
    assert result["client"]["email"] == "alice@freelance.org"
    assert result["items"][0]["description"] == "Documentation review"


def test_min_items_validation_error():
    payload = {
        "invoiceNo": "INV-2021-903",
        "client": {
            "client_id": "CLI-9003",
            "name": "Empty Items Client",
            "email": "empty@example.com",
        },
        "items": [],
    }
    with pytest.raises(ValidationError) as exc_info:
        create_invoice(payload)
    errors = exc_info.value.errors()
    assert len(errors) == 1
    assert errors[0]["loc"] == ("items",)
    assert errors[0]["type"] == "value_error.list.min_items"


def test_regex_validation_error():
    payload = {
        "invoiceNo": "INVALID-FORMAT",
        "client": {
            "client_id": "CLI-WRONG",
            "name": "Bad Regex Client",
            "email": "bad@regex.com",
        },
        "items": [
            {"description": "Fixes", "quantity": 1.0, "unit_price": 10.0}
        ],
    }
    with pytest.raises(ValidationError) as exc_info:
        create_invoice(payload)
    errors = exc_info.value.errors()
    types = {e["type"] for e in errors}
    assert "value_error.str.regex" in types
    locs = [e["loc"] for e in errors]
    assert ("invoiceNo",) in locs
    assert ("client", "client_id") in locs


def test_validator_pre_and_always_item_amount():
    payload = {
        "invoiceNo": "INV-2021-905",
        "client": {
            "client_id": "CLI-9005",
            "name": "Amount Test Client",
            "email": "amount@test.com",
        },
        "items": [
            {
                "description": "Unspecified amount calculated automatically",
                "quantity": 3.0,
                "unit_price": 45.5,
            },
            {
                "description": "Pre-validator float rounding from string",
                "quantity": 1.0,
                "unit_price": 250.0,
                "amount": "250.456",
            },
        ],
    }
    result = create_invoice(payload)
    assert result["items"][0]["amount"] == 136.5
    assert result["items"][1]["amount"] == 250.46
    assert result["subtotal"] == 386.96


def test_root_validator_compound_discount_and_tax():
    payload = {
        "invoiceNo": "INV-2021-906",
        "client": {
            "client_id": "CLI-9006",
            "name": "Compound Client",
            "email": "compound@test.com",
        },
        "items": [
            {"description": "Dev", "quantity": 10.0, "unit_price": 50.0}
        ],
        "discount_percent": 10.0,
        "tax_percent": 8.0,
    }
    result = create_invoice(payload)
    assert result["subtotal"] == 500.0
    assert result["total_discount"] == 50.0
    assert result["tax_amount"] == 36.0
    assert result["total"] == 486.0


def test_model_copy_update_discount():
    invoice_data = {
        "invoiceNo": "INV-2021-907",
        "client": {
            "client_id": "CLI-9007",
            "name": "Discount Client",
            "email": "disc@example.com",
        },
        "items": [
            {"description": "SEO Audit", "quantity": 4.0, "unit_price": 100.0, "amount": 400.0}
        ],
        "discount_percent": 0.0,
        "tax_percent": 10.0,
        "subtotal": 400.0,
        "total_discount": 0.0,
        "tax_amount": 40.0,
        "total": 440.0,
        "status": "draft",
    }
    updated = apply_client_discount(invoice_data, 20.0)
    assert invoice_data["discount_percent"] == 0.0
    assert updated["discount_percent"] == 20.0
    assert updated["subtotal"] == 400.0
    assert updated["total_discount"] == 80.0
    assert updated["tax_amount"] == 32.0
    assert updated["total"] == 352.0


def test_generate_invoice_summary_include_and_by_alias():
    invoice_data = {
        "invoiceNo": "INV-2021-908",
        "client": {
            "client_id": "CLI-9008",
            "name": "Zeta Systems",
            "email": "billing@zetasystems.io",
        },
        "items": [
            {"description": "Cloud Setup", "quantity": 5.0, "unit_price": 120.0, "amount": 600.0}
        ],
        "discount_percent": 0.0,
        "tax_percent": 0.0,
        "subtotal": 600.0,
        "total_discount": 0.0,
        "tax_amount": 0.0,
        "total": 600.0,
        "status": "sent",
    }
    summary = generate_invoice_summary(invoice_data)
    assert summary == {
        "invoice_number": "INV-2021-908",
        "total": 600.0,
        "status": "sent",
        "client": {
            "name": "Zeta Systems",
            "email": "billing@zetasystems.io",
        },
    }
