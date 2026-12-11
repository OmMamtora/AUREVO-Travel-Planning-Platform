
import unittest

from datetime import date
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

from app.integrations.transport.factory import create_transport_registry
from app.integrations.transport.mock_flight import MockFlightProvider
from app.integrations.transport.mock_train import MockTrainProvider

from app.integrations.transport.exceptions import (
    TransportProviderConfigurationError,
    TransportProviderTimeoutError,
)

from app.schemas.destination import DestinationRecommendation
from app.schemas.planning import TravelDetails

from app.schemas.transport_search import (
    TransportLocation,
    TransportSearchRequest,
)

from app.services.transport_requests import (
    normalize_location_name,
    is_same_location,
    build_transport_search_request,
    get_transport_budget,
    build_journey_requests,
)

from app.services.transport_service import TransportSearchService
from app.workflows.state import initialize_travel_state


class TestTransportRegistryFactory(unittest.TestCase):
    """Test transportation provider initialization."""

    def test_mock_registry(self):
        registry = create_transport_registry("mock")

        self.assertEqual(len(registry.list_providers()), 2)

    def test_live_registry(self):
        registry = create_transport_registry("live")

        self.assertEqual(registry.list_providers(), [])

    def test_default_registry_is_live(self):
        registry = create_transport_registry()

        self.assertEqual(registry.list_providers(), [])

    def test_custom_provider_registration(self):
        provider = MockFlightProvider()

        registry = create_transport_registry(
            "mock",
            providers=[provider],
        )

        self.assertEqual(
            registry.get_providers("flight", "mock"),
            [provider],
        )

    def test_mixed_provider_modes_rejected(self):
        with self.assertRaises(TransportProviderConfigurationError):
            create_transport_registry(
                "live",
                providers=[MockFlightProvider()],
            )

    def test_invalid_provider_mode(self):
        with self.assertRaises(TransportProviderConfigurationError):
            create_transport_registry("invalid")


class TestTransportRequestBuilder(unittest.TestCase):
    """Test transportation request generation."""

    def setUp(self):
        self.request = TransportSearchRequest(
            origin=TransportLocation(
                city="Pune",
                country_code="IN",
            ),
            destination=TransportLocation(
                city="Delhi",
                country_code="IN",
            ),
            departure_date=date(2027, 1, 10),
            return_date=date(2027, 1, 19),
            duration_days=10,
            travellers=2,
            total_trip_budget_inr=150000,
        )

    def test_location_normalization(self):
        self.assertEqual(
            normalize_location_name("  NEW   DELHI "),
            "new delhi",
        )

    def test_same_location(self):
        location = TransportLocation(
            city="PUNE",
            country_code="IN",
        )

        self.assertTrue(
            is_same_location(self.request.origin, location)
        )

    def test_different_locations(self):
        self.assertFalse(
            is_same_location(
                self.request.origin,
                self.request.destination,
            )
        )

    def test_same_city_different_country(self):
        location = TransportLocation(
            city="Pune",
            country_code="US",
        )

        self.assertFalse(
            is_same_location(self.request.origin, location)
        )

    def test_default_transport_budget(self):
        self.assertEqual(
            get_transport_budget(self.request),
            Decimal("150000"),
        )

    def test_explicit_transport_budget(self):
        self.request.transport_budget_inr = Decimal("20000")

        self.assertEqual(
            get_transport_budget(self.request),
            Decimal("20000"),
        )

    def test_four_journey_requests(self):
        requests = build_journey_requests(self.request)

        self.assertEqual(len(requests), 4)

    def test_outbound_direction(self):
        requests = build_journey_requests(self.request)

        outbound = [
            request for request in requests
            if request.journey_type == "outbound"
        ]

        self.assertEqual(len(outbound), 2)

        for request in outbound:
            self.assertEqual(request.origin.city, "Pune")
            self.assertEqual(request.destination.city, "Delhi")

    def test_return_direction(self):
        requests = build_journey_requests(self.request)

        return_requests = [
            request for request in requests
            if request.journey_type == "return"
        ]

        self.assertEqual(len(return_requests), 2)

        for request in return_requests:
            self.assertEqual(request.origin.city, "Delhi")
            self.assertEqual(request.destination.city, "Pune")

    def test_journey_dates(self):
        requests = build_journey_requests(self.request)

        for request in requests:
            if request.journey_type == "outbound":
                self.assertEqual(
                    request.travel_date,
                    date(2027, 1, 10),
                )
            else:
                self.assertEqual(
                    request.travel_date,
                    date(2027, 1, 19),
                )

    def test_traveller_consistency(self):
        requests = build_journey_requests(self.request)

        for request in requests:
            self.assertEqual(request.travellers, 2)

    def test_flight_only_requests(self):
        self.request.preferred_modes = ["flight"]

        requests = build_journey_requests(self.request)

        self.assertEqual(len(requests), 2)

        for request in requests:
            self.assertEqual(request.transport_mode, "flight")

    def test_same_city_requires_no_journeys(self):
        self.request.destination = self.request.origin

        self.assertEqual(
            build_journey_requests(self.request),
            [],
        )

    def test_no_arbitrary_budget_split(self):
        self.request.transport_budget_inr = Decimal("20000")

        requests = build_journey_requests(self.request)

        for request in requests:
            self.assertEqual(
                request.maximum_price_inr,
                Decimal("20000"),
            )

    def test_build_request_from_state(self):
        state = initialize_travel_state(
            budget=150000,
            duration_days=10,
            trip_id=uuid4(),
            user_id=uuid4(),
        )

        state["selected_destination"] = DestinationRecommendation(
            destination="Delhi",
            country="India",
            country_code="IN",
            state="Delhi",
            trip_type="domestic",
            duration_days=10,
            estimated_budget_inr=50000,
            local_currency="INR",
            visa_required=None,
            passport_required=None,
            highlights=["Heritage"],
            reason="Synthetic test destination.",
        )

        state["travel_details"] = TravelDetails(
            departure_city="Pune",
            departure_country_code="IN",
            start_date=date(2027, 1, 10),
            end_date=date(2027, 1, 19),
            travellers=2,
        )

        request = build_transport_search_request(state)

        self.assertEqual(request.origin.city, "Pune")
        self.assertEqual(request.destination.city, "Delhi")
        self.assertEqual(request.travellers, 2)
        self.assertEqual(request.total_trip_budget_inr, Decimal("150000"))

    def test_missing_selected_destination(self):
        state = initialize_travel_state(
            budget=150000,
            duration_days=10,
            trip_id=uuid4(),
            user_id=uuid4(),
        )

        with self.assertRaises(ValueError):
            build_transport_search_request(state)


