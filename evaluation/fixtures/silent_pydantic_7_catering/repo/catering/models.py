from typing import List, Optional, Set
from pydantic import BaseModel, Field

class DietaryInfo(BaseModel):
    vegetarian: bool = False
    gluten_free: bool = False
    allergens: Set[str] = Field(default_factory=set)
    notes: Optional[str] = None

    class Config:
        fields = {'notes': 'special_instructions'}
        allow_population_by_field_name = True

class OrderItem(BaseModel):
    item_name: str
    quantity: int
    unit_price: float
    dietary: Optional[DietaryInfo] = None

class CateringOrder(BaseModel):
    order_id: str
    customer_name: str
    contact_number: str
    items: List[OrderItem] = Field(default_factory=list)
    discount_pct: int = 0
    delivery_fee: float = 0.0
    internal_code: str = 'ORD-INTERNAL'

    class Config:
        fields = {'internal_code': {'exclude': True}}
