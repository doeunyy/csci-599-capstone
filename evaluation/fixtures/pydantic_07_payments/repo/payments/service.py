from pydantic import ValidationError

from payments.models import Payment


def pay(payload):
    """Accept a payment, or decline it with the number of problems."""
    try:
        payment = Payment.parse_obj(payload)
    except ValidationError as exc:
        return {"status": "declined", "problems": len(exc.errors())}
    return {"status": "accepted", "payment": payment.dict()}


def receipt(payload):
    payment = Payment(**payload)
    return f"{payment.amount} {payment.currency} to {payment.account!r}"
