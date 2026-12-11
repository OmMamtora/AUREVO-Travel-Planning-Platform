
import logging

from datetime import datetime, timezone
from uuid import uuid4

from pydantic import ValidationError

from app.integrations.transport.base import BaseTransportProvider
from app.integrations.transport.registry import TransportProviderRegistry

from app.integrations.transport.exceptions import (
    TransportProviderError,
    TransportProviderConfigurationError,
    TransportProviderTimeoutError,
    TransportProviderAuthenticationError,
    TransportProviderRateLimitError,
    TransportProviderResponseError,
    TransportProviderUnavailableError,
)

from app.schemas.transport import TransportOption

from app.schemas.transport_search import (
    TransportSearchRequest,
    JourneySearchRequest,
    TransportProviderMode,
    TransportProviderResponse,
    RoundTripTransportOption,
)

from app.schemas.transport_result import (
    TransportSearchResult,
    TransportResultStatus,
)

from app.services.transport_requests import (
    build_journey_requests,
    get_transport_budget,
    is_same_location,
    normalize_location_name,
)


logger = logging.getLogger(__name__)


class TransportSearchService:
    """Coordinate transportation provider searches and round-trip combinations."""

    def __init__(self, registry: TransportProviderRegistry, provider_mode: TransportProviderMode = "live") -> None:
        """Initialize the service with a transportation provider registry."""

        if provider_mode not in ("live", "mock"):
            raise ValueError("Unsupported transportation provider mode.")

        self.registry = registry
        self.provider_mode = provider_mode

    def get_error_code(self, error: Exception) -> str:
        """Convert provider exceptions into stable error codes."""

        error_types = (
            (TransportProviderTimeoutError, "PROVIDER_TIMEOUT"),
            (TransportProviderAuthenticationError, "PROVIDER_AUTHENTICATION"),
            (TransportProviderRateLimitError, "PROVIDER_RATE_LIMIT"),
            (TransportProviderConfigurationError, "PROVIDER_CONFIGURATION"),
            (TransportProviderResponseError, "INVALID_PROVIDER_RESPONSE"),
            (TransportProviderUnavailableError, "PROVIDER_UNAVAILABLE"),
            (ValidationError, "INVALID_PROVIDER_RESPONSE"),
        )

        for error_type, error_code in error_types:
            if isinstance(error, error_type):
                return error_code

        return "PROVIDER_ERROR"

    def create_failed_response(self, request: JourneySearchRequest, provider_name: str, error_code: str, error_message: str) -> TransportProviderResponse:
        """Create a structured provider failure without exposing secrets."""

        return TransportProviderResponse(
            provider=provider_name,
            provider_mode=self.provider_mode,
            request=request,
            status="failed",
            searched_at=datetime.now(timezone.utc),
            error_code=error_code,
            error_message=error_message,
        )

    def execute_provider_search(self, provider: BaseTransportProvider, request: JourneySearchRequest) -> TransportProviderResponse:
        """Execute an individual provider search with controlled error handling."""

        try:
            response = provider.execute_search(request)

            return TransportProviderResponse.model_validate(
                response.model_dump(round_trip=True)
            )

        except (TransportProviderError, ValidationError) as error:
            error_code = self.get_error_code(error)

            logger.warning(
                "Transport provider search failed: provider=%s code=%s",
                provider.name,
                error_code,
            )

            return self.create_failed_response(
                request=request,
                provider_name=provider.name,
                error_code=error_code,
                error_message="The transportation provider could not complete the search.",
            )

    def search_journey(self, request: JourneySearchRequest) -> list[TransportProviderResponse]:
        """Execute a journey search using all matching providers."""

        providers = self.registry.get_providers(
            transport_mode=request.transport_mode,
            provider_mode=self.provider_mode,
        )

        if not providers:
            return [
                self.create_failed_response(
                    request=request,
                    provider_name="Transport Registry",
                    error_code="NO_PROVIDER_CONFIGURED",
                    error_message="No matching transportation provider is configured.",
                )
            ]

        responses: list[TransportProviderResponse] = []

        for provider in providers:
            response = self.execute_provider_search(
                provider=provider,
                request=request,
            )

            responses.append(response)

        return responses

    def is_option_usable(self, option: TransportOption, request: JourneySearchRequest) -> bool:
        """Perform preliminary route, price and availability checks."""

        if option.transport_mode != request.transport_mode:
            return False

        if option.journey_type != request.journey_type:
            return False

        if option.travellers != request.travellers:
            return False

        if option.availability == "unavailable":
            return False

        if not option.segments:
            return False

        if self.provider_mode == "mock":
            if option.source.source_type != "mock":
                return False

            if option.total_price.price_type != "mock":
                return False

        elif option.source.source_type != "api" or option.total_price.price_type == "mock":
            return False

        departure_city = option.segments[0].departure_city
        arrival_city = option.segments[-1].arrival_city

        if normalize_location_name(departure_city) != normalize_location_name(request.origin.city):
            return False

        if normalize_location_name(arrival_city) != normalize_location_name(request.destination.city):
            return False

        price = option.total_price.amount_inr

        if price is None or not price.is_finite() or price < 0:
            return False

        if request.maximum_price_inr is not None:
            if price > request.maximum_price_inr:
                return False

        return True

    def collect_options(self, responses: list[TransportProviderResponse]) -> tuple[list[TransportOption], list[TransportOption]]:
        """Collect usable outbound and return transportation options."""

        outbound_options: list[TransportOption] = []
        return_options: list[TransportOption] = []

        seen_ids: set[str] = set()

        for response in responses:
            if response.status != "success":
                continue

            for option in response.options:
                if not self.is_option_usable(option, response.request):
                    continue

                if option.option_id in seen_ids:
                    continue

                seen_ids.add(option.option_id)

                if option.journey_type == "outbound":
                    outbound_options.append(option)

                elif option.journey_type == "return":
                    return_options.append(option)

        return outbound_options, return_options

    def build_round_trip_options(self, request: TransportSearchRequest, outbound_options: list[TransportOption], return_options: list[TransportOption]) -> list[RoundTripTransportOption]:
        """Generate affordable combinations of outbound and return journeys."""

        maximum_budget = get_transport_budget(request)

        combinations: list[RoundTripTransportOption] = []

        seen_pairs: set[tuple[str, str]] = set()

        for outbound in outbound_options:
            for return_journey in return_options:
                pair = (
                    outbound.option_id,
                    return_journey.option_id,
                )

                if pair in seen_pairs:
                    continue

                seen_pairs.add(pair)

                outbound_price = outbound.total_price.amount_inr
                return_price = return_journey.total_price.amount_inr

                if outbound_price is None or return_price is None:
                    continue

                if outbound_price + return_price > maximum_budget:
                    continue

                if normalize_location_name(outbound.segments[0].departure_city) != normalize_location_name(return_journey.segments[-1].arrival_city):
                    continue

                if normalize_location_name(outbound.segments[-1].arrival_city) != normalize_location_name(return_journey.segments[0].departure_city):
                    continue

                try:
                    combination = RoundTripTransportOption(
                        combination_id=f"round-trip-{uuid4().hex}",
                        outbound=outbound,
                        return_journey=return_journey,
                    )

                except ValidationError:
                    continue

                combinations.append(combination)

        return combinations

    def determine_result_status(self, responses: list[TransportProviderResponse], outbound_options: list[TransportOption], return_options: list[TransportOption], combinations: list[RoundTripTransportOption]) -> TransportResultStatus:
        """Determine the overall transportation search status."""

        has_failures = any(
            response.status == "failed"
            for response in responses
        )

        has_options = bool(outbound_options or return_options)

        if combinations:
            return "partial" if has_failures else "success"

        if has_options:
            return "partial"

        if has_failures:
            return "failed"

        return "no_results"

    def collect_warnings(self, responses: list[TransportProviderResponse], outbound_options: list[TransportOption], return_options: list[TransportOption], combinations: list[RoundTripTransportOption]) -> list[str]:
        """Collect provider warnings and explain incomplete search results."""

        warnings: list[str] = []

        for response in responses:
            warnings.extend(response.warnings)

            if response.status == "failed":
                warnings.append(
                    f"{response.provider}: {response.error_code}"
                )

            elif response.status == "unsupported_route":
                warnings.append(
                    f"{response.provider} does not support the requested route."
                )

        if not outbound_options:
            warnings.append("No usable outbound transportation options were found.")

        if not return_options:
            warnings.append("No usable return transportation options were found.")

        if outbound_options and return_options and not combinations:
            warnings.append(
                "No compatible round-trip combination fits the current transportation budget and constraints."
            )

        if self.provider_mode == "mock":
            warnings.append(
                "All transportation options are synthetic and cannot be booked."
            )

        if combinations:
            warnings.append(
                "Round-trip affordability is preliminary and excludes other trip expenses."
            )

        return list(dict.fromkeys(warnings))

    def search(self, request: TransportSearchRequest) -> TransportSearchResult:
        """Execute a complete transportation search for a trip."""

        request = TransportSearchRequest.model_validate(
            request.model_dump(round_trip=True)
        )

        if is_same_location(request.origin, request.destination):
            return TransportSearchResult(
                request=request,
                provider_mode=self.provider_mode,
                status="not_required",
                searched_at=datetime.now(timezone.utc),
                warnings=[
                    "Origin and destination appear to be the same city.",
                    "Local transportation may still be required.",
                ],
            )

        journey_requests = build_journey_requests(request)

        provider_responses: list[TransportProviderResponse] = []

        for journey_request in journey_requests:
            responses = self.search_journey(journey_request)

            provider_responses.extend(responses)

        outbound_options, return_options = self.collect_options(
            provider_responses
        )

        combinations = self.build_round_trip_options(
            request=request,
            outbound_options=outbound_options,
            return_options=return_options,
        )

        status = self.determine_result_status(
            responses=provider_responses,
            outbound_options=outbound_options,
            return_options=return_options,
            combinations=combinations,
        )

        warnings = self.collect_warnings(
            responses=provider_responses,
            outbound_options=outbound_options,
            return_options=return_options,
            combinations=combinations,
        )

        return TransportSearchResult(
            request=request,
            provider_mode=self.provider_mode,
            status=status,
            journey_requests=journey_requests,
            provider_responses=provider_responses,
            outbound_options=outbound_options,
            return_options=return_options,
            round_trip_options=combinations,
            warnings=warnings,
            searched_at=datetime.now(timezone.utc),
        )
