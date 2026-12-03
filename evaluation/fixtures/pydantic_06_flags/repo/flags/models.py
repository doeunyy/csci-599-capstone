from typing import Optional, Union

from pydantic import BaseModel, Extra


class Flag(BaseModel):
    name: str
    rollout: Union[int, float]
    enabled: bool = True
    owner: Optional[str]

    class Config:
        extra = Extra.allow
        allow_mutation = False
