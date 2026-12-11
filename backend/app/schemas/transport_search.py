from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator, computed_field

from app.schemas.transport import TransportMode, TransportOption

SearchJourneyType = Literal["outbound", "return"]

TransportSearchStatus = Literal["success","no_results","unsupported_route","failed","not_required",]

TransportProviderMode = Literal["live", "mock"]


class TransportLocation(BaseModel):
    """Represent a location used in transportation searches."""

    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True,)
    city: str = Field(min_length=1)
    country_code: str = Field(pattern=r"^[A-Z]{2}$")
    region: str | None = None
    airport_code: str | None = Field( default=None, pattern=r"^[A-Z]{3}$",)

    railway_station_code: str | None = Field( default=None, min_length=1,)

class TransportSearchRequest(BaseModel):
    """Represent the complete transportation requirements of a trip."""

    model_config = ConfigDict( extra="forbid", str_strip_whitespace=True,)
    origin: TransportLocation
    destination: TransportLocation
    departure_date: date
    return_date: date

    duration_days: int = Field(gt=0)
    travellers: int = Field(gt=0)

    total_trip_budget_inr: Decimal = Field( gt=0, max_digits=14, decimal_places=2,)

    transport_budget_inr: Decimal | None = Field( default=None, gt=0, max_digits=14, decimal_places=2,)

    preferred_modes: list[TransportMode] = Field( default_factory=lambda: ["flight", "train"], min_length=1,)

    @model_validator(mode="after")
    def validate_search_request(self) -> "TransportSearchRequest":
        """Validate dates, budget and transportation preferences."""

        if self.return_date < self.departure_date:
            raise ValueError("Return date cannot be before departure date.")

        actual_duration = (self.return_date - self.departure_date).days + 1

        if actual_duration != self.duration_days:
            raise ValueError("Travel dates must match the requested trip duration.")

        if self.transport_budget_inr is not None:
            if self.transport_budget_inr > self.total_trip_budget_inr:
                raise ValueError("Transport budget cannot exceed the total trip budget.")

        if len(self.preferred_modes) != len(set(self.preferred_modes)):
            raise ValueError("Preferred transport modes must be unique.")

        return self

class JourneySearchRequest(BaseModel):
    """Represent an individual outbound or return journey search."""

    model_config = ConfigDict(extra="forbid")

    origin: TransportLocation
    destination: TransportLocation

    journey_type: SearchJourneyType
    transport_mode: TransportMode

    travel_date: date

    travellers: int = Field(gt=0)

    maximum_price_inr: Decimal | None = Field( default=None, gt=0, max_digits=14, decimal_places=2,)


class TransportProviderResponse(BaseModel):
    """Represent the result of an individual provider search."""

    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True,)

    provider: str = Field(min_length=1)
    provider_mode: TransportProviderMode

    request: JourneySearchRequest
    status: TransportSearchStatus

    options: list[TransportOption] = Field(default_factory=list)
    searched_at: datetime

    error_code: str | None = None
    error_message: str | None = None

    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_provider_response(self) -> "TransportProviderResponse":
        """Validate provider status, provenance and returned options."""

        if self.searched_at.utcoffset() is None:
            raise ValueError("Search timestamp must include timezone information.")

        if self.status == "success" and not self.options:
            raise ValueError("Successful searches must contain transport options.")

        if self.status != "success" and self.options:
            raise ValueError("Only successful searches can contain transport options.")

        if self.status == "failed":
            if not self.error_code or not self.error_message:
                raise ValueError("Failed searches require error information.")

        elif self.error_code is not None or self.error_message is not None:
            raise ValueError("Only failed searches can contain error information.")

        option_ids = set()

        for option in self.options:
            if option.option_id in option_ids:
                raise ValueError("Duplicate transport option ID.")

            option_ids.add(option.option_id)

            if option.transport_mode != self.request.transport_mode:
                raise ValueError("Transport mode does not match the request.")

            if option.journey_type != self.request.journey_type:
                raise ValueError("Journey type does not match the request.")

            if option.travellers != self.request.travellers:
                raise ValueError("Traveller count does not match the request.")

            if self.provider_mode == "mock":
                if option.source.source_type != "mock":
                    raise ValueError("Mock providers require mock sources.")

                if option.total_price.price_type != "mock":
                    raise ValueError("Mock providers require mock prices.")

                if option.availability != "unknown":
                    raise ValueError("Mock providers cannot confirm availability.")

                if option.booking_url or option.provider_offer_id:
                    raise ValueError("Mock options cannot contain booking references.")

            elif option.source.source_type != "api":
                raise ValueError("Live provider options require an API source.")

            elif option.total_price.price_type == "mock":
                raise ValueError("Live providers cannot return mock prices.")

        return self

class RoundTripTransportOption(BaseModel):
    """Represent a combination of independent outbound and return journeys."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    combination_id: str = Field(min_length=1)

    outbound: TransportOption
    return_journey: TransportOption

    @model_validator(mode="after")
    def validate_round_trip(self) -> "RoundTripTransportOption":
        """Validate journey direction and traveller consistency."""

        if self.outbound.journey_type != "outbound":
            raise ValueError(
                "Outbound transportation must use the outbound journey type."
            )

        if self.return_journey.journey_type != "return":
            raise ValueError(
                "Return transportation must use the return journey type."
            )

        if self.outbound.travellers != self.return_journey.travellers:
            raise ValueError(
                "Both journeys must have the same traveller count."
            )

        if self.outbound.option_id == self.return_journey.option_id:
            raise ValueError(
                "Outbound and return options must be different."
            )

        outbound_mock = self.outbound.total_price.price_type == "mock"
        return_mock = self.return_journey.total_price.price_type == "mock"

        if outbound_mock != return_mock:
            raise ValueError(
                "Mock and non-mock journeys cannot be combined."
            )

        if (
            self.outbound.availability == "unavailable"
            or self.return_journey.availability == "unavailable"
        ):
            raise ValueError(
                "Unavailable journeys cannot form a round-trip option."
            )

        outbound_arrival = self.outbound.segments[-1].arrival_at
        return_departure = self.return_journey.segments[0].departure_at

        if outbound_arrival and return_departure:
            if return_departure <= outbound_arrival:
                raise ValueError(
                    "Return departure must occur after outbound arrival."
                )

        return self

    @computed_field
    @property
    def total_price_inr(self) -> Decimal | None:
        """Calculate the combined transportation cost."""

        outbound_price = self.outbound.total_price.amount_inr
        return_price = self.return_journey.total_price.amount_inr

        if outbound_price is None or return_price is None:
            return None

        return outbound_price + return_price

    @computed_field
    @property
    def total_duration_minutes(self) -> int | None:
        """Calculate the combined journey duration."""

        outbound_duration = self.outbound.total_duration_minutes
        return_duration = self.return_journey.total_duration_minutes

        if outbound_duration is None or return_duration is None:
            return None

        return outbound_duration + return_duration

    @computed_field
    @property
    def is_mixed_mode(self) -> bool:
        """Determine whether the journeys use different transport modes."""

        return (
            self.outbound.transport_mode
            != self.return_journey.transport_mode
        )

    @computed_field
    @property
    def travellers(self) -> int:
        """Return the total number of travellers."""

        return self.outbound.travellers