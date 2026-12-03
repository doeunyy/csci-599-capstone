from typing import Any, Dict, Generic, List, Optional, TypeVar
from pydantic import BaseModel, Extra, Field, root_validator, validator
from pydantic.generics import GenericModel

T = TypeVar("T")


class PlayerProfile(BaseModel):
    player_id: str = Field(..., regex=r"^[a-zA-Z0-9_]{3,16}$")
    display_name: str
    region: str = "GLOBAL"

    class Config:
        anystr_strip_whitespace = True
        extra = Extra.ignore


class ScoreSubmission(BaseModel):
    player_id: str = Field(..., regex=r"^[a-zA-Z0-9_]{3,16}$")
    display_name: str
    game_mode: str
    score: int
    raw_stats: Dict[str, Any] = Field(default_factory=dict)

    class Config:
        anystr_strip_whitespace = True
        extra = Extra.ignore

    @validator("game_mode")
    def validate_game_mode(cls, v):
        allowed = {"survival", "time_attack", "hardcore"}
        mode = v.lower()
        if mode not in allowed:
            raise ValueError(f"game_mode must be one of {allowed}")
        return mode

    @validator("score")
    def validate_score_for_mode(cls, v, values):
        mode = values.get("game_mode")
        if mode == "survival" and v < 0:
            raise ValueError("survival score cannot be negative")
        if mode == "time_attack" and v <= 0:
            raise ValueError("time_attack time must be positive milliseconds")
        return v

    @root_validator
    def apply_hardcore_bonus(cls, values):
        mode = values.get("game_mode")
        stats = values.get("raw_stats") or {}
        score = values.get("score")
        if mode == "hardcore" and stats.get("flawless") is True and score is not None:
            values["score"] = int(score * 1.2)
        return values


class LeaderboardEntry(BaseModel):
    rank: int
    player_id: str
    display_name: str
    game_mode: str
    score: int
    tier: str
    badge: Optional[str] = None

    class Config:
        anystr_strip_whitespace = True
        extra = Extra.ignore


class PaginatedLeaderboard(GenericModel, Generic[T]):
    entries: List[T]
    total: int
    page: int
    page_size: int
    has_more: bool

    class Config:
        anystr_strip_whitespace = True
