from typing import Dict, List, Optional, Set, Any, Union
from pydantic import BaseModel, Field, root_validator, validator

class DogProfile(BaseModel):
    name: str
    breed: Optional[str] = None
    tags: Set[str] = Field(default_factory=set)
    medications: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    contact: Union[int, str] = ""

    class Config:
        validate_assignment = True


class KennelStay(BaseModel):
    dog: DogProfile
    room_number: int
    daily_rate: float
    duration_days: int
    discount_ratio: float = 0.0
    special_requests: Optional[str] = None

    @validator("room_number", pre=True)
    def strip_room_prefix(cls, v):
        if isinstance(v, str) and v.startswith("RM-"):
            return int(v[3:])
        return v

    @root_validator(pre=False, skip_on_failure=True)
    def apply_promotions(cls, values):
        # In Pydantic 1, assigning an integer into values for a float field retains int type in .dict()
        rate = values.get("daily_rate")
        if rate is not None and rate <= 0.0:
            values["discount_ratio"] = 1
        return values

    def total_cost(self) -> float:
        base = self.daily_rate * self.duration_days
        return round(base * (1.0 - float(self.discount_ratio)), 2)


class CheckInReport(BaseModel):
    stay_id: str
    stay: KennelStay
    allergies: Set[str] = Field(default_factory=set)
    services: List[str] = Field(default_factory=list)
    extra_charges: Dict[str, float] = Field(default_factory=dict)