class TestTransportSearchService(unittest.TestCase):
    """Test complete transportation search orchestration."""

    def setUp(self):
        self.registry = create_transport_registry("mock")

        self.service = TransportSearchService(
            registry=self.registry,
            provider_mode="mock",
        )

        self.request = TransportSearchRequest(
            origin=TransportLocation(
                city="Pune",
                country_code="IN",
            ),
            destination=TransportLocation(
                city="Delhi",
                country_code="IN",
            ),
            departure_date=date(2027, 1, 10),
            return_date=date(2027, 1, 19),
            duration_days=10,
            travellers=2,
            total_trip_budget_inr=150000,
        )

    def test_successful_search(self):
        result = self.service.search(self.request)

        self.assertEqual(result.status, "success")

    def test_four_provider_responses(self):
        result = self.service.search(self.request)

        self.assertEqual(len(result.provider_responses), 4)

    def test_outbound_option_count(self):
        result = self.service.search(self.request)

        self.assertEqual(result.total_outbound_options, 7)

    def test_return_option_count(self):
        result = self.service.search(self.request)

        self.assertEqual(result.total_return_options, 7)

    def test_round_trip_combination_count(self):
        result = self.service.search(self.request)

        self.assertEqual(result.total_round_trip_options, 49)

    def test_mixed_mode_combinations(self):
        result = self.service.search(self.request)

        combinations = [
            option for option in result.round_trip_options
            if option.is_mixed_mode
        ]

        self.assertEqual(len(combinations), 24)

    def test_combined_budget_filtering(self):
        self.request.transport_budget_inr = Decimal("20000")

        result = self.service.search(self.request)

        self.assertTrue(result.round_trip_options)

        for option in result.round_trip_options:
            self.assertLessEqual(
                option.total_price_inr,
                Decimal("20000"),
            )

    def test_individually_affordable_but_combined_expensive(self):
        self.request.transport_budget_inr = Decimal("2000")

        result = self.service.search(self.request)

        self.assertTrue(result.outbound_options)
        self.assertTrue(result.return_options)
        self.assertEqual(result.round_trip_options, [])
        self.assertEqual(result.status, "partial")

    def test_no_affordable_options(self):
        self.request.transport_budget_inr = Decimal("500")

        result = self.service.search(self.request)

        self.assertEqual(result.status, "no_results")
        self.assertEqual(result.round_trip_options, [])

    def test_same_city_trip(self):
        self.request.destination = self.request.origin

        result = self.service.search(self.request)

        self.assertEqual(result.status, "not_required")
        self.assertEqual(result.provider_responses, [])

    def test_international_mock_trip(self):
        self.request.destination = TransportLocation(
            city="Dubai",
            country_code="AE",
        )

        result = self.service.search(self.request)

        self.assertEqual(result.status, "success")
        self.assertEqual(result.total_outbound_options, 3)
        self.assertEqual(result.total_return_options, 3)
        self.assertEqual(result.total_round_trip_options, 6)

    def test_unsupported_train_route(self):
        self.request.destination = TransportLocation(
            city="Dubai",
            country_code="AE",
        )

        result = self.service.search(self.request)

        unsupported = [
            response for response in result.provider_responses
            if response.status == "unsupported_route"
        ]

        self.assertEqual(len(unsupported), 2)

    def test_mock_result_label(self):
        result = self.service.search(self.request)

        self.assertTrue(result.is_mock)

    def test_mock_prices_preserved(self):
        result = self.service.search(self.request)

        for option in result.outbound_options + result.return_options:
            self.assertEqual(option.total_price.price_type, "mock")

    def test_unique_combination_ids(self):
        result = self.service.search(self.request)

        ids = [
            option.combination_id
            for option in result.round_trip_options
        ]

        self.assertEqual(len(ids), len(set(ids)))

    def test_provider_failure_with_alternative(self):
        flight_provider = self.registry.get_provider(
            "Mock Flight Provider"
        )

        with patch.object(
            flight_provider,
            "search",
            side_effect=TransportProviderTimeoutError("Timeout"),
        ):
            result = self.service.search(self.request)

        self.assertEqual(result.status, "partial")
        self.assertEqual(result.failed_searches, 2)
        self.assertEqual(result.total_round_trip_options, 16)

    def test_all_providers_fail(self):
        flight_provider = self.registry.get_provider(
            "Mock Flight Provider"
        )

        train_provider = self.registry.get_provider(
            "Mock Train Provider"
        )

        with patch.object(
            flight_provider,
            "search",
            side_effect=TransportProviderTimeoutError("Timeout"),
        ):
            with patch.object(
                train_provider,
                "search",
                side_effect=TransportProviderTimeoutError("Timeout"),
            ):
                result = self.service.search(self.request)

        self.assertEqual(result.status, "failed")
        self.assertEqual(result.failed_searches, 4)

    def test_missing_provider_configuration(self):
        registry = create_transport_registry("live")

        service = TransportSearchService(
            registry=registry,
            provider_mode="live",
        )

        result = service.search(self.request)

        self.assertEqual(result.status, "failed")
        self.assertEqual(result.failed_searches, 4)

    def test_no_silent_mock_fallback(self):
        service = TransportSearchService(
            registry=self.registry,
            provider_mode="live",
        )

        result = service.search(self.request)

        self.assertEqual(result.status, "failed")
        self.assertEqual(result.outbound_options, [])
        self.assertEqual(result.return_options, [])

    def test_missing_return_options(self):
        flight_provider = self.registry.get_provider(
            "Mock Flight Provider"
        )

        original_search = flight_provider.search

        def search_with_missing_return(request):
            response = original_search(request)

            if request.journey_type == "return":
                response.status = "no_results"
                response.options = []

            return response

        self.request.preferred_modes = ["flight"]

        with patch.object(
            flight_provider,
            "search",
            side_effect=search_with_missing_return,
        ):
            result = self.service.search(self.request)

        self.assertEqual(result.status, "partial")
        self.assertTrue(result.outbound_options)
        self.assertEqual(result.return_options, [])
        self.assertEqual(result.round_trip_options, [])

    def test_unknown_inr_price_excluded(self):
        journey = build_journey_requests(self.request)[0]

        provider = MockFlightProvider()

        option = provider.execute_search(journey).options[0]

        option.total_price.currency = "USD"
        option.total_price.amount_inr = None

        self.assertFalse(
            self.service.is_option_usable(option, journey)
        )

    def test_unavailable_option_excluded(self):
        journey = build_journey_requests(self.request)[0]

        provider = MockFlightProvider()

        option = provider.execute_search(journey).options[0]

        option.availability = "unavailable"

        self.assertFalse(
            self.service.is_option_usable(option, journey)
        )

    def test_incorrect_route_excluded(self):
        journey = build_journey_requests(self.request)[0]

        provider = MockFlightProvider()

        option = provider.execute_search(journey).options[0]

        option.segments[0].arrival_city = "Mumbai"

        self.assertFalse(
            self.service.is_option_usable(option, journey)
        )

    def test_search_warnings(self):
        result = self.service.search(self.request)

        self.assertTrue(result.warnings)

        self.assertTrue(
            any(
                "synthetic" in warning.lower()
                for warning in result.warnings
            )
        )

    def test_timezone_aware_result(self):
        result = self.service.search(self.request)

        self.assertIsNotNone(
            result.searched_at.utcoffset()
        )

    def test_flight_only_search(self):
        self.request.preferred_modes = ["flight"]

        result = self.service.search(self.request)

        self.assertEqual(result.total_round_trip_options, 9)

    def test_train_only_search(self):
        self.request.preferred_modes = ["train"]

        result = self.service.search(self.request)

        self.assertEqual(result.total_round_trip_options, 16)


if __name__ == "__main__":
    unittest.main(verbosity=2)
