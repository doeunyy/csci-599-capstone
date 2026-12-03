import pytest

from payments.service import pay, receipt


def payment(**over):
    return {"amount": 10, "currency": "USD", "account": 1, "memo": None, **over}


def test_unsupported_currency_declined():
    assert pay(payment(currency="XYZ")) == {"status": "declined", "problems": 1}


def test_long_memo_declined():
    assert pay(payment(memo="x" * 21))["status"] == "declined"


def test_digit_account_becomes_number():
    assert receipt(payment(account="0042")) == "10 USD to 42"


def test_fractional_amount_truncates():
    assert pay(payment(amount=10.9))["payment"]["amount"] == 10


def test_memo_defaults_to_none():
    data = payment()
    del data["memo"]
    assert pay(data)["payment"]["memo"] is None


def test_receipt_error_is_still_a_value_error():
    with pytest.raises(ValueError):
        receipt(payment(currency="XYZ"))
