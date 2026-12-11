from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

PriceType = Literal["estimated","live","mock"]

AvailabilityStatus = Literal["available", "unavailable","unknown"]
SourceType = Literal["api","web","llm","mock"]

class DataSource(BaseModel):
    """Represent the origin of travel information"""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    source_type: SourceType
    provider: str = Field(min_length=1)
    source_url: HttpUrl | None = None
    retrieved_at: datetime | None = None

class TravelPrice(BaseModel):
    """Represent travel pricing in original currency and INR."""

    model_config = ConfigDict(extra="forbid")

    amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    currency: str = Field(pattern=r"^[A-Z]{3}$")

    amount_inr: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)

    price_type: PriceType = "estimated"
    includes_taxes: bool | None = None
    checked_at: datetime | None = None

    @model_validator(mode = "after")
    def validate_price(self) -> "TravelPrice":
        """Validate INR amounts and live price timestamps."""
        if self.currency == "INR":
            if self.amount_inr is None:
                self.amount_inr = self.amount

            elif self.amount_inr != self.amount:
                raise ValueError("INR amounts must match.")

        if self.price_type == "live" and self.checked_at is None:
            raise ValueError("Live prices require a verification timestamp.")

        return self