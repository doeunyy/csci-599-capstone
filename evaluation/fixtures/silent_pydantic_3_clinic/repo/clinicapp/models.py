from datetime import datetime
from enum import Enum
from typing import Union
from pydantic import BaseModel


class UrgencyLevel(Enum):
    ROUTINE = "routine"
    URGENT = "urgent"
    EMERGENCY = "emergency"


class AppointmentRequest(BaseModel):
    appointment_id: str
    patient_name: str
    urgency: UrgencyLevel = UrgencyLevel.ROUTINE
    room_identifier: Union[int, str]
    copay_amount: Union[float, int] = 0.0
    scheduled_time: datetime

    class Config:
        use_enum_values = True
        json_encoders = {
            datetime: lambda dt: dt.strftime("%Y-%m-%d %H:%M"),
        }


class RoomAssignment(BaseModel):
    appointment_id: str
    room_identifier: Union[int, str]


class BillingEstimate(BaseModel):
    appointment_id: str
    copay_amount: Union[float, int]
    discount_rate: float = 0.0


class AppointmentRecord(BaseModel):
    appointment_id: str
    patient_id: str
    doctor_id: str
    scheduled_time: datetime

    class Config:
        json_encoders = {
            datetime: lambda dt: dt.strftime("%Y-%m-%d %H:%M"),
        }
