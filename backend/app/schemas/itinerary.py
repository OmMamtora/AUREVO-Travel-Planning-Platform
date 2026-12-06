from datetime import date, time, timedelta
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

from app.schemas.common import DataSource, PriceType


ActivityType = Literal[
    "arrival",
    "departure",
    "transport",
    "accommodation",
    "sightseeing",
    "food",
    "shopping",
    "adventure",
    "cultural",
    "entertainment",
    "relaxation",
    "free_time",
    "other",
]

ExpenseCategory = Literal[
    "transportation",
    "accommodation",
    "food",
    "activities",
    "local_transportation",
    "miscellaneous",
]

CostStatus = Literal["additional", "already_allocated", "free", "unknown"]


class ItineraryActivity(BaseModel):
    """Represent an individual activity within a travel day."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    activity_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)

    activity_type: ActivityType

    location: str = Field(min_length=1)
    address: str | None = None

    start_time: time | None = None
    end_time: time | None = None
    duration_minutes: int | None = Field(default=None, gt=0)

    estimated_cost_inr: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    expense_category: ExpenseCategory | None = None

    cost_status: CostStatus = "unknown"
    price_type: PriceType = "estimated"

    related_option_id: str | None = None

    booking_required: bool | None = None

    travel_tips: list[str] = Field(default_factory=list)

    source: DataSource | None = None

    @model_validator(mode="after")
    def validate_schedule(self) -> "ItineraryActivity":
        """Validate the activity schedule within a single travel day."""

        for timestamp in (self.start_time, self.end_time):
            if timestamp is not None and timestamp.tzinfo is not None:
                raise ValueError("Activity times must use destination-local time.")

        if self.start_time is not None and self.end_time is not None:
            if self.end_time <= self.start_time:
                raise ValueError("Activity end time must be after start time.")

        return self

    @model_validator(mode="after")
    def validate_cost(self) -> "ItineraryActivity":
        """Validate activity expenses and prevent duplicate allocation."""

        if self.cost_status == "additional":
            if self.estimated_cost_inr is None:
                raise ValueError("Additional expenses require a cost.")

            if self.expense_category is None:
                raise ValueError("Additional expenses require an expense category.")

        if self.cost_status == "already_allocated":
            if not self.related_option_id:
                raise ValueError("Already allocated expenses require an option reference.")

            if self.expense_category is None:
                raise ValueError("Already allocated expenses require an expense category.")

        if self.cost_status == "free":
            if self.estimated_cost_inr != Decimal("0.00"):
                raise ValueError("Free activities must have zero cost.")

        if self.cost_status == "unknown":
            if self.estimated_cost_inr is not None:
                raise ValueError("Unknown expenses must not contain an assumed cost.")

        if self.price_type == "live":
            raise ValueError("Itinerary activities cannot independently verify live prices.")

        if self.source is not None:
            if self.source.source_type == "mock" and self.price_type != "mock":
                raise ValueError("Mock activities must use mock pricing.")

        return self

    @computed_field
    @property
    def additional_cost_inr(self) -> Decimal:
        """Return the known cost not already covered by another allocation."""

        if self.cost_status == "additional" and self.estimated_cost_inr is not None:
            return self.estimated_cost_inr

        return Decimal("0.00")


class DailyItinerary(BaseModel):
    """Represent the complete itinerary for a single travel day."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    day_number: int = Field(gt=0)
    travel_date: date | None = None

    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)

    city: str = Field(min_length=1)
    country_code: str = Field(pattern=r"^[A-Z]{2}$")

    activities: list[ItineraryActivity] = Field(min_length=1)

    accommodation_option_id: str | None = None

    travel_tips: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_activities(self) -> "DailyItinerary":
        """Ensure that activity identifiers are unique within the day."""

        activity_ids = [activity.activity_id for activity in self.activities]

        if len(activity_ids) != len(set(activity_ids)):
            raise ValueError("Activity identifiers must be unique.")

        return self

    @computed_field
    @property
    def total_additional_cost_inr(self) -> Decimal:
        """Calculate known additional expenses for the travel day."""

        return sum(
            (activity.additional_cost_inr for activity in self.activities),
            Decimal("0.00"),
        )

    @computed_field
    @property
    def has_unknown_costs(self) -> bool:
        """Determine whether any activity has an unresolved cost."""

        return any(activity.cost_status == "unknown" for activity in self.activities)

    @computed_field
    @property
    def total_activities(self) -> int:
        """Return the number of activities scheduled for the day."""

        return len(self.activities)


class TravelItinerary(BaseModel):
    """Represent the complete day-wise itinerary for a travel plan."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    destination: str = Field(min_length=1)
    country: str = Field(min_length=1)
    country_code: str = Field(pattern=r"^[A-Z]{2}$")

    duration_days: int = Field(gt=0)
    travellers: int = Field(gt=0)

    start_date: date | None = None
    end_date: date | None = None

    days: list[DailyItinerary] = Field(min_length=1)

    assumptions: list[str] = Field(default_factory=list)
    travel_tips: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_itinerary(self) -> "TravelItinerary":
        """Validate trip duration, day sequence and travel dates."""

        if len(self.days) != self.duration_days:
            raise ValueError("Itinerary days must match the trip duration.")

        expected_days = list(range(1, self.duration_days + 1))
        actual_days = [day.day_number for day in self.days]

        if actual_days != expected_days:
            raise ValueError("Itinerary days must be sequential and start from Day 1.")

        if (self.start_date is None) != (self.end_date is None):
            raise ValueError("Start and end dates must be provided together.")

        if self.start_date is not None and self.end_date is not None:
            actual_duration = (self.end_date - self.start_date).days + 1

            if actual_duration != self.duration_days:
                raise ValueError("Travel dates must match the trip duration.")

            for day in self.days:
                expected_date = self.start_date + timedelta(days=day.day_number - 1)

                if day.travel_date != expected_date:
                    raise ValueError("Daily itinerary date does not match the trip dates.")

        elif any(day.travel_date is not None for day in self.days):
            raise ValueError("Daily dates require trip start and end dates.")

        activity_ids = [
            activity.activity_id
            for day in self.days
            for activity in day.activities
        ]

        if len(activity_ids) != len(set(activity_ids)):
            raise ValueError("Activity identifiers must be unique across the itinerary.")

        return self

    @computed_field
    @property
    def total_additional_cost_inr(self) -> Decimal:
        """Calculate known additional expenses across the complete itinerary."""

        return sum(
            (day.total_additional_cost_inr for day in self.days),
            Decimal("0.00"),
        )

    @computed_field
    @property
    def has_unknown_costs(self) -> bool:
        """Determine whether the itinerary contains unresolved expenses."""

        return any(day.has_unknown_costs for day in self.days)

    @computed_field
    @property
    def total_activities(self) -> int:
        """Calculate the total number of scheduled activities."""

        return sum(day.total_activities for day in self.days)