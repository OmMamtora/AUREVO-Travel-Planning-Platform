
import unittest

from datetime import date
from decimal import Decimal

from app.integrations.transport.flight import BaseFlightProvider
from app.integrations.transport.mock_flight import MockFlightProvider
from app.integrations.transport.registry import TransportProviderRegistry

from app.integrations.transport.exceptions import (
    TransportProviderConfigurationError,
)

from app.schemas.transport_search import (
    TransportLocation,
    JourneySearchRequest,
)


class TestFlightProvider(unittest.TestCase):
    """Test the flight provider interface and mock implementation."""

    def setUp(self) -> None:
        """Initialize a provider and a synthetic flight search request."""

        self.provider = MockFlightProvider()

        self.request = JourneySearchRequest(
            origin=TransportLocation(
                city="Pune",
                country_code="IN",
            ),
            destination=TransportLocation(
                city="Delhi",
                country_code="IN",
            ),
            journey_type="outbound",
            transport_mode="flight",
            travel_date=date(2027, 1, 10),
            travellers=2,
        )

    def test_abstract_flight_provider(self) -> None:
        """Verify that an incomplete flight provider cannot be instantiated."""

        with self.assertRaises(TypeError):
            BaseFlightProvider()

    def test_provider_name(self) -> None:
        """Verify the provider name."""

        self.assertEqual(
            self.provider.name,
            "Mock Flight Provider",
        )

    def test_transport_mode(self) -> None:
        """Verify that the provider supports flights."""

        self.assertEqual(
            self.provider.transport_mode,
            "flight",
        )

    def test_provider_mode(self) -> None:
        """Verify that the provider is explicitly identified as mock."""

        self.assertEqual(
            self.provider.provider_mode,
            "mock",
        )

    def test_domestic_route(self) -> None:
        """Verify domestic route classification."""

        self.assertTrue(
            self.provider.is_domestic_route(self.request)
        )

    def test_international_route(self) -> None:
        """Verify international route classification."""

        self.request.destination = TransportLocation(
            city="Dubai",
            country_code="AE",
        )

        self.assertFalse(
            self.provider.is_domestic_route(self.request)
        )

    def test_supported_route(self) -> None:
        """Verify that distinct locations support synthetic searches."""

        self.assertTrue(
            self.provider.supports_route(self.request)
        )

    def test_same_city_route(self) -> None:
        """Verify that identical city routes are rejected."""

        self.request.destination = TransportLocation(
            city="Pune",
            country_code="IN",
        )

        response = self.provider.execute_search(self.request)

        self.assertEqual(response.status, "unsupported_route")
        self.assertEqual(response.options, [])

    def test_case_insensitive_same_city(self) -> None:
        """Verify case-insensitive same-city validation."""

        self.request.destination = TransportLocation(
            city="PUNE",
            country_code="IN",
        )

        self.assertFalse(
            self.provider.supports_route(self.request)
        )

    def test_same_city_name_different_country(self) -> None:
        """Verify that city names alone do not determine route identity."""

        self.request.destination = TransportLocation(
            city="Pune",
            country_code="US",
        )

        self.assertTrue(
            self.provider.supports_route(self.request)
        )

    def test_total_price_calculation(self) -> None:
        """Verify pricing for multiple travellers."""

        total = self.provider.calculate_total_price(
            Decimal("4500.00"),
            2,
        )

        self.assertEqual(total, Decimal("9000.00"))

    def test_decimal_price_calculation(self) -> None:
        """Verify precise decimal calculations."""

        total = self.provider.calculate_total_price(
            Decimal("1250.75"),
            3,
        )

        self.assertEqual(total, Decimal("3752.25"))

    def test_invalid_traveller_count(self) -> None:
        """Verify that zero travellers are rejected."""

        with self.assertRaises(ValueError):
            self.provider.calculate_total_price(
                Decimal("4500.00"),
                0,
            )

    def test_negative_price(self) -> None:
        """Verify that negative prices are rejected."""

        with self.assertRaises(ValueError):
            self.provider.calculate_total_price(
                Decimal("-1000.00"),
                2,
            )

    def test_non_finite_price(self) -> None:
        """Verify that infinite prices are rejected."""

        with self.assertRaises(ValueError):
            self.provider.calculate_total_price(
                Decimal("Infinity"),
                2,
            )

    def test_successful_flight_search(self) -> None:
        """Verify successful synthetic flight generation."""

        response = self.provider.execute_search(self.request)

        self.assertEqual(response.status, "success")
        self.assertEqual(len(response.options), 3)

    def test_flight_option_mode(self) -> None:
        """Verify that all generated options are flights."""

        response = self.provider.execute_search(self.request)

        for option in response.options:
            self.assertEqual(option.transport_mode, "flight")

    def test_outbound_journey(self) -> None:
        """Verify outbound journey direction."""

        response = self.provider.execute_search(self.request)

        for option in response.options:
            self.assertEqual(option.journey_type, "outbound")

    def test_return_journey(self) -> None:
        """Verify return journey direction and locations."""

        self.request.journey_type = "return"

        self.request.origin, self.request.destination = (
            self.request.destination,
            self.request.origin,
        )

        response = self.provider.execute_search(self.request)

        for option in response.options:
            self.assertEqual(option.journey_type, "return")
            self.assertEqual(
                option.segments[0].departure_city,
                "Delhi",
            )
            self.assertEqual(
                option.segments[-1].arrival_city,
                "Pune",
            )

    def test_traveller_consistency(self) -> None:
        """Verify that every option matches the traveller count."""

        response = self.provider.execute_search(self.request)

        for option in response.options:
            self.assertEqual(option.travellers, 2)

    def test_total_price_includes_all_travellers(self) -> None:
        """Verify that option prices represent all travellers."""

        response = self.provider.execute_search(self.request)

        self.assertEqual(
            response.options[0].total_price.amount_inr,
            Decimal("9000.00"),
        )

    def test_mock_price_type(self) -> None:
        """Verify that mock prices cannot be confused with live prices."""

        response = self.provider.execute_search(self.request)

        for option in response.options:
            self.assertEqual(
                option.total_price.price_type,
                "mock",
            )

    def test_mock_source_type(self) -> None:
        """Verify that mock sources are explicitly labelled."""

        response = self.provider.execute_search(self.request)

        for option in response.options:
            self.assertEqual(option.source.source_type, "mock")

    def test_unknown_availability(self) -> None:
        """Verify that synthetic flights cannot confirm availability."""

        response = self.provider.execute_search(self.request)

        for option in response.options:
            self.assertEqual(option.availability, "unknown")

    def test_no_booking_references(self) -> None:
        """Verify that mock flights cannot contain booking references."""

        response = self.provider.execute_search(self.request)

        for option in response.options:
            self.assertIsNone(option.booking_url)
            self.assertIsNone(option.provider_offer_id)

    def test_no_fabricated_service_number(self) -> None:
        """Verify that mock flights do not claim actual flight numbers."""

        response = self.provider.execute_search(self.request)

        for option in response.options:
            for segment in option.segments:
                self.assertIsNone(segment.service_number)

    def test_no_fabricated_schedule(self) -> None:
        """Verify that mock flights do not claim actual schedules."""

        response = self.provider.execute_search(self.request)

        for option in response.options:
            for segment in option.segments:
                self.assertIsNone(segment.departure_at)
                self.assertIsNone(segment.arrival_at)

    def test_budget_filtering(self) -> None:
        """Verify that expensive options are excluded."""

        self.request.maximum_price_inr = Decimal("10000")

        response = self.provider.execute_search(self.request)

        self.assertEqual(len(response.options), 1)

        self.assertEqual(
            response.options[0].total_price.amount_inr,
            Decimal("9000.00"),
        )

    def test_exact_budget_match(self) -> None:
        """Verify that an option equal to the maximum price is accepted."""

        self.request.maximum_price_inr = Decimal("9000")

        response = self.provider.execute_search(self.request)

        self.assertEqual(response.status, "success")
        self.assertEqual(len(response.options), 1)

    def test_no_affordable_mock_options(self) -> None:
        """Verify that no results are returned for a small mock budget."""

        self.request.maximum_price_inr = Decimal("1000")

        response = self.provider.execute_search(self.request)

        self.assertEqual(response.status, "no_results")
        self.assertEqual(response.options, [])

    def test_price_sorting(self) -> None:
        """Verify ascending price ordering."""

        response = self.provider.execute_search(self.request)

        prices = [
            option.total_price.amount_inr
            for option in response.options
        ]

        self.assertEqual(prices, sorted(prices))

    def test_unique_option_ids(self) -> None:
        """Verify unique transportation option identifiers."""

        response = self.provider.execute_search(self.request)

        option_ids = [
            option.option_id
            for option in response.options
        ]

        self.assertEqual(
            len(option_ids),
            len(set(option_ids)),
        )

    def test_international_mock_search(self) -> None:
        """Verify synthetic international flight generation."""

        self.request.destination = TransportLocation(
            city="Dubai",
            country_code="AE",
        )

        response = self.provider.execute_search(self.request)

        self.assertEqual(response.status, "success")
        self.assertEqual(len(response.options), 3)

        self.assertEqual(
            response.options[0].total_price.amount_inr,
            Decimal("36000.00"),
        )

    def test_invalid_transport_mode(self) -> None:
        """Verify that train requests cannot be sent to flight providers."""

        self.request.transport_mode = "train"

        with self.assertRaises(TransportProviderConfigurationError):
            self.provider.execute_search(self.request)

    def test_search_timestamp(self) -> None:
        """Verify timezone-aware provider timestamps."""

        response = self.provider.execute_search(self.request)

        self.assertIsNotNone(
            response.searched_at.utcoffset()
        )

    def test_mock_disclosure(self) -> None:
        """Verify that synthetic results include warnings."""

        response = self.provider.execute_search(self.request)

        self.assertTrue(response.warnings)

        self.assertTrue(
            any(
                "synthetic" in warning.lower()
                for warning in response.warnings
            )
        )

    def test_registry_integration(self) -> None:
        """Verify registration of the mock flight provider."""

        registry = TransportProviderRegistry()

        registry.register(self.provider)

        providers = registry.get_providers(
            "flight",
            "mock",
        )

        self.assertEqual(providers, [self.provider])

    def test_mock_excluded_from_live_registry(self) -> None:
        """Verify that mock providers cannot become live fallbacks."""

        registry = TransportProviderRegistry()

        registry.register(self.provider)

        self.assertEqual(
            registry.get_providers("flight", "live"),
            [],
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
