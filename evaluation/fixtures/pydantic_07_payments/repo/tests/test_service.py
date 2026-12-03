from payments.service import pay, receipt

PAYMENT = {"amount": 100, "currency": "USD", "account": 42, "memo": "rent"}


def test_accepted():
    assert pay(PAYMENT)["status"] == "accepted"


def test_declined():
    assert pay({"currency": "USD", "account": 1, "memo": None}) == {"status": "declined", "problems": 1}


def test_receipt():
    assert receipt(PAYMENT) == "100 USD to 42"
