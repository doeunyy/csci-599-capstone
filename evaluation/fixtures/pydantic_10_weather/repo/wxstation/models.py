from typing import List, Optional
from pydantic import BaseModel, Field, Extra, validator, root_validator


class StationConfig(BaseModel):
    station_code: str = Field(..., regex=r"^[A-Z]{3}-\d{3}$")
    name: str = Field(..., min_length=2)
    elevation_m: float = Field(0.0, ge=-500.0, le=9000.0)
    is_active: bool = True

    class Config:
        anystr_strip_whitespace = True
        validate_assignment = True
        extra = Extra.forbid


class WeatherReading(BaseModel):
    station_code: str = Field(..., regex=r"^[A-Z]{3}-\d{3}$")
    temperature_c: float = Field(..., ge=-90.0, le=60.0)
    humidity_pct: float = Field(..., ge=0.0, le=100.0)
    pressure_hpa: float = Field(..., ge=800.0, le=1100.0)
    wind_speed_mps: float = Field(0.0, ge=0.0)
    tags: List[str] = Field(default_factory=list)
    dew_point_c: Optional[float] = None
    is_freezing: bool = False

    class Config:
        anystr_strip_whitespace = True
        validate_assignment = True

    @validator("tags", each_item=True)
    def normalize_tag(cls, v: str) -> str:
        cleaned = v.strip().upper()
        if not cleaned:
            raise ValueError("Tag cannot be blank")
        return cleaned

    @root_validator
    def compute_derived_metrics(cls, values: dict) -> dict:
        temp = values.get("temperature_c")
        humidity = values.get("humidity_pct")
        if temp is not None:
            values["is_freezing"] = temp <= 0.0
            if humidity is not None and values.get("dew_point_c") is None:
                td = round(temp - ((100.0 - humidity) / 5.0), 2)
                values["dew_point_c"] = td
        return values


class StationReport(BaseModel):
    station_code: str
    reading_count: int
    avg_temp_c: float
    min_temp_c: float
    max_temp_c: float
    unique_tags: List[str]

    class Config:
        anystr_strip_whitespace = True
