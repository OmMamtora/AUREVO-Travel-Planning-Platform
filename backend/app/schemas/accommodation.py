from datetime import date

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

from app.schemas.common import AvailabilityStatus, DataSource, TravelPrice


class AccommodationOption(BaseModel):
    """Represent a hotel or accommodation option."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    option_id: str = Field(min_length=1)

    hotel_name: str = Field(min_length=1)
    city: str = Field(min_length=1)
    country_code: str = Field(pattern=r"^[A-Z]{2}$")

    address: str | None = None

    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    star_rating: int | None = Field(default=None, ge=1, le=5)
    guest_rating: float | None = Field(default=None, ge=0, le=10)
    review_count: int | None = Field(default=None, ge=0)

    check_in: date
    check_out: date

    nights: int = Field(gt=0)
    travellers: int = Field(gt=0)
    rooms: int = Field(gt=0)

    room_type: str | None = None

    price_per_night: TravelPrice | None = None
    total_price: TravelPrice

    amenities: list[str] = Field(default_factory=list)

    breakfast_included: bool | None = None
    free_cancellation: bool | None = None

    availability: AvailabilityStatus = "unknown"

    image_url: HttpUrl | None = None
    booking_url: HttpUrl | None = None

    provider_hotel_id: str | None = None
    provider_offer_id: str | None = None

    source: DataSource

    @model_validator(mode="after")
    def validate_stay(self) -> "AccommodationOption":
        """Validate accommodation dates and number of nights."""

        if self.check_out <= self.check_in:
            raise ValueError("Check-out must be after check-in.")

        actual_nights = (self.check_out - self.check_in).days

        if self.nights != actual_nights:
            raise ValueError("Number of nights does not match the stay dates.")

        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Latitude and longitude must be provided together.")

        return self

    @model_validator(mode="after")
    def validate_source(self) -> "AccommodationOption":
        """Prevent unverified sources from claiming live hotel information."""

        prices = [self.total_price]

        if self.price_per_night is not None:
            prices.append(self.price_per_night)

        if self.source.source_type in ("llm", "mock"):
            if any(price.price_type == "live" for price in prices):
                raise ValueError("LLM or mock sources cannot provide live prices.")

            if self.availability != "unknown":
                raise ValueError("Unverified sources cannot confirm availability.")

        if self.source.source_type == "mock":
            if any(price.price_type != "mock" for price in prices):
                raise ValueError("Mock accommodation must use mock pricing.")

        return self


class AccommodationRecommendations(BaseModel):
    """Represent the accommodation options for a travel plan."""

    model_config = ConfigDict(extra="forbid")

    options: list[AccommodationOption] = Field(default_factory=list)