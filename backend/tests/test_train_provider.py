
import unittest

from datetime import date
from decimal import Decimal

from app.integrations.transport.train import BaseTrainProvider
from app.integrations.transport.mock_train import MockTrainProvider
from app.integrations.transport.mock_flight import MockFlightProvider
from app.integrations.transport.registry import TransportProviderRegistry

from app.integrations.transport.exceptions import TransportProviderConfigurationError

from app.schemas.transport_search import TransportLocation, JourneySearchRequest


class TestTrainProvider(unittest.TestCase):
    """Test the railway provider interface and mock implementation."""

    def setUp(self) -> None:
        """Initialize a mock railway provider and search request."""

        self.provider = MockTrainProvider()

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
            transport_mode="train",
            travel_date=date(2027, 1, 10),
            travellers=2,
        )

    def test_abstract_train_provider(self) -> None:
        """Verify that an abstract provider cannot be instantiated."""

        with self.assertRaises(TypeError):
            BaseTrainProvider()

    def test_provider_name(self) -> None:
        """Verify the provider name."""

        self.assertEqual(self.provider.name, "Mock Train Provider")

    def test_transport_mode(self) -> None:
        """Verify that the provider supports trains."""

        self.assertEqual(self.provider.transport_mode, "train")

    def test_provider_mode(self) -> None:
        """Verify that the provider uses mock data."""

        self.assertEqual(self.provider.provider_mode, "mock")

    def test_domestic_route(self) -> None:
        """Verify domestic route classification."""

        self.assertTrue(self.provider.is_domestic_route(self.request))

    def test_international_route(self) -> None:
        """Verify international route classification."""

        self.request.destination = TransportLocation(
            city="Dubai",
            country_code="AE",
        )

        self.assertFalse(self.provider.is_domestic_route(self.request))

    def test_supported_domestic_route(self) -> None:
        """Verify support for distinct domestic locations."""

        self.assertTrue(self.provider.supports_route(self.request))

    def test_unsupported_international_route(self) -> None:
        """Verify the mock provider's domestic-only restriction."""

        self.request.destination = TransportLocation(
            city="Dubai",
            country_code="AE",
        )

        response = self.provider.execute_search(self.request)

        self.assertEqual(response.status, "unsupported_route")
        self.assertEqual(response.options, [])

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
        """Verify case-insensitive location comparison."""

        self.request.destination = TransportLocation(
            city="PUNE",
            country_code="IN",
        )

        self.assertFalse(self.provider.supports_route(self.request))

    def test_total_price_calculation(self) -> None:
        """Verify total railway fare calculation."""

        total = self.provider.calculate_total_price(
            Decimal("650.00"),
            2,
        )

        self.assertEqual(total, Decimal("1300.00"))

    def test_decimal_price_calculation(self) -> None:
        """Verify precise decimal arithmetic."""

        total = self.provider.calculate_total_price(
            Decimal("650.75"),
            3,
        )

        self.assertEqual(total, Decimal("1952.25"))

    def test_invalid_traveller_count(self) -> None:
        """Verify that zero travellers are rejected."""

        with self.assertRaises(ValueError):
            self.provider.calculate_total_price(
                Decimal("650.00"),
                0,
            )

    def test_negative_price(self) -> None:
        """Verify that negative railway fares are rejected."""

        with self.assertRaises(ValueError):
            self.provider.calculate_total_price(
                Decimal("-650.00"),
                2,
            )

    def test_non_finite_price(self) -> None:
        """Verify that non-finite prices are rejected."""

        with self.assertRaises(ValueError):
            self.provider.calculate_total_price(
                Decimal("Infinity"),
                2,
            )

    def test_successful_train_search(self) -> None:
        """Verify successful synthetic railway generation."""

        response = self.provider.execute_search(self.request)

        self.assertEqual(response.status, "success")
        self.assertEqual(len(response.options), 4)

    def test_supported_travel_classes(self) -> None:
        """Verify all synthetic travel classes."""

        response = self.provider.execute_search(self.request)

        travel_classes = {
            option.travel_class
            for option in response.options
        }

        self.assertEqual(
            travel_classes,
            {
                "Sleeper",
                "AC 3 Tier",
                "AC 2 Tier",
                "AC First Class",
            },
        )

    def test_train_option_mode(self) -> None:
        """Verify that every returned option is a train."""

        response = self.provider.execute_search(self.request)

        for option in response.options:
            self.assertEqual(option.transport_mode, "train")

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
            self.assertEqual(option.segments[0].departure_city, "Delhi")
            self.assertEqual(option.segments[-1].arrival_city, "Pune")

    def test_traveller_consistency(self) -> None:
        """Verify that options match the requested traveller count."""

        response = self.provider.execute_search(self.request)

        for option in response.options:
            self.assertEqual(option.travellers, 2)

    def test_total_price_includes_all_travellers(self) -> None:
        """Verify that prices include all travellers."""

        response = self.provider.execute_search(self.request)

        self.assertEqual(
            response.options[0].total_price.amount_inr,
            Decimal("1300.00"),
        )

    def test_mock_price_type(self) -> None:
        """Verify that all prices are explicitly labelled mock."""

        response = self.provider.execute_search(self.request)

        for option in response.options:
            self.assertEqual(option.total_price.price_type, "mock")

    def test_mock_source_type(self) -> None:
        """Verify that all sources are explicitly labelled mock."""

        response = self.provider.execute_search(self.request)

        for option in response.options:
            self.assertEqual(option.source.source_type, "mock")

    def test_unknown_availability(self) -> None:
        """Verify that seat availability is not fabricated."""

        response = self.provider.execute_search(self.request)

        for option in response.options:
            self.assertEqual(option.availability, "unknown")

    def test_no_booking_references(self) -> None:
        """Verify that mock options cannot contain booking references."""

        response = self.provider.execute_search(self.request)

        for option in response.options:
            self.assertIsNone(option.booking_url)
            self.assertIsNone(option.provider_offer_id)

    def test_no_fabricated_train_number(self) -> None:
        """Verify that actual train numbers are not invented."""

        response = self.provider.execute_search(self.request)

        for option in response.options:
            for segment in option.segments:
                self.assertIsNone(segment.service_number)

    def test_no_fabricated_schedule(self) -> None:
        """Verify that actual railway schedules are not invented."""

        response = self.provider.execute_search(self.request)

        for option in response.options:
            for segment in option.segments:
                self.assertIsNone(segment.departure_at)
                self.assertIsNone(segment.arrival_at)

    def test_budget_filtering(self) -> None:
        """Verify that expensive railway options are excluded."""

        self.request.maximum_price_inr = Decimal("4000")

        response = self.provider.execute_search(self.request)

        self.assertEqual(response.status, "success")
        self.assertEqual(len(response.options), 2)

        for option in response.options:
            self.assertLessEqual(
                option.total_price.amount_inr,
                Decimal("4000"),
            )

    def test_exact_budget_match(self) -> None:
        """Verify that an exact budget match is accepted."""

        self.request.maximum_price_inr = Decimal("1300")

        response = self.provider.execute_search(self.request)

        self.assertEqual(response.status, "success")
        self.assertEqual(len(response.options), 1)

    def test_no_affordable_options(self) -> None:
        """Verify that unaffordable synthetic searches return no results."""

        self.request.maximum_price_inr = Decimal("500")

        response = self.provider.execute_search(self.request)

        self.assertEqual(response.status, "no_results")
        self.assertEqual(response.options, [])

    def test_price_sorting(self) -> None:
        """Verify ascending railway price ordering."""

        response = self.provider.execute_search(self.request)

        prices = [
            option.total_price.amount_inr
            for option in response.options
        ]

        self.assertEqual(prices, sorted(prices))

    def test_unique_option_ids(self) -> None:
        """Verify that railway option identifiers are unique."""

        response = self.provider.execute_search(self.request)

        option_ids = [
            option.option_id
            for option in response.options
        ]

        self.assertEqual(len(option_ids), len(set(option_ids)))

    def test_positive_journey_duration(self) -> None:
        """Verify that synthetic journey durations are positive."""

        response = self.provider.execute_search(self.request)

        for option in response.options:
            self.assertGreater(option.total_duration_minutes, 0)

    def test_invalid_transport_mode(self) -> None:
        """Verify that flight requests cannot use the railway provider."""

        self.request.transport_mode = "flight"

        with self.assertRaises(TransportProviderConfigurationError):
            self.provider.execute_search(self.request)

    def test_search_timestamp(self) -> None:
        """Verify timezone-aware provider timestamps."""

        response = self.provider.execute_search(self.request)

        self.assertIsNotNone(response.searched_at.utcoffset())

    def test_mock_disclosure(self) -> None:
        """Verify that synthetic search results contain warnings."""

        response = self.provider.execute_search(self.request)

        self.assertTrue(
            any(
                "synthetic" in warning.lower()
                for warning in response.warnings
            )
        )

    def test_registry_integration(self) -> None:
        """Verify railway provider registration."""

        registry = TransportProviderRegistry()

        registry.register(self.provider)

        providers = registry.get_providers("train", "mock")

        self.assertEqual(providers, [self.provider])

    def test_mock_excluded_from_live_registry(self) -> None:
        """Verify that mock railway providers cannot be live fallbacks."""

        registry = TransportProviderRegistry()

        registry.register(self.provider)

        self.assertEqual(
            registry.get_providers("train", "live"),
            [],
        )

    def test_combined_provider_registry(self) -> None:
        """Verify that flight and railway providers coexist."""

        registry = TransportProviderRegistry()

        flight_provider = MockFlightProvider()

        registry.register(flight_provider)
        registry.register(self.provider)

        self.assertEqual(len(registry.list_providers()), 2)

        self.assertEqual(
            registry.get_providers("flight", "mock"),
            [flight_provider],
        )

        self.assertEqual(
            registry.get_providers("train", "mock"),
            [self.provider],
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
