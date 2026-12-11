
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

from app.schemas.transport import TransportOption
from app.schemas.transport_search import (
    JourneySearchRequest,
    TransportSearchRequest,
    TransportProviderMode,
    TransportProviderResponse,
    RoundTripTransportOption,
)


TransportResultStatus = Literal[
    "success",
    "partial",
    "no_results",
    "failed",
    "not_required",
]


class TransportSearchResult(BaseModel):
    """Represent the consolidated result of transportation searches."""

    model_config = ConfigDict(extra="forbid")

    request: TransportSearchRequest
    provider_mode: TransportProviderMode
    status: TransportResultStatus

    journey_requests: list[JourneySearchRequest] = Field(default_factory=list)
    provider_responses: list[TransportProviderResponse] = Field(default_factory=list)

    outbound_options: list[TransportOption] = Field(default_factory=list)
    return_options: list[TransportOption] = Field(default_factory=list)

    round_trip_options: list[RoundTripTransportOption] = Field(default_factory=list)

    warnings: list[str] = Field(default_factory=list)

    searched_at: datetime

    @model_validator(mode="after")
    def validate_result(self) -> "TransportSearchResult":
        """Validate result status and transportation consistency."""

        if self.searched_at.utcoffset() is None:
            raise ValueError("Search timestamp must include timezone information.")

        if self.status == "not_required":
            if any((
                self.journey_requests,
                self.provider_responses,
                self.outbound_options,
                self.return_options,
                self.round_trip_options,
            )):
                raise ValueError("Unnecessary transportation cannot contain search results.")

        if self.status == "success" and not self.round_trip_options:
            raise ValueError("Successful transportation searches require round-trip options.")

        if self.status in ("failed", "no_results") and self.round_trip_options:
            raise ValueError("Failed or empty searches cannot contain round-trip options.")

        outbound_ids = set()
        return_ids = set()

        for option in self.outbound_options:
            if option.journey_type != "outbound":
                raise ValueError("Invalid outbound journey direction.")

            if option.option_id in outbound_ids:
                raise ValueError("Duplicate outbound option ID.")

            outbound_ids.add(option.option_id)

        for option in self.return_options:
            if option.journey_type != "return":
                raise ValueError("Invalid return journey direction.")

            if option.option_id in return_ids:
                raise ValueError("Duplicate return option ID.")

            return_ids.add(option.option_id)

        if outbound_ids.intersection(return_ids):
            raise ValueError("Outbound and return option IDs must be distinct.")

        for response in self.provider_responses:
            if response.provider_mode != self.provider_mode:
                raise ValueError("Provider data modes cannot be mixed.")

            if response.request not in self.journey_requests:
                raise ValueError("Provider response contains an unexpected search request.")

        for option in self.outbound_options + self.return_options:
            if option.travellers != self.request.travellers:
                raise ValueError("Transportation traveller count does not match.")

            if option.transport_mode not in self.request.preferred_modes:
                raise ValueError("Unexpected transportation mode.")

            if self.provider_mode == "mock":
                if option.source.source_type != "mock":
                    raise ValueError("Mock results require mock sources.")

                if option.total_price.price_type != "mock":
                    raise ValueError("Mock results require mock prices.")

            elif option.total_price.price_type == "mock" or option.source.source_type != "api":
                raise ValueError("Live results cannot contain mock or non-API options.")

        combination_ids = set()

        outbound_lookup = {
            option.option_id: option
            for option in self.outbound_options
        }

        return_lookup = {
            option.option_id: option
            for option in self.return_options
        }

        for combination in self.round_trip_options:
            if combination.combination_id in combination_ids:
                raise ValueError("Duplicate round-trip combination ID.")

            combination_ids.add(combination.combination_id)

            if outbound_lookup.get(combination.outbound.option_id) != combination.outbound:
                raise ValueError("Unknown or inconsistent outbound option.")

            if return_lookup.get(combination.return_journey.option_id) != combination.return_journey:
                raise ValueError("Unknown or inconsistent return option.")

            budget = self.request.transport_budget_inr

            if budget is None:
                budget = self.request.total_trip_budget_inr

            if combination.total_price_inr is None:
                raise ValueError("Round-trip price in INR is required.")

            if combination.total_price_inr > budget:
                raise ValueError("Round-trip transportation exceeds the budget.")

        return self

    @computed_field
    @property
    def total_outbound_options(self) -> int:
        """Return the number of outbound options."""

        return len(self.outbound_options)

    @computed_field
    @property
    def total_return_options(self) -> int:
        """Return the number of return options."""

        return len(self.return_options)

    @computed_field
    @property
    def total_round_trip_options(self) -> int:
        """Return the number of round-trip combinations."""

        return len(self.round_trip_options)

    @computed_field
    @property
    def failed_searches(self) -> int:
        """Return the number of failed provider searches."""

        return sum(
            response.status == "failed"
            for response in self.provider_responses
        )

    @computed_field
    @property
    def has_round_trip_options(self) -> bool:
        """Determine whether complete transportation options exist."""

        return bool(self.round_trip_options)

    @computed_field
    @property
    def is_mock(self) -> bool:
        """Determine whether the result contains synthetic data."""

        return self.provider_mode == "mock"
