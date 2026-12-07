from typing import List, Optional, Set, Dict, Any, Union
from pydantic import BaseModel, Field, validator

class MemberProfile(BaseModel):
    member_id: str
    name: str
    voice_part: str
    tags: Set[str] = Field(default_factory=set)
    experience_years: int = 0
    contact_ref: Union[int, str] = 0
    dues_paid: Optional[bool] = None
    extra_info: Dict[str, Any] = Field(default_factory=dict)

    class Config:
        validate_assignment = True
        json_encoders = {
            set: lambda s: sorted(list(s))
        }

    @validator("voice_part", pre=True)
    def normalize_voice(cls, v):
        if isinstance(v, str):
            return v.strip().title()
        return v

    @validator("dues_paid", pre=True, always=True)
    def default_dues(cls, v):
        if v is None:
            return False
        return v

class AttendanceRecord(BaseModel):
    rehearsal_id: str
    attendees: List[MemberProfile] = []
    notes: Optional[str] = None
    custom_flag: str = "default"

    class Config:
        validate_assignment = True
        json_encoders = {
            set: lambda s: sorted(list(s))
        }
