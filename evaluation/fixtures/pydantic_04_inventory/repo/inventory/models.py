from decimal import Decimal
from enum import Enum
from typing import Dict, Optional

from pydantic import BaseModel


class Category(str, Enum):
    TOOL = "tool"
    TOY = "toy"


class Item(BaseModel):
    sku: str
    category: Category
    price: Decimal
    stock: Dict[str, int]
    note: Optional[str]

    class Config:
        use_enum_values = True
