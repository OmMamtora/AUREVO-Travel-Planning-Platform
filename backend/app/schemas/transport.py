from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

from app.schemas.common import AvailabilityStatus, DataSource, TravelPrice


TransportMode = Literal["flight", "train"]

JourneyType = Literal["outbound", "return", "local"]


class TransportSegment(BaseModel):
    """Represent an individual flight or train segment."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    operator: str = Field(min_length=1)
    service_number: str | None = None

    departure_city: str = Field(min_length=1)
    arrival_city: str = Field(min_length=1)

    departure_terminal: str | None = None
    arrival_terminal: str | None = None

    departure_at: datetime | None = None
    arrival_at: datetime | None = None

    duration_minutes: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_schedule(self) -> "TransportSegment":
        """Validate timezone-aware departure and arrival timestamps."""

        for timestamp in (self.departure_at, self.arrival_at):
            if timestamp is not None and timestamp.utcoffset() is None:
                raise ValueError("Transport timestamps must include a timezone.")

        if self.departure_at and self.arrival_at:
            if self.arrival_at <= self.departure_at:
                raise ValueError("Arrival must occur after departure.")

        return self


class TransportOption(BaseModel):
    """Represent a complete flight or train journey option."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    option_id: str = Field(min_length=1)

    transport_mode: TransportMode
    journey_type: JourneyType

    segments: list[TransportSegment] = Field(min_length=1)

    travel_class: str | None = None
    total_duration_minutes: int | None = Field(default=None, gt=0)

    travellers: int = Field(gt=0)

    total_price: TravelPrice

    availability: AvailabilityStatus = "unknown"

    refundable: bool | None = None
    baggage_allowance: str | None = None

    booking_url: HttpUrl | None = None
    provider_offer_id: str | None = None

    source: DataSource

    @model_validator(mode="after")
    def validate_source(self) -> "TransportOption":
        """Prevent estimated or mock information from claiming live status."""

        if self.source.source_type in ("llm", "mock"):
            if self.total_price.price_type == "live":
                raise ValueError("LLM or mock sources cannot provide live prices.")

            if self.availability != "unknown":
                raise ValueError("Unverified sources cannot confirm availability.")

        if self.source.source_type == "mock":
            if self.total_price.price_type != "mock":
                raise ValueError("Mock transport options must use mock pricing.")

        return self


class TransportRecommendations(BaseModel):
    """Represent the transport options available for a travel plan."""

    model_config = ConfigDict(extra="forbid")

    options: list[TransportOption] = Field(default_factory=list)