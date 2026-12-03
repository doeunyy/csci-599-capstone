from typing import List, Optional

from pydantic import BaseModel, constr, root_validator, validator


class Account(BaseModel):
    username: constr(regex=r"^[a-z0-9_]+$")
    email: str
    tags: List[str] = []
    plan: Optional[str]
    seats: int = 1

    class Config:
        anystr_strip_whitespace = True

    @validator("tags", each_item=True)
    def lower_tags(cls, value):
        return value.lower()

    @root_validator
    def free_plan_has_one_seat(cls, values):
        if values.get("plan") == "free" and values.get("seats", 0) > 1:
            raise ValueError("free plan has one seat")
        return values
