
import unittest

from datetime import date, datetime, timezone
from decimal import Decimal

from pydantic import ValidationError

from app.schemas.transport import TransportOption

from app.schemas.transport_search import (
    TransportLocation,
    TransportSearchRequest,
    JourneySearchRequest,
    TransportProviderResponse,
    RoundTripTransportOption,
)


class TestTransportSearchRequest(unittest.TestCase):
    """Test complete transportation search requests."""

    def setUp(self) -> None:
        self.data = {
            "origin": {
                "city": "Pune",
                "country_code": "IN",
            },
            "destination": {
                "city": "Delhi",
                "country_code": "IN",
            },
            "departure_date": date(2027, 1, 10),
            "return_date": date(2027, 1, 19),
            "duration_days": 10,
            "travellers": 2,
            "total_trip_budget_inr": 150000,
        }

    def test_valid_search_request(self) -> None:
        request = TransportSearchRequest(**self.data)

        self.assertEqual(request.travellers, 2)
        self.assertEqual(request.duration_days, 10)

    def test_default_transport_modes(self) -> None:
        request = TransportSearchRequest(**self.data)

        self.assertEqual(request.preferred_modes, ["flight", "train"])

    def test_optional_transport_budget(self) -> None:
        request = TransportSearchRequest(**self.data)

        self.assertIsNone(request.transport_budget_inr)

    def test_invalid_return_date(self) -> None:
        self.data["return_date"] = date(2027, 1, 9)

        with self.assertRaises(ValidationError):
            TransportSearchRequest(**self.data)

    def test_invalid_duration(self) -> None:
        self.data["duration_days"] = 5

        with self.assertRaises(ValidationError):
            TransportSearchRequest(**self.data)

    def test_invalid_travellers(self) -> None:
        self.data["travellers"] = 0

        with self.assertRaises(ValidationError):
            TransportSearchRequest(**self.data)

    def test_invalid_total_budget(self) -> None:
        self.data["total_trip_budget_inr"] = -1000

        with self.assertRaises(ValidationError):
            TransportSearchRequest(**self.data)

    def test_transport_budget_exceeds_total(self) -> None:
        self.data["transport_budget_inr"] = 200000

        with self.assertRaises(ValidationError):
            TransportSearchRequest(**self.data)

    def test_duplicate_transport_modes(self) -> None:
        self.data["preferred_modes"] = ["flight", "flight"]

        with self.assertRaises(ValidationError):
            TransportSearchRequest(**self.data)

    def test_single_day_trip(self) -> None:
        self.data["return_date"] = self.data["departure_date"]
        self.data["duration_days"] = 1

        request = TransportSearchRequest(**self.data)

        self.assertEqual(request.duration_days, 1)

    def test_invalid_country_code(self) -> None:
        with self.assertRaises(ValidationError):
            TransportLocation(city="Pune", country_code="IND")

    def test_invalid_airport_code(self) -> None:
        with self.assertRaises(ValidationError):
            TransportLocation(
                city="Pune",
                country_code="IN",
                airport_code="PUNE",
            )


