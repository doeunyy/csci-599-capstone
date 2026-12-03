from enum import Enum
from typing import Dict, List, Optional
from pydantic import BaseModel, Extra, Field, root_validator, validator


class DietaryPreference(str, Enum):
    VEGAN = "vegan"
    VEGETARIAN = "vegetarian"
    GLUTEN_FREE = "gluten_free"
    KETO = "keto"
    DAIRY_FREE = "dairy_free"


class Ingredient(BaseModel):
    name: str
    amount: float = Field(..., gt=0)
    unit: str

    class Config:
        anystr_strip_whitespace = True
        validate_assignment = True
        extra = Extra.forbid

    @validator("unit")
    def normalize_unit(cls, v: str) -> str:
        unit_map = {
            "grams": "g",
            "gram": "g",
            "g": "g",
            "milliliters": "ml",
            "milliliter": "ml",
            "ml": "ml",
            "cups": "cup",
            "cup": "cup",
            "tablespoons": "tbsp",
            "tablespoon": "tbsp",
            "tbsp": "tbsp",
            "teaspoons": "tsp",
            "teaspoon": "tsp",
            "tsp": "tsp",
            "pieces": "piece",
            "piece": "piece",
        }
        v_norm = v.strip().lower()
        if v_norm not in unit_map:
            raise ValueError(f"Unsupported unit: {v}")
        return unit_map[v_norm]


class Nutrition(BaseModel):
    calories: int = Field(..., ge=0)
    protein_g: float = Field(..., ge=0)
    carbs_g: float = Field(..., ge=0)
    fat_g: float = Field(..., ge=0)

    class Config:
        validate_assignment = True
        extra = Extra.forbid


class Recipe(BaseModel):
    recipe_id: str = Field(..., regex=r"^[a-z0-9_]+$")
    title: str
    servings: int = Field(1, ge=1)
    prep_time_minutes: int = Field(0, ge=0)
    cook_time_minutes: int = Field(0, ge=0)
    tags: List[DietaryPreference] = []
    ingredients: List[Ingredient]
    nutrition: Optional[Nutrition] = None
    total_time_minutes: int = 0

    class Config:
        anystr_strip_whitespace = True
        use_enum_values = True
        validate_assignment = True
        extra = Extra.ignore

    @validator("title", pre=True)
    def clean_title(cls, v):
        if isinstance(v, str):
            return v.strip().title()
        return v

    @root_validator
    def compute_total_time(cls, values):
        prep = values.get("prep_time_minutes") or 0
        cook = values.get("cook_time_minutes") or 0
        values["total_time_minutes"] = prep + cook
        return values


class DailyMealPlan(BaseModel):
    day: str
    meals: Dict[str, Recipe]
    target_calories: Optional[int] = None

    class Config:
        extra = Extra.forbid

    @validator("day")
    def validate_day(cls, v):
        valid_days = {
            "monday",
            "tuesday",
            "wednesday",
            "thursday",
            "friday",
            "saturday",
            "sunday",
        }
        v_norm = v.strip().lower()
        if v_norm not in valid_days:
            raise ValueError(f"Invalid weekday: {v}")
        return v_norm
