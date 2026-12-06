from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator
from app.schemas.common import TravelPrice

ApprovalStatus = Literal["pending","approved","rejected","modification_requested","expired","revoked"]
BookingStatus = Literal["pending","processing","confirmed","failed","unknown","canellation_requsted","cancelled"]
BookingMode = Literal["live","mock"]


class HumanApproval(BaseModel):
    """Represent the user's decision regarding a generated travel plan"""

    model_config = ConfigDict(extra="forbid", frozen = True, str_strip_whitespace=True)

    approval_id: UUID
    trip_id: UUID
    user_id: UUID

    plan_version: int = Field(gt=0)
    plan_hash: str = Field(pattern=r"^[a-f0-9]{64}$")

    status: ApprovalStatus = "pending"

    requested_at: datetime
    decided_at: datetime | None = None
    expires_at: datetime | None = None

    feedback: str | None = None

    @model_validator(mode="after")
    def validate_approval(self) -> "HumanApproval":
        """Validate approval decisions and timestamps."""

        for timestamp in (self.requested_at, self.decided_at, self.expires_at):
            if timestamp is not None and timestamp.utcoffset() is None:
                raise ValueError("Approval timestamps must include a timezone.")

        if self.decided_at is not None:
            if self.decided_at < self.requested_at:
                raise ValueError("Decision cannot precede the approval request.")

        if self.expires_at is not None:
            if self.expires_at <= self.requested_at:
                raise ValueError("Approval expiry must follow the request time.")

        if self.status == "pending" and self.decided_at is not None:
            raise ValueError("Pending approvals cannot contain a decision timestamp.")

        if self.status in ("approved", "rejected", "modification_requested"):
            if self.decided_at is None:
                raise ValueError("Completed decisions require a timestamp.")

        if self.status == "approved" and self.expires_at and self.decided_at:
            if self.decided_at >= self.expires_at:
                raise ValueError("Approval cannot be granted after expiry.")

        if self.status == "modification_requested" and not self.feedback:
            raise ValueError("Modification requests require user feedback.")

        return self

    @computed_field
    @property
    def is_approved(self) -> bool:
        """Return whether the recorded decision is approved."""

        return self.status == "approved"

class HotelBookingRequest(BaseModel):
    """Represent a hotel booking request tied to an approved travel plan."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    request_id: UUID
    trip_id: UUID
    user_id: UUID
    approval_id: UUID

    plan_version: int = Field(gt=0)
    plan_hash: str = Field(pattern=r"^[a-f0-9]{64}$")

    accommodation_option_id: str = Field(min_length=1)

    provider: str = Field(min_length=1)
    provider_hotel_id: str = Field(min_length=1)
    provider_offer_id: str = Field(min_length=1)

    hotel_name: str = Field(min_length=1)

    check_in: date
    check_out: date

    travellers: int = Field(gt=0)
    rooms: int = Field(gt=0)

    approved_price: TravelPrice

    booking_mode: BookingMode = "live"

    idempotency_key: UUID
    created_at: datetime

    @model_validator(mode="after")
    def validate_booking_request(self) -> "HotelBookingRequest":
        """Validate hotel booking dates and approved pricing."""

        if self.check_out <= self.check_in:
            raise ValueError("Check-out must occur after check-in.")

        if self.created_at.utcoffset() is None:
            raise ValueError("Booking timestamps must include a timezone.")

        if self.approved_price.amount_inr is None:
            raise ValueError("Booking requests require an INR price.")

        if self.booking_mode == "live":
            if self.approved_price.price_type != "live":
                raise ValueError("Live bookings require a verified live price.")

            if self.approved_price.checked_at is None:
                raise ValueError("Live bookings require a price timestamp.")

            if self.approved_price.checked_at.utcoffset() is None:
                raise ValueError("Price timestamps must include a timezone.")

            if self.approved_price.checked_at > self.created_at:
                raise ValueError("Price verification cannot follow request creation.")

            if self.approved_price.includes_taxes is not True:
                raise ValueError("Live bookings require tax-inclusive pricing.")

        if self.booking_mode == "mock":
            if self.approved_price.price_type != "mock":
                raise ValueError("Mock bookings require mock pricing.")

        return self


class BookingConfirmation(BaseModel):
    """Represent a booking confirmation returned by a booking provider."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    confirmation_id: UUID
    request_id: UUID

    provider: str = Field(min_length=1)

    provider_booking_id: str = Field(min_length=1)
    confirmation_number: str | None = None

    hotel_name: str = Field(min_length=1)

    check_in: date
    check_out: date

    travellers: int = Field(gt=0)
    rooms: int = Field(gt=0)

    confirmed_price: TravelPrice

    confirmed_at: datetime

    booking_mode: BookingMode

    cancellation_policy: str | None = None

    @model_validator(mode="after")
    def validate_confirmation(self) -> "BookingConfirmation":
        """Validate booking confirmation dates and pricing classification."""

        if self.check_out <= self.check_in:
            raise ValueError("Invalid confirmed hotel stay dates.")

        if self.confirmed_at.utcoffset() is None:
            raise ValueError("Confirmation timestamps must include a timezone.")

        if self.confirmed_price.amount_inr is None:
            raise ValueError("Booking confirmations require an INR price.")

        if self.booking_mode == "live":
            if self.confirmed_price.price_type != "live":
                raise ValueError("Live confirmations require live pricing.")

        if self.booking_mode == "mock":
            if self.confirmed_price.price_type != "mock":
                raise ValueError("Mock confirmations require mock pricing.")

        return self


