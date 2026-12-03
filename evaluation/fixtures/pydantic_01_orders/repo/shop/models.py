from typing import List, Optional

from pydantic import BaseModel


class LineItem(BaseModel):
    sku: str
    quantity: int
    unit_price: float


class Order(BaseModel):
    order_id: str
    items: List[LineItem]
    coupon: Optional[str]

    class Config:
        allow_population_by_field_name = True
        fields = {"order_id": {"alias": "orderId"}}
