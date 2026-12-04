from typing import List, Optional, Set, Union, Dict, Any
from pydantic import BaseModel, Field, validator

class RentalItem(BaseModel):
    item_id: str
    hourly_rate: float
    tags: Set[str] = Field(default_factory=set)
    notes: Optional[str] = None
    extra_flags: Dict[str, Any] = Field(default_factory=dict)

    class Config:
        validate_all = True

    @validator("notes", pre=True, always=True)
    def default_notes(cls, v):
        if v is None:
            return "standard bike"
        return v

class RentalContract(BaseModel):
    contract_id: str
    customer_name: str
    items: List[RentalItem]
    discount_percent: int = 0
    terms_accepted: bool = False
    metadata: Union[int, str] = 100
    notes: Optional[str] = None

    def total_hourly_rate(self) -> float:
        subtotal = sum(item.hourly_rate for item in self.items)
        return subtotal * (1 - self.discount_percent / 100.0)
