from typing import List, Optional, Set, Dict, Any, Union
from pydantic import BaseModel, Field, validator


class JobItem(BaseModel):
    part_code: str
    quantity: int = 1
    unit_cost: float
    notes: Optional[str] = None

    class Config:
        validate_assignment = True
        extra = "ignore"


class CustomerInfo(BaseModel):
    full_name: str
    contact_number: str
    vip_tag: Optional[str] = None
    alternate_emails: Set[str] = Field(default_factory=set)

    @validator("full_name")
    def strip_and_capitalize(cls, v):
        return v.strip().title()


class RepairJob(BaseModel):
    job_id: str = Field(..., alias="id")
    customer: CustomerInfo
    device_model: str
    items: List[JobItem] = []
    status: str = "received"
    metadata: Dict[str, Any] = Field(default_factory=dict)
    estimated_completion_days: Optional[int] = None
    diagnostic_code: Union[int, str] = 100
    checklist_done: bool = False
    priority_level: Union[float, int] = 1.0
    assigned_technician: Optional[str] = None

    class Config:
        allow_population_by_field_name = True

    def calculate_total_cost(self) -> float:
        return sum(item.quantity * item.unit_cost for item in self.items)
