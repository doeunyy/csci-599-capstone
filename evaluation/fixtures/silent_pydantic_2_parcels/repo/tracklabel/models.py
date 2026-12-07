from typing import List, Optional, Dict, Any, Union
from pydantic import BaseModel, validator

class TrackingEvent(BaseModel):
    event_code: str
    location: str
    checkpoint_index: int

    class Config:
        validate_assignment = True

class LabelManifest(BaseModel):
    tracking_id: str
    weight_kg: float
    customer_notes: Optional[str] = None
    tags: List[str] = []
    status_code: int
    metadata: Dict[str, Any] = {}
    route_id: Union[int, str]
    events: List[TrackingEvent] = []

    @validator("status_code", pre=True)
    def normalize_status(cls, v):
        if isinstance(v, str) and v.isdigit():
            return int(v)
        return v

    @validator("customer_notes", always=True)
    def default_notes(cls, v):
        if v is None:
            return "N/A"
        return v

    class Config:
        anystr_strip_whitespace = True
