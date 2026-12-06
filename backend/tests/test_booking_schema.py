import unittest

from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

from pydantic import ValidationError

from app.schemas.booking import (
    HumanApproval,
    HotelBookingRequest,
    BookingConfirmation,
    BookingError,
    HotelBookingState,
)


class TestBookingSchema(unittest.TestCase):

    def setUp(self) -> None:
        """Prepare artificial approval and booking information."""

        self.now = datetime(2027, 1, 10, 10, tzinfo=timezone.utc)

        self.approval_data = {
            "approval_id": uuid4(),
            "trip_id": uuid4(),
            "user_id": uuid4(),
            "plan_version": 1,
            "plan_hash": "a" * 64,
            "status": "approved",
            "requested_at": self.now - timedelta(minutes=10),
            "decided_at": self.now - timedelta(minutes=5),
            "expires_at": self.now + timedelta(hours=1),
        }

        self.request_data = {
            "request_id": uuid4(),
            "trip_id": self.approval_data["trip_id"],
            "user_id": self.approval_data["user_id"],
            "approval_id": self.approval_data["approval_id"],
            "plan_version": 1,
            "plan_hash": "a" * 64,
            "accommodation_option_id": "hotel-test-001",
            "provider": "Test Provider",
            "provider_hotel_id": "hotel-001",
            "provider_offer_id": "offer-001",
            "hotel_name": "Example Hotel",
            "check_in": date(2027, 2, 10),
            "check_out": date(2027, 2, 15),
            "travellers": 2,
            "rooms": 1,
            "approved_price": {
                "amount": 20000,
                "currency": "INR",
                "price_type": "mock",
            },
            "booking_mode": "mock",
            "idempotency_key": uuid4(),
            "created_at": self.now,
        }

        self.confirmation_data = {
            "confirmation_id": uuid4(),
            "request_id": self.request_data["request_id"],
            "provider": "Test Provider",
            "provider_booking_id": "mock-booking-001",
            "confirmation_number": "MOCK-12345",
            "hotel_name": "Example Hotel",
            "check_in": date(2027, 2, 10),
            "check_out": date(2027, 2, 15),
            "travellers": 2,
            "rooms": 1,
            "confirmed_price": deepcopy(self.request_data["approved_price"]),
            "confirmed_at": self.now + timedelta(minutes=1),
            "booking_mode": "mock",
        }

        self.error_data = {
            "error_code": "PROVIDER_ERROR",
            "message": "Artificial provider failure.",
            "retryable": False,
            "occurred_at": self.now + timedelta(minutes=1),
        }

        self.state_data = {
            "booking_id": uuid4(),
            "request": self.request_data,
            "status": "pending",
            "updated_at": self.now + timedelta(minutes=2),
        }

    def test_valid_approval(self) -> None:
        """Verify that approved plans are accepted."""

        approval = HumanApproval(**self.approval_data)

        self.assertTrue(approval.is_approved)

    def test_pending_approval(self) -> None:
        """Verify that pending decisions are not approved."""

        self.approval_data["status"] = "pending"
        self.approval_data["decided_at"] = None

        approval = HumanApproval(**self.approval_data)

        self.assertFalse(approval.is_approved)

    def test_rejected_approval(self) -> None:
        """Verify that rejected plans are not approved."""

        self.approval_data["status"] = "rejected"

        approval = HumanApproval(**self.approval_data)

        self.assertFalse(approval.is_approved)

    def test_invalid_plan_version(self) -> None:
        """Verify that plan versions must be positive."""

        self.approval_data["plan_version"] = 0

        with self.assertRaises(ValidationError):
            HumanApproval(**self.approval_data)

    def test_invalid_plan_hash(self) -> None:
        """Verify that invalid SHA-256 hash formats are rejected."""

        self.approval_data["plan_hash"] = "invalid"

        with self.assertRaises(ValidationError):
            HumanApproval(**self.approval_data)

    def test_approval_without_decision_timestamp(self) -> None:
        """Verify that completed decisions require timestamps."""

        self.approval_data["decided_at"] = None

        with self.assertRaises(ValidationError):
            HumanApproval(**self.approval_data)

    def test_decision_before_request(self) -> None:
        """Verify that decisions cannot precede requests."""

        self.approval_data["decided_at"] = self.now - timedelta(hours=1)

        with self.assertRaises(ValidationError):
            HumanApproval(**self.approval_data)

    def test_approval_after_expiry(self) -> None:
        """Verify that expired approval requests cannot be approved."""

        self.approval_data["decided_at"] = self.now + timedelta(hours=2)

        with self.assertRaises(ValidationError):
            HumanApproval(**self.approval_data)

    def test_modification_without_feedback(self) -> None:
        """Verify that modification requests require feedback."""

        self.approval_data["status"] = "modification_requested"

        with self.assertRaises(ValidationError):
            HumanApproval(**self.approval_data)

    def test_modification_with_feedback(self) -> None:
        """Verify that valid modification requests are accepted."""

        self.approval_data["status"] = "modification_requested"
        self.approval_data["feedback"] = "Find a cheaper hotel."

        approval = HumanApproval(**self.approval_data)

        self.assertFalse(approval.is_approved)

    def test_valid_mock_booking_request(self) -> None:
        """Verify that mock booking requests are accepted."""

        request = HotelBookingRequest(**self.request_data)

        self.assertEqual(request.booking_mode, "mock")

    def test_invalid_booking_dates(self) -> None:
        """Verify that check-out must occur after check-in."""

        self.request_data["check_out"] = date(2027, 2, 9)

        with self.assertRaises(ValidationError):
            HotelBookingRequest(**self.request_data)

    def test_invalid_travellers(self) -> None:
        """Verify that zero travellers are rejected."""

        self.request_data["travellers"] = 0

        with self.assertRaises(ValidationError):
            HotelBookingRequest(**self.request_data)

    def test_invalid_rooms(self) -> None:
        """Verify that zero rooms are rejected."""

        self.request_data["rooms"] = 0

        with self.assertRaises(ValidationError):
            HotelBookingRequest(**self.request_data)

    def test_live_booking_with_mock_price(self) -> None:
        """Verify that mock prices cannot authorize live bookings."""

        self.request_data["booking_mode"] = "live"

        with self.assertRaises(ValidationError):
            HotelBookingRequest(**self.request_data)

    def test_mock_booking_with_estimated_price(self) -> None:
        """Verify that mock bookings require mock prices."""

        self.request_data["approved_price"]["price_type"] = "estimated"

        with self.assertRaises(ValidationError):
            HotelBookingRequest(**self.request_data)

    def test_live_booking_request(self) -> None:
        """Verify the structure of a live booking request."""

        self.request_data["booking_mode"] = "live"

        self.request_data["approved_price"].update({
            "price_type": "live",
            "checked_at": self.now,
            "includes_taxes": True,
        })

        request = HotelBookingRequest(**self.request_data)

        self.assertEqual(request.booking_mode, "live")

    def test_live_booking_without_tax_inclusion(self) -> None:
        """Verify that live bookings require tax-inclusive prices."""

        self.request_data["booking_mode"] = "live"

        self.request_data["approved_price"].update({
            "price_type": "live",
            "checked_at": self.now,
            "includes_taxes": False,
        })

        with self.assertRaises(ValidationError):
            HotelBookingRequest(**self.request_data)

    def test_booking_without_inr_price(self) -> None:
        """Verify that bookings require an INR price."""

        self.request_data["approved_price"]["currency"] = "USD"

        with self.assertRaises(ValidationError):
            HotelBookingRequest(**self.request_data)

    def test_valid_confirmation(self) -> None:
        """Verify that mock confirmation structures are accepted."""

        confirmation = BookingConfirmation(**self.confirmation_data)

        self.assertEqual(confirmation.booking_mode, "mock")

    def test_pending_booking_state(self) -> None:
        """Verify that pending bookings are not confirmed."""

        state = HotelBookingState(**self.state_data)

        self.assertFalse(state.is_confirmed)
        self.assertFalse(state.is_live_booking)

    def test_confirmed_booking_state(self) -> None:
        """Verify that confirmed states require valid confirmations."""

        self.state_data["status"] = "confirmed"
        self.state_data["confirmation"] = self.confirmation_data

        state = HotelBookingState(**self.state_data)

        self.assertTrue(state.is_confirmed)

    def test_confirmed_without_confirmation(self) -> None:
        """Verify that confirmed bookings require provider confirmation."""

        self.state_data["status"] = "confirmed"

        with self.assertRaises(ValidationError):
            HotelBookingState(**self.state_data)

    def test_pending_with_confirmation(self) -> None:
        """Verify that pending bookings cannot contain confirmations."""

        self.state_data["confirmation"] = self.confirmation_data

        with self.assertRaises(ValidationError):
            HotelBookingState(**self.state_data)

    def test_failed_without_error(self) -> None:
        """Verify that failed bookings require error information."""

        self.state_data["status"] = "failed"

        with self.assertRaises(ValidationError):
            HotelBookingState(**self.state_data)

    def test_failed_with_error(self) -> None:
        """Verify that valid booking failures are accepted."""

        self.state_data["status"] = "failed"
        self.state_data["error"] = self.error_data

        state = HotelBookingState(**self.state_data)

        self.assertEqual(state.status, "failed")

    def test_unknown_booking_status(self) -> None:
        """Verify that unresolved provider outcomes can be represented."""

        self.state_data["status"] = "unknown"

        state = HotelBookingState(**self.state_data)

        self.assertFalse(state.is_confirmed)

    def test_mismatched_confirmation_request(self) -> None:
        """Verify that confirmations belong to the correct request."""

        self.confirmation_data["request_id"] = uuid4()

        self.state_data["status"] = "confirmed"
        self.state_data["confirmation"] = self.confirmation_data

        with self.assertRaises(ValidationError):
            HotelBookingState(**self.state_data)

    def test_mismatched_confirmation_provider(self) -> None:
        """Verify that confirmation providers match booking requests."""

        self.confirmation_data["provider"] = "Different Provider"

        self.state_data["status"] = "confirmed"
        self.state_data["confirmation"] = self.confirmation_data

        with self.assertRaises(ValidationError):
            HotelBookingState(**self.state_data)

    def test_mismatched_confirmation_dates(self) -> None:
        """Verify that confirmed dates match requested dates."""

        self.confirmation_data["check_out"] = date(2027, 2, 16)

        self.state_data["status"] = "confirmed"
        self.state_data["confirmation"] = self.confirmation_data

        with self.assertRaises(ValidationError):
            HotelBookingState(**self.state_data)

    def test_price_discrepancy(self) -> None:
        """Verify that unexpected confirmed price changes are detected."""

        self.confirmation_data["confirmed_price"]["amount"] = 25000

        self.state_data["status"] = "confirmed"
        self.state_data["confirmation"] = self.confirmation_data

        state = HotelBookingState(**self.state_data)

        self.assertTrue(state.price_discrepancy)

    def test_no_price_discrepancy(self) -> None:
        """Verify that matching booking prices are detected."""

        self.state_data["status"] = "confirmed"
        self.state_data["confirmation"] = self.confirmation_data

        state = HotelBookingState(**self.state_data)

        self.assertFalse(state.price_discrepancy)

    def test_cancelled_booking(self) -> None:
        """Verify that cancelled bookings retain their original confirmation."""

        self.state_data["status"] = "cancelled"
        self.state_data["confirmation"] = self.confirmation_data

        state = HotelBookingState(**self.state_data)

        self.assertFalse(state.is_confirmed)

    def test_booking_error_timestamp(self) -> None:
        """Verify that booking error timestamps require a timezone."""

        self.error_data["occurred_at"] = datetime(2027, 1, 10)

        with self.assertRaises(ValidationError):
            BookingError(**self.error_data)

    def test_round_trip_serialization(self) -> None:
        """Verify that booking state can be serialized and reconstructed."""

        state = HotelBookingState(**self.state_data)

        data = state.model_dump(mode="json", round_trip=True)

        restored = HotelBookingState.model_validate(data)

        self.assertEqual(restored, state)


if __name__ == "__main__":
    unittest.main(verbosity=2)