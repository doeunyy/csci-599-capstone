from datetime import date, datetime, timedelta
from typing import Optional

from pydantic import BaseModel


class Event(BaseModel):
    title: str
    starts: datetime
    duration: timedelta
    day: date
    remind_minutes: Optional[int]
