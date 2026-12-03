from datetime import datetime
from typing import Optional, Union

from pydantic import BaseModel


class Guest(BaseModel):
    guest_id: str
    phone: Optional[str]


class Booking(BaseModel):
    guest: Guest
    room: Union[int, str]
    nights: int
    rate: float
    created_at: datetime
