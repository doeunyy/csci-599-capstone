from typing import List, Optional

from pydantic import BaseModel


class Book(BaseModel):
    title: str
    isbn: str
    copies: int
    subjects: Optional[List[str]]

    class Config:
        orm_mode = True
        max_anystr_length = 40


class Shelf(BaseModel):
    code: str
    books: List[Book]
