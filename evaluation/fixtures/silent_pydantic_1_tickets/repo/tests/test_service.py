from ticketsale.service import create_order, summarize_order, batch_format_tickets

def test_create_order_basic():
    payload = {
        "order_id": "ORD-1001",
        "customer": {
            "customer_id": "CUST-1",
            "full_name": "Alice Smith",
            "email": "alice@example.com",
            "loyalty_points": 50
        },
        "items": [
            {"ticket_code": "T-VIP-1", "seat_number": "A1", "base_price": 120.0, "notes": "front row", "pass_code": 12345}
        ],
        "promo": "SUMMER2021"
    }
    result = create_order(payload)
    assert result["order_id"] == "ORD-1001"
    assert result["customer"]["loyalty_points"] == 60
    assert result["promo"] == "SUMMER2021"
    assert result["items"][0]["notes"] == "front row"
    assert result["items"][0]["pass_code"] == 12345

def test_summarize_order():
    payload = {
        "order_id": "ORD-1002",
        "customer": {
            "customer_id": "CUST-2",
            "full_name": "Bob Jones",
            "email": "bob@example.com",
            "loyalty_points": 10,
            "metadata": {"tier": "gold"}
        },
        "items": [
            {"ticket_code": "T-GA-1", "base_price": 50.0, "discount_rate": 0.1, "pass_code": 999}
        ],
        "extra_fees": 5.0
    }
    result = summarize_order(payload)
    assert result["total_payable"] == 50.0
    assert "metadata" not in result["customer"]

def test_batch_format_tickets():
    items = [
        {"ticket_code": "T-10", "base_price": 40.0, "notes": "standard", "pass_code": 555}
    ]
    res = batch_format_tickets(items)
    assert len(res) == 1
    assert res[0]["ticket_code"] == "T-10"
    assert res[0]["pass_code"] == 555
