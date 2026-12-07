from typing import List, Optional, Dict, Any, Union
from pydantic import BaseModel, Field, validator

class CustomerProfile(BaseModel):
    customer_id: str
    full_name: str
    email: str
    loyalty_points: int = 0
    metadata: Dict[str, Any] = {}

class TicketItem(BaseModel):
    ticket_code: str
    seat_number: Optional[str] = None
    base_price: float
    discount_rate: float = 0.0
    notes: Optional[str] = None
    pass_code: Union[int, str] = 0

    @validator("notes", pre=True, always=True)
    def default_notes_if_none(cls, v):
        if v is None:
            return "standard admission"
        return v

class Order(BaseModel):
    order_id: str
    customer: CustomerProfile
    items: List[TicketItem]
    coupon_code: Optional[str] = Field(None, alias="promo")
    extra_fees: float = 0.0
    metadata: Dict[str, Any] = {}

    class Config:
        allow_population_by_field_name = True
        json_encoders = {
            float: lambda v: round(v, 2)
        }
