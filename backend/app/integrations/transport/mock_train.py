
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from app.schemas.common import DataSource, TravelPrice
from app.schemas.transport import TransportOption, TransportSegment

from app.schemas.transport_search import (
    JourneySearchRequest,
    TransportProviderMode,
    TransportProviderResponse,
)

from app.integrations.transport.train import BaseTrainProvider


class MockTrainProvider(BaseTrainProvider):
    """Provide synthetic railway options for development and testing."""

    @property
    def name(self) -> str:
        """Return the mock railway provider name."""

        return "Mock Train Provider"

    @property
    def provider_mode(self) -> TransportProviderMode:
        """Identify this provider as a mock data source."""

        return "mock"

    def is_domestic_route(self, request: JourneySearchRequest) -> bool:
        """Determine whether the route is within the same country."""

        return request.origin.country_code == request.destination.country_code

    def supports_route(self, request: JourneySearchRequest) -> bool | None:
        """Determine whether the synthetic provider supports the request."""

        self.validate_request(request)

        same_city = (
            request.origin.city.strip().casefold()
            == request.destination.city.strip().casefold()
        )

        same_country = self.is_domestic_route(request)

        if same_city and same_country:
            return False

        if not same_country:
            return False

        return True

    def get_mock_scenarios(self, request: JourneySearchRequest) -> list[tuple[str, Decimal, int]]:
        """Return synthetic railway fare and duration scenarios."""

        return [
            ("Sleeper", Decimal("650.00"), 1080),
            ("AC 3 Tier", Decimal("1600.00"), 960),
            ("AC 2 Tier", Decimal("2400.00"), 960),
            ("AC First Class", Decimal("4200.00"), 900),
        ]

    def calculate_total_price(self, price_per_traveller: Decimal, travellers: int) -> Decimal:
        """Calculate the synthetic railway fare for all travellers."""

        if travellers <= 0:
            raise ValueError("Traveller count must be positive.")

        if not price_per_traveller.is_finite() or price_per_traveller < 0:
            raise ValueError("Price must be finite and non-negative.")

        return (price_per_traveller * travellers).quantize(Decimal("0.01"))

    def create_mock_option(self, request: JourneySearchRequest, travel_class: str, price_per_traveller: Decimal, duration_minutes: int, searched_at: datetime) -> TransportOption:
        """Create an explicitly labelled synthetic railway option."""

        total_price = self.calculate_total_price(
            price_per_traveller,
            request.travellers,
        )

        segment = TransportSegment(
            operator="Synthetic Railway Operator",
            service_number=None,
            departure_city=request.origin.city,
            arrival_city=request.destination.city,
            departure_terminal=None,
            arrival_terminal=None,
            departure_at=None,
            arrival_at=None,
            duration_minutes=duration_minutes,
        )

        price = TravelPrice(
            amount=total_price,
            currency="INR",
            amount_inr=total_price,
            price_type="mock",
            includes_taxes=None,
            checked_at=None,
        )

        source = DataSource(
            source_type="mock",
            provider=self.name,
            source_url=None,
            retrieved_at=searched_at,
        )

        return TransportOption(
            option_id=f"mock-train-{uuid4().hex}",
            transport_mode="train",
            journey_type=request.journey_type,
            segments=[segment],
            travel_class=travel_class,
            total_duration_minutes=duration_minutes,
            travellers=request.travellers,
            total_price=price,
            availability="unknown",
            refundable=None,
            baggage_allowance=None,
            booking_url=None,
            provider_offer_id=None,
            source=source,
        )

    def search_trains(self, request: JourneySearchRequest) -> TransportProviderResponse:
        """Generate synthetic railway search results."""

        self.validate_request(request)

        searched_at = datetime.now(timezone.utc)

        if self.supports_route(request) is False:
            return TransportProviderResponse(
                provider=self.name,
                provider_mode=self.provider_mode,
                request=request,
                status="unsupported_route",
                searched_at=searched_at,
                warnings=[
                    "This mock provider supports distinct domestic locations only.",
                    "This does not establish actual railway route availability.",
                ],
            )

        options: list[TransportOption] = []

        for travel_class, price_per_traveller, duration_minutes in self.get_mock_scenarios(request):
            option = self.create_mock_option(
                request=request,
                travel_class=travel_class,
                price_per_traveller=price_per_traveller,
                duration_minutes=duration_minutes,
                searched_at=searched_at,
            )

            maximum_price = request.maximum_price_inr
            option_price = option.total_price.amount_inr

            if maximum_price is not None:
                if option_price is None or option_price > maximum_price:
                    continue

            options.append(option)

        options.sort(key=lambda option: option.total_price.amount)

        return TransportProviderResponse(
            provider=self.name,
            provider_mode=self.provider_mode,
            request=request,
            status="success" if options else "no_results",
            options=options,
            searched_at=searched_at,
            warnings=[
                "All railway options are synthetic development data.",
                "Prices, travel classes and durations are testing scenarios.",
                "Actual railway connectivity and schedules have not been verified.",
                "Seat and berth availability have not been verified.",
                "These options cannot be booked.",
            ],
        )