class TestTransportProviderResponse(unittest.TestCase):
    """Test provider responses and source restrictions."""

    def setUp(self) -> None:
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

        self.option = TransportOption(
            option_id="mock-flight-001",
            transport_mode="flight",
            journey_type="outbound",
            segments=[
                {
                    "operator": "Mock Airline",
                    "departure_city": "Pune",
                    "arrival_city": "Delhi",
                }
            ],
            travellers=2,
            total_price={
                "amount": 13000,
                "currency": "INR",
                "price_type": "mock",
            },
            source={
                "source_type": "mock",
                "provider": "Mock Flight Provider",
            },
        )

        self.data = {
            "provider": "Mock Flight Provider",
            "provider_mode": "mock",
            "request": self.request,
            "status": "success",
            "options": [self.option],
            "searched_at": datetime.now(timezone.utc),
        }

    def test_successful_response(self) -> None:
        response = TransportProviderResponse(**self.data)

        self.assertEqual(len(response.options), 1)

    def test_empty_success_response(self) -> None:
        self.data["options"] = []

        with self.assertRaises(ValidationError):
            TransportProviderResponse(**self.data)

    def test_no_results_response(self) -> None:
        self.data["status"] = "no_results"
        self.data["options"] = []

        response = TransportProviderResponse(**self.data)

        self.assertEqual(response.options, [])

    def test_unsupported_route(self) -> None:
        self.data["status"] = "unsupported_route"
        self.data["options"] = []

        response = TransportProviderResponse(**self.data)

        self.assertEqual(response.status, "unsupported_route")

    def test_failed_response(self) -> None:
        self.data.update({
            "status": "failed",
            "options": [],
            "error_code": "TIMEOUT",
            "error_message": "Provider request timed out.",
        })

        response = TransportProviderResponse(**self.data)

        self.assertEqual(response.error_code, "TIMEOUT")

    def test_failed_response_without_error(self) -> None:
        self.data["status"] = "failed"
        self.data["options"] = []

        with self.assertRaises(ValidationError):
            TransportProviderResponse(**self.data)

    def test_missing_timezone(self) -> None:
        self.data["searched_at"] = datetime(2027, 1, 1)

        with self.assertRaises(ValidationError):
            TransportProviderResponse(**self.data)

    def test_duplicate_options(self) -> None:
        self.data["options"] = [self.option, self.option]

        with self.assertRaises(ValidationError):
            TransportProviderResponse(**self.data)

    def test_mismatched_travellers(self) -> None:
        self.option.travellers = 3

        with self.assertRaises(ValidationError):
            TransportProviderResponse(**self.data)

    def test_live_provider_rejects_mock(self) -> None:
        self.data["provider_mode"] = "live"

        with self.assertRaises(ValidationError):
            TransportProviderResponse(**self.data)

    def test_mock_booking_reference_rejected(self) -> None:
        self.option.provider_offer_id = "fake-offer"

        with self.assertRaises(ValidationError):
            TransportProviderResponse(**self.data)


class TestRoundTripTransportOption(unittest.TestCase):
    """Test combined outbound and return transportation."""

    def create_option(self, journey_type, mode, amount):
        return TransportOption(
            option_id=f"mock-{journey_type}",
            transport_mode=mode,
            journey_type=journey_type,
            segments=[
                {
                    "operator": "Mock Operator",
                    "departure_city": (
                        "Pune" if journey_type == "outbound" else "Delhi"
                    ),
                    "arrival_city": (
                        "Delhi" if journey_type == "outbound" else "Pune"
                    ),
                }
            ],
            total_duration_minutes=120,
            travellers=2,
            total_price={
                "amount": amount,
                "currency": "INR",
                "price_type": "mock",
            },
            source={
                "source_type": "mock",
                "provider": "Mock Provider",
            },
        )

    def setUp(self) -> None:
        self.outbound = self.create_option(
            "outbound", "flight", 13000
        )

        self.return_journey = self.create_option(
            "return", "train", 5000
        )

    def create_round_trip(self):
        return RoundTripTransportOption(
            combination_id="mock-round-trip",
            outbound=self.outbound,
            return_journey=self.return_journey,
        )

    def test_total_round_trip_price(self) -> None:
        result = self.create_round_trip()

        self.assertEqual(
            result.total_price_inr,
            Decimal("18000"),
        )

    def test_total_duration(self) -> None:
        result = self.create_round_trip()

        self.assertEqual(result.total_duration_minutes, 240)

    def test_mixed_transport_modes(self) -> None:
        result = self.create_round_trip()

        self.assertTrue(result.is_mixed_mode)

    def test_same_transport_mode(self) -> None:
        self.return_journey.transport_mode = "flight"

        result = self.create_round_trip()

        self.assertFalse(result.is_mixed_mode)

    def test_mismatched_travellers(self) -> None:
        self.return_journey.travellers = 3

        with self.assertRaises(ValidationError):
            self.create_round_trip()

    def test_invalid_journey_direction(self) -> None:
        self.return_journey.journey_type = "outbound"

        with self.assertRaises(ValidationError):
            self.create_round_trip()

    def test_traveller_count(self) -> None:
        result = self.create_round_trip()

        self.assertEqual(result.travellers, 2)

    def test_unknown_duration(self) -> None:
        self.return_journey.total_duration_minutes = None

        result = self.create_round_trip()

        self.assertIsNone(result.total_duration_minutes)


if __name__ == "__main__":
    unittest.main(verbosity=2)
