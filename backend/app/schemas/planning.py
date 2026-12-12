from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

class TravelPlanningInput(BaseModel):
    """Represent the initial user input for AI travel planning."""
    model_config = ConfigDict(extra = "forbid")

    budget: Decimal = Field(gt = 0, max_digits=14, decimal_places=2, description="Total travel budget in INR")
    duration_days: int = Field(gt=0, description="Total number of travel days")


class TravelDetails(BaseModel):
    """Represent additional travel details collected when required."""

    model_config = ConfigDict(extra="forbid")
    departure_geoname_id: int | None = Field(default=None,gt=0,strict=True,)
    departure_city: str | None = Field(default=None,min_length=1,)
    departure_country_code: str | None = Field(default=None,pattern=r"^[A-Z]{2}$",)
    start_date: date | None = None
    end_date: date | None = None

    travellers: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_travel_dates(self) -> "TravelDetails":
        """Ensure that the end date is not before the start date."""

        if self.start_date and self.end_date:
            if self.end_date < self.start_date:
                raise ValueError("End date cannot be before start date.")

        return self