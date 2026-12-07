from typing import List, Optional, Set
from pydantic import BaseModel, Field, validator


class GardenPlot(BaseModel):
    plot_id: str
    gardener_name: str
    zone: int = Field(..., description="Garden zone number")
    tags: Set[str] = set()
    crop_history: List[str] = []
    notes: Optional[str] = ""
    soil_rating: float = 5.0
    membership_code: Optional[str] = None

    class Config:
        validate_assignment = True
        anystr_strip_whitespace = True
        json_encoders = {
            Set[str]: sorted
        }

    @validator("membership_code", pre=True, always=True)
    def default_membership_code(cls, v, values):
        # In Pydantic 1, pre=True with always=True receives None when omitted/None
        if v is None and "plot_id" in values:
            return f"MEM-{values['plot_id']}"
        return v

    @validator("tags", each_item=True)
    def normalize_tag(cls, v):
        # In Pydantic 1, each_item=True is supported on @validator
        return v.lower()


class GardenAuditReport(BaseModel):
    total_plots: int
    plots: List[GardenPlot]
    summary_notes: str = ""
