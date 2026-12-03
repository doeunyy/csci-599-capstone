from enum import Enum
from typing import Dict, List, Optional
from pydantic import BaseModel, Extra, Field, root_validator, validator


class LeaveType(str, Enum):
    VACATION = "vacation"
    SICK = "sick"
    PERSONAL = "personal"
    UNPAID = "unpaid"


class LeaveStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class LeaveRequest(BaseModel):
    request_id: str = Field(..., regex="^LR-[0-9]{4,6}$")
    employee_id: str = Field(..., min_length=3)
    leave_type: LeaveType
    start_date: str = Field(..., regex="^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    end_date: str = Field(..., regex="^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    days: float = Field(..., gt=0.0)
    reason: Optional[str] = None
    status: LeaveStatus = LeaveStatus.PENDING
    approver_id: Optional[str] = None

    class Config:
        use_enum_values = True
        validate_assignment = True
        extra = Extra.forbid

    @validator("reason", pre=True)
    def clean_reason(cls, v):
        if isinstance(v, str):
            stripped = v.strip()
            return stripped if stripped else None
        return v

    @root_validator
    def validate_dates(cls, values):
        start = values.get("start_date")
        end = values.get("end_date")
        if start and end and end < start:
            raise ValueError("end_date cannot be earlier than start_date")
        return values


class EmployeeBalance(BaseModel):
    employee_id: str
    balances: Dict[str, float]

    class Config:
        extra = Extra.forbid

    @validator("balances")
    def validate_balances(cls, v):
        for k, val in v.items():
            if val < 0:
                raise ValueError(f"Balance for {k} cannot be negative")
        return v


class LeaveRequestBatch(BaseModel):
    __root__: List[LeaveRequest]

    class Config:
        extra = Extra.forbid