class BookingError(BaseModel):
    """Represent a sanitized booking failure or unresolved provider response."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    error_code: str = Field(min_length=1)
    message: str = Field(min_length=1)

    retryable: bool = False

    occurred_at: datetime

    @model_validator(mode="after")
    def validate_timestamp(self) -> "BookingError":
        """Ensure booking errors contain timezone-aware timestamps."""

        if self.occurred_at.utcoffset() is None:
            raise ValueError("Error timestamps must include a timezone.")

        return self


class HotelBookingState(BaseModel):
    """Represent the current state of a hotel booking workflow."""

    model_config = ConfigDict(extra="forbid")

    booking_id: UUID

    request: HotelBookingRequest

    status: BookingStatus = "pending"

    confirmation: BookingConfirmation | None = None
    error: BookingError | None = None

    attempts: int = Field(default=0, ge=0)

    updated_at: datetime

    @model_validator(mode="after")
    def validate_booking_state(self) -> "HotelBookingState":
        """Validate booking status and provider confirmation consistency."""

        if self.updated_at.utcoffset() is None:
            raise ValueError("Booking state timestamps must include a timezone.")

        if self.updated_at < self.request.created_at:
            raise ValueError("Booking state cannot precede request creation.")

        if self.status in ("confirmed", "cancellation_requested", "cancelled"):
            if self.confirmation is None:
                raise ValueError("This booking status requires a confirmation.")

        if self.status in ("pending", "processing", "failed", "unknown"):
            if self.confirmation is not None:
                raise ValueError("Unconfirmed bookings cannot contain a confirmation.")

        if self.status == "failed" and self.error is None:
            raise ValueError("Failed bookings require error information.")

        if self.status == "confirmed" and self.error is not None:
            raise ValueError("Confirmed bookings cannot contain an active error.")

        if self.confirmation is not None:
            self.validate_confirmation_consistency()

        return self

    def validate_confirmation_consistency(self) -> None:
        """Ensure the confirmation belongs to the original booking request."""

        confirmation = self.confirmation

        if confirmation is None:
            return

        if confirmation.request_id != self.request.request_id:
            raise ValueError("Confirmation request identifier does not match.")

        if confirmation.provider != self.request.provider:
            raise ValueError("Confirmation provider does not match.")

        if confirmation.booking_mode != self.request.booking_mode:
            raise ValueError("Confirmation booking mode does not match.")

        if confirmation.check_in != self.request.check_in:
            raise ValueError("Confirmed check-in date does not match.")

        if confirmation.check_out != self.request.check_out:
            raise ValueError("Confirmed check-out date does not match.")

        if confirmation.travellers != self.request.travellers:
            raise ValueError("Confirmed traveller count does not match.")

        if confirmation.rooms != self.request.rooms:
            raise ValueError("Confirmed room count does not match.")

        if confirmation.confirmed_at < self.request.created_at:
            raise ValueError("Confirmation cannot precede request creation.")

        if confirmation.confirmed_at > self.updated_at:
            raise ValueError("Confirmation cannot follow the state update.")

    @computed_field
    @property
    def is_confirmed(self) -> bool:
        """Determine whether the booking currently has confirmed status."""

        return self.status == "confirmed"

    @computed_field
    @property
    def is_live_booking(self) -> bool:
        """Distinguish live booking workflows from mock workflows."""

        return self.request.booking_mode == "live"

    @computed_field
    @property
    def price_discrepancy(self) -> bool:
        """Detect differences between approved and confirmed prices."""

        if self.confirmation is None:
            return False

        approved = self.request.approved_price
        confirmed = self.confirmation.confirmed_price

        return (
            approved.currency != confirmed.currency
            or approved.amount != confirmed.amount
            or approved.amount_inr != confirmed.amount_inr
        )