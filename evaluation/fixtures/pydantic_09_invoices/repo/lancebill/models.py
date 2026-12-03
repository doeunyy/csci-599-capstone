from typing import List, Optional
from pydantic import BaseModel, Field, validator, root_validator


class Client(BaseModel):
    client_id: str = Field(..., regex=r"^CLI-[0-9]{4}$")
    name: str
    email: str

    class Config:
        allow_population_by_field_name = True
        anystr_strip_whitespace = True


class InvoiceItem(BaseModel):
    description: str
    quantity: float = Field(..., gt=0)
    unit_price: float = Field(..., ge=0)
    amount: Optional[float] = None

    @validator("amount", pre=True, always=True)
    def calculate_item_amount(cls, v, values):
        if v is not None:
            return round(float(v), 2)
        quantity = values.get("quantity", 0.0)
        unit_price = values.get("unit_price", 0.0)
        return round(float(quantity) * float(unit_price), 2)

    class Config:
        anystr_strip_whitespace = True


class Invoice(BaseModel):
    invoice_number: str = Field(..., alias="invoiceNo", regex=r"^INV-\d{4}-\d{3,}$")
    client: Client
    items: List[InvoiceItem] = Field(..., min_items=1)
    discount_percent: float = Field(default=0.0, ge=0.0, le=100.0)
    tax_percent: float = Field(default=0.0, ge=0.0, le=100.0)
    subtotal: float = 0.0
    total_discount: float = 0.0
    tax_amount: float = 0.0
    total: float = 0.0
    status: str = Field(default="draft", regex=r"^(draft|sent|paid|cancelled)$")

    class Config:
        allow_population_by_field_name = True
        validate_assignment = True

    @root_validator
    def compute_totals(cls, values):
        items = values.get("items")
        if items is None:
            return values
        subtotal = round(sum(item.amount for item in items if item.amount is not None), 2)
        discount_pct = values.get("discount_percent") or 0.0
        tax_pct = values.get("tax_percent") or 0.0

        total_discount = round(subtotal * (discount_pct / 100.0), 2)
        taxable_base = subtotal - total_discount
        tax_amount = round(taxable_base * (tax_pct / 100.0), 2)
        total = round(taxable_base + tax_amount, 2)

        values["subtotal"] = subtotal
        values["total_discount"] = total_discount
        values["tax_amount"] = tax_amount
        values["total"] = total
        return values
