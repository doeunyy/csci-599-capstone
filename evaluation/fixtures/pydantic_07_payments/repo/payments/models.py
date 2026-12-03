from typing import Optional, Union

from pydantic import BaseModel, validator

CURRENCIES = {"USD", "EUR", "KRW"}


class Payment(BaseModel):
    amount: int
    currency: str
    account: Union[int, str]
    memo: Optional[str]

    @validator("currency")
    def known_currency(cls, value):
        if value not in CURRENCIES:
            raise TypeError("unsupported currency")
        return value

    @validator("memo")
    def short_memo(cls, value):
        assert value is None or len(value) <= 20, "memo too long"
        return value
