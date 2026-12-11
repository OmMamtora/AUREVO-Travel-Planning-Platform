
import unittest

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from app.integrations.transport.mock_flight import MockFlightProvider
from app.integrations.transport.mock_train import MockTrainProvider

from app.schemas.common import TravelPrice

from app.schemas.transport_search import (
    TransportLocation,
    TransportSearchRequest,
    RoundTripTransportOption,
)

from app.schemas.transport_validation import TransportValidationPolicy

from app.services.transport_requests import build_journey_requests
from app.services.transport_validator import TransportValidator


class TestTransportValidator(unittest.TestCase):
    """Test deterministic transportation validation."""

    def setUp(self) -> None:
        """Initialize synthetic transportation fixtures."""

        self.now = datetime(
            2027, 1, 1, 10, 0,
            tzinfo=timezone.utc,
        )

        self.mock_validator = TransportValidator("mock")
        self.live_validator = TransportValidator("live")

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
            preferred_modes=["flight", "train"],
        )

        requests = build_journey_requests(self.request)

        self.outbound_request = next(
            request for request in requests
            if request.transport_mode == "flight"
            and request.journey_type == "outbound"
        )

        self.return_request = next(
            request for request in requests
            if request.transport_mode == "flight"
            and request.journey_type == "return"
        )

        provider = MockFlightProvider()

        self.outbound = provider.execute_search(
            self.outbound_request
        ).options[0]

        self.return_journey = provider.execute_search(
            self.return_request
        ).options[0]

    def get_codes(self, issues) -> set[str]:
        """Return issue codes for test assertions."""

        return {issue.code for issue in issues}

    def create_live_price(self, age_seconds: int = 0) -> TravelPrice:
        """Create a synthetic fixture representing a live price."""

        return TravelPrice(
            amount=Decimal("9000.00"),
            currency="INR",
            amount_inr=Decimal("9000.00"),
            price_type="live",
            includes_taxes=True,
            checked_at=self.now - timedelta(seconds=age_seconds),
        )

    def create_combination(self) -> RoundTripTransportOption:
        """Create a synthetic round-trip combination."""

        return RoundTripTransportOption(
            combination_id="test-round-trip",
            outbound=self.outbound,
            return_journey=self.return_journey,
        )

    def test_valid_mock_option(self):
        result = self.mock_validator.validate_option(
            self.outbound,
            self.outbound_request,
            self.now,
        )

        self.assertTrue(result.is_valid)

    def test_mock_option_rejected_in_live_mode(self):
        result = self.live_validator.validate_option(
            self.outbound,
            self.outbound_request,
            self.now,
        )

        self.assertFalse(result.is_valid)

        self.assertIn(
            "MOCK_PRICE_IN_LIVE_MODE",
            self.get_codes(result.errors),
        )

    def test_invalid_provider_mode(self):
        with self.assertRaises(ValueError):
            TransportValidator("invalid")

    def test_valid_live_price(self):
        issues = self.live_validator.validate_price(
            self.create_live_price(),
            self.now,
        )

        self.assertEqual(issues, [])

    def test_fresh_live_price(self):
        issues = self.live_validator.validate_price(
            self.create_live_price(120),
            self.now,
        )

        self.assertNotIn(
            "PRICE_EXPIRED",
            self.get_codes(issues),
        )

    def test_exact_price_age_limit(self):
        issues = self.live_validator.validate_price(
            self.create_live_price(300),
            self.now,
        )

        self.assertNotIn(
            "PRICE_EXPIRED",
            self.get_codes(issues),
        )

    def test_expired_live_price(self):
        issues = self.live_validator.validate_price(
            self.create_live_price(301),
            self.now,
        )

        self.assertIn(
            "PRICE_EXPIRED",
            self.get_codes(issues),
        )

    def test_custom_price_age_policy(self):
        validator = TransportValidator(
            "live",
            TransportValidationPolicy(
                maximum_price_age_seconds=60,
            ),
        )

        issues = validator.validate_price(
            self.create_live_price(61),
            self.now,
        )

        self.assertIn(
            "PRICE_EXPIRED",
            self.get_codes(issues),
        )

    def test_future_price_timestamp(self):
        issues = self.live_validator.validate_price(
            self.create_live_price(-60),
            self.now,
        )

        self.assertIn(
            "FUTURE_PRICE_TIMESTAMP",
            self.get_codes(issues),
        )

    def test_allowed_clock_skew(self):
        issues = self.live_validator.validate_price(
            self.create_live_price(-10),
            self.now,
        )

        self.assertNotIn(
            "FUTURE_PRICE_TIMESTAMP",
            self.get_codes(issues),
        )

    def test_missing_price_timestamp(self):
        price = self.create_live_price().model_copy(
            update={"checked_at": None}
        )

        issues = self.live_validator.validate_price(
            price,
            self.now,
        )

        self.assertIn(
            "MISSING_PRICE_TIMESTAMP",
            self.get_codes(issues),
        )

    def test_negative_price(self):
        price = self.create_live_price().model_copy(
            update={"amount": Decimal("-100")}
        )

        issues = self.live_validator.validate_price(
            price,
            self.now,
        )

        self.assertIn(
            "INVALID_PRICE",
            self.get_codes(issues),
        )

    def test_non_finite_price(self):
        price = self.create_live_price().model_copy(
            update={"amount": Decimal("Infinity")}
        )

        issues = self.live_validator.validate_price(
            price,
            self.now,
        )

        self.assertIn(
            "INVALID_PRICE",
            self.get_codes(issues),
        )

    def test_missing_inr_conversion(self):
        price = self.create_live_price().model_copy(
            update={
                "currency": "USD",
                "amount_inr": None,
            }
        )

        issues = self.live_validator.validate_price(
            price,
            self.now,
        )

        self.assertIn(
            "MISSING_INR_CONVERSION",
            self.get_codes(issues),
        )

    def test_inconsistent_inr_price(self):
        price = self.create_live_price().model_copy(
            update={"amount_inr": Decimal("8000")}
        )

        issues = self.live_validator.validate_price(
            price,
            self.now,
        )

        self.assertIn(
            "INCONSISTENT_INR_PRICE",
            self.get_codes(issues),
        )

    def test_unconfirmed_taxes(self):
        price = self.create_live_price().model_copy(
            update={"includes_taxes": None}
        )

        issues = self.live_validator.validate_price(
            price,
            self.now,
        )

        self.assertIn(
            "TAXES_NOT_CONFIRMED",
            self.get_codes(issues),
        )

        self.assertTrue(
            all(issue.severity == "warning" for issue in issues)
        )

    def test_estimated_price_rejected(self):
        price = self.create_live_price().model_copy(
            update={"price_type": "estimated"}
        )

        issues = self.live_validator.validate_price(
            price,
            self.now,
        )

        self.assertIn(
            "LIVE_PRICE_REQUIRED",
            self.get_codes(issues),
        )

    def test_unknown_availability_warning(self):
        issues = self.mock_validator.validate_availability(
            self.outbound
        )

        self.assertIn(
            "UNKNOWN_AVAILABILITY",
            self.get_codes(issues),
        )

        self.assertTrue(
            all(issue.severity == "warning" for issue in issues)
        )

    def test_unavailable_transportation(self):
        option = self.outbound.model_copy(
            update={"availability": "unavailable"}
        )

        issues = self.mock_validator.validate_availability(option)

        self.assertIn(
            "TRANSPORT_UNAVAILABLE",
            self.get_codes(issues),
        )

    def test_mock_confirmed_availability_rejected(self):
        option = self.outbound.model_copy(
            update={"availability": "available"}
        )

        issues = self.mock_validator.validate_availability(option)

        self.assertIn(
            "INVALID_MOCK_AVAILABILITY",
            self.get_codes(issues),
        )

    def test_strict_availability_policy(self):
        validator = TransportValidator(
            "live",
            TransportValidationPolicy(
                require_known_availability=True,
            ),
        )

        issues = validator.validate_availability(self.outbound)

        self.assertTrue(
            any(issue.severity == "error" for issue in issues)
        )

    def test_mock_booking_reference_rejected(self):
        option = self.outbound.model_copy(
            update={"provider_offer_id": "synthetic-offer"}
        )

        issues = self.mock_validator.validate_source(option)

        self.assertIn(
            "MOCK_BOOKING_REFERENCE",
            self.get_codes(issues),
        )

    def test_incorrect_origin(self):
        self.outbound.segments[0].departure_city = "Mumbai"

        issues = self.mock_validator.validate_route(
            self.outbound,
            self.outbound_request,
        )

        self.assertIn(
            "ORIGIN_MISMATCH",
            self.get_codes(issues),
        )

    def test_incorrect_destination(self):
        self.outbound.segments[0].arrival_city = "Chennai"

        issues = self.mock_validator.validate_route(
            self.outbound,
            self.outbound_request,
        )

        self.assertIn(
            "DESTINATION_MISMATCH",
            self.get_codes(issues),
        )

    def test_incorrect_traveller_count(self):
        option = self.outbound.model_copy(
            update={"travellers": 5}
        )

        issues = self.mock_validator.validate_route(
            option,
            self.outbound_request,
        )

        self.assertIn(
            "TRAVELLER_COUNT_MISMATCH",
            self.get_codes(issues),
        )

    def test_incorrect_transport_mode(self):
        option = self.outbound.model_copy(
            update={"transport_mode": "train"}
        )

        issues = self.mock_validator.validate_route(
            option,
            self.outbound_request,
        )

        self.assertIn(
            "TRANSPORT_MODE_MISMATCH",
            self.get_codes(issues),
        )

    def test_incorrect_journey_direction(self):
        option = self.outbound.model_copy(
            update={"journey_type": "return"}
        )

        issues = self.mock_validator.validate_route(
            option,
            self.outbound_request,
        )

        self.assertIn(
            "JOURNEY_DIRECTION_MISMATCH",
            self.get_codes(issues),
        )

    def test_disconnected_segments(self):
        second_segment = self.outbound.segments[0].model_copy(
            update={
                "departure_city": "Mumbai",
                "arrival_city": "Delhi",
            }
        )

        self.outbound.segments.append(second_segment)

        issues = self.mock_validator.validate_route(
            self.outbound,
            self.outbound_request,
        )

        self.assertIn(
            "DISCONNECTED_SEGMENTS",
            self.get_codes(issues),
        )

    def test_missing_mock_schedule_warning(self):
        issues = self.mock_validator.validate_schedule(
            self.outbound,
            self.outbound_request,
        )

        self.assertIn(
            "INCOMPLETE_SCHEDULE",
            self.get_codes(issues),
        )

        self.assertTrue(
            all(issue.severity == "warning" for issue in issues)
        )

    def test_missing_live_schedule_error(self):
        issues = self.live_validator.validate_schedule(
            self.outbound,
            self.outbound_request,
        )

        self.assertTrue(
            any(issue.severity == "error" for issue in issues)
        )

    def test_valid_schedule(self):
        departure = datetime(
            2027, 1, 10, 8, 0,
            tzinfo=timezone.utc,
        )

        self.outbound.segments[0].departure_at = departure

        self.outbound.segments[0].arrival_at = (
            departure + timedelta(hours=2)
        )

        issues = self.mock_validator.validate_schedule(
            self.outbound,
            self.outbound_request,
        )

        self.assertEqual(issues, [])

    def test_invalid_arrival_time(self):
        departure = datetime(
            2027, 1, 10, 8, 0,
            tzinfo=timezone.utc,
        )

        segment = self.outbound.segments[0].model_copy(
            update={
                "departure_at": departure,
                "arrival_at": departure - timedelta(hours=1),
            }
        )

        self.outbound.segments = [segment]

        issues = self.mock_validator.validate_schedule(
            self.outbound,
            self.outbound_request,
        )

        self.assertIn(
            "INVALID_ARRIVAL_TIME",
            self.get_codes(issues),
        )

    def test_departure_date_mismatch(self):
        departure = datetime(
            2027, 1, 11, 8, 0,
            tzinfo=timezone.utc,
        )

        self.outbound.segments[0].departure_at = departure

        self.outbound.segments[0].arrival_at = (
            departure + timedelta(hours=2)
        )

        issues = self.mock_validator.validate_schedule(
            self.outbound,
            self.outbound_request,
        )

        self.assertIn(
            "DEPARTURE_DATE_MISMATCH",
            self.get_codes(issues),
        )

    def test_inconsistent_duration(self):
        option = self.outbound.model_copy(
            update={"total_duration_minutes": 60}
        )

        issues = self.mock_validator.validate_duration(option)

        self.assertIn(
            "INCONSISTENT_TOTAL_DURATION",
            self.get_codes(issues),
        )

    def test_journey_budget_exceeded(self):
        request = self.outbound_request.model_copy(
            update={"maximum_price_inr": Decimal("1000")}
        )

        issues = self.mock_validator.validate_budget(
            self.outbound,
            request,
        )

        self.assertIn(
            "JOURNEY_BUDGET_EXCEEDED",
            self.get_codes(issues),
        )

    def test_valid_round_trip(self):
        result = self.mock_validator.validate_round_trip(
            self.create_combination(),
            self.request,
            self.now,
        )

        self.assertTrue(result.is_valid)

    def test_round_trip_budget_exceeded(self):
        request = self.request.model_copy(
            update={"transport_budget_inr": Decimal("10000")}
        )

        result = self.mock_validator.validate_round_trip(
            self.create_combination(),
            request,
            self.now,
        )

        self.assertIn(
            "ROUND_TRIP_BUDGET_EXCEEDED",
            self.get_codes(result.errors),
        )

    def test_round_trip_schedule_conflict(self):
        combination = self.create_combination()

        outbound_departure = datetime(
            2027, 1, 10, 8, 0,
            tzinfo=timezone.utc,
        )

        return_departure = datetime(
            2027, 1, 19, 8, 0,
            tzinfo=timezone.utc,
        )

        combination.outbound.segments[0].departure_at = outbound_departure

        combination.outbound.segments[0].arrival_at = (
            return_departure + timedelta(hours=1)
        )

        combination.return_journey.segments[0].departure_at = return_departure

        combination.return_journey.segments[0].arrival_at = (
            return_departure + timedelta(hours=2)
        )

        result = self.mock_validator.validate_round_trip(
            combination,
            self.request,
            self.now,
        )

        self.assertIn(
            "ROUND_TRIP_SCHEDULE_CONFLICT",
            self.get_codes(result.errors),
        )
    def test_return_arrival_after_trip(self):
        departure = datetime(
            2027, 1, 19, 23, 0,
            tzinfo=timezone.utc,
        )

        self.return_journey.segments[0].departure_at = departure

        self.return_journey.segments[0].arrival_at = (
            departure + timedelta(hours=2)
        )

        result = self.mock_validator.validate_round_trip(
            self.create_combination(),
            self.request,
            self.now,
        )

        self.assertIn(
            "RETURN_ARRIVAL_AFTER_TRIP",
            self.get_codes(result.errors),
        )

    def test_insufficient_trip_duration(self):
        combination = self.create_combination()

        combination.outbound.total_duration_minutes = 15000

        result = self.mock_validator.validate_round_trip(
            combination,
            self.request,
            self.now,
        )

        self.assertIn(
            "INSUFFICIENT_TRIP_DURATION",
            self.get_codes(result.errors),
        )

    def test_valid_mock_train_option(self):
        requests = build_journey_requests(self.request)

        train_request = next(
            request for request in requests
            if request.transport_mode == "train"
            and request.journey_type == "outbound"
        )

        option = MockTrainProvider().execute_search(
            train_request
        ).options[0]

        result = self.mock_validator.validate_option(
            option,
            train_request,
            self.now,
        )

        self.assertTrue(result.is_valid)

    def test_naive_validation_timestamp(self):
        with self.assertRaises(ValueError):
            self.mock_validator.get_current_time(
                datetime(2027, 1, 1)
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
