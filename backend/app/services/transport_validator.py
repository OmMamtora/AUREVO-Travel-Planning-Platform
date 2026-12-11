
from datetime import datetime, timezone
from decimal import Decimal

from app.schemas.common import TravelPrice
from app.schemas.transport import TransportOption

from app.schemas.transport_search import (
    JourneySearchRequest,
    TransportSearchRequest,
    TransportProviderMode,
    RoundTripTransportOption,
)

from app.schemas.transport_validation import (
    ValidationSeverity,
    TransportValidationPolicy,
    TransportValidationIssue,
    TransportValidationResult,
)

from app.services.transport_requests import (
    normalize_location_name,
    get_transport_budget,
)


class TransportValidator:
    """Perform deterministic transportation validation."""

    def __init__(self, provider_mode: TransportProviderMode = "live", policy: TransportValidationPolicy | None = None) -> None:
        """Initialize the validator with configurable validation rules."""

        if provider_mode not in ("live", "mock"):
            raise ValueError("Unsupported transportation provider mode.")

        self.provider_mode = provider_mode
        self.policy = policy or TransportValidationPolicy()

    def get_current_time(self, checked_at: datetime | None = None) -> datetime:
        """Return a timezone-aware validation timestamp."""

        current_time = checked_at or datetime.now(timezone.utc)

        if current_time.utcoffset() is None:
            raise ValueError("Validation timestamp must include timezone information.")

        return current_time

    def create_issue(self, code: str, message: str, severity: ValidationSeverity = "error", field: str | None = None) -> TransportValidationIssue:
        """Create a structured transportation validation issue."""

        return TransportValidationIssue(
            code=code,
            message=message,
            severity=severity,
            field=field,
        )

    def validate_price(self, price: TravelPrice, checked_at: datetime | None = None) -> list[TransportValidationIssue]:
        """Validate price, currency conversion and freshness."""

        issues: list[TransportValidationIssue] = []

        current_time = self.get_current_time(checked_at)

        if not price.amount.is_finite() or price.amount < 0:
            issues.append(self.create_issue(
                code="INVALID_PRICE",
                message="Transportation price must be finite and non-negative.",
                field="total_price.amount",
            ))

        if price.amount_inr is None:
            issues.append(self.create_issue(
                code="MISSING_INR_CONVERSION",
                message="INR conversion is required for budget calculations.",
                field="total_price.amount_inr",
            ))

        elif not price.amount_inr.is_finite() or price.amount_inr < 0:
            issues.append(self.create_issue(
                code="INVALID_INR_PRICE",
                message="Converted INR price is invalid.",
                field="total_price.amount_inr",
            ))

        elif price.currency == "INR" and price.amount_inr != price.amount:
            issues.append(self.create_issue(
                code="INCONSISTENT_INR_PRICE",
                message="INR amount and converted INR amount must match.",
                field="total_price.amount_inr",
            ))

        if self.provider_mode == "mock":
            if price.price_type != "mock":
                issues.append(self.create_issue(
                    code="INVALID_MOCK_PRICE",
                    message="Mock providers must return mock prices.",
                    field="total_price.price_type",
                ))

        else:
            if price.price_type == "mock":
                issues.append(self.create_issue(
                    code="MOCK_PRICE_IN_LIVE_MODE",
                    message="Mock prices cannot enter live transportation searches.",
                    field="total_price.price_type",
                ))

            elif self.policy.require_live_price and price.price_type != "live":
                issues.append(self.create_issue(
                    code="LIVE_PRICE_REQUIRED",
                    message="A live provider price is required.",
                    field="total_price.price_type",
                ))

        if price.price_type == "live":
            if price.checked_at is None:
                issues.append(self.create_issue(
                    code="MISSING_PRICE_TIMESTAMP",
                    message="Live prices require a verification timestamp.",
                    field="total_price.checked_at",
                ))

            elif price.checked_at.utcoffset() is None:
                issues.append(self.create_issue(
                    code="INVALID_PRICE_TIMESTAMP",
                    message="Price timestamp must include timezone information.",
                    field="total_price.checked_at",
                ))

            else:
                age_seconds = (
                    current_time - price.checked_at
                ).total_seconds()

                if age_seconds < -self.policy.maximum_clock_skew_seconds:
                    issues.append(self.create_issue(
                        code="FUTURE_PRICE_TIMESTAMP",
                        message="Price timestamp is unexpectedly in the future.",
                        field="total_price.checked_at",
                    ))

                elif age_seconds > self.policy.maximum_price_age_seconds:
                    issues.append(self.create_issue(
                        code="PRICE_EXPIRED",
                        message="The live transportation price requires refreshing.",
                        field="total_price.checked_at",
                    ))

            if price.includes_taxes is not True:
                issues.append(self.create_issue(
                    code="TAXES_NOT_CONFIRMED",
                    message="The final price including taxes and fees is not confirmed.",
                    severity="warning",
                    field="total_price.includes_taxes",
                ))

        return issues

    def validate_source(self, option: TransportOption) -> list[TransportValidationIssue]:
        """Validate the transportation information source."""

        issues: list[TransportValidationIssue] = []

        if self.provider_mode == "mock":
            if option.source.source_type != "mock":
                issues.append(self.create_issue(
                    code="INVALID_MOCK_SOURCE",
                    message="Mock transportation requires a mock source.",
                    field="source.source_type",
                ))

            if option.booking_url is not None or option.provider_offer_id is not None:
                issues.append(self.create_issue(
                    code="MOCK_BOOKING_REFERENCE",
                    message="Synthetic transportation cannot contain booking references.",
                    field="booking_url",
                ))

        elif option.source.source_type != "api":
            issues.append(self.create_issue(
                code="UNVERIFIED_LIVE_SOURCE",
                message="Live transportation must originate from an authorized API adapter.",
                field="source.source_type",
            ))

        return issues

    def validate_availability(self, option: TransportOption) -> list[TransportValidationIssue]:
        """Validate provider-reported transportation availability."""

        issues: list[TransportValidationIssue] = []

        if option.availability not in ("available", "unavailable", "unknown"):
            issues.append(self.create_issue(
                code="INVALID_AVAILABILITY",
                message="Unsupported transportation availability status.",
                field="availability",
            ))

            return issues

        if self.provider_mode == "mock" and option.availability != "unknown":
            issues.append(self.create_issue(
                code="INVALID_MOCK_AVAILABILITY",
                message="Mock providers cannot confirm actual availability.",
                field="availability",
            ))

        if option.availability == "unavailable":
            issues.append(self.create_issue(
                code="TRANSPORT_UNAVAILABLE",
                message="The transportation option is unavailable.",
                field="availability",
            ))

        elif option.availability == "unknown":
            severity: ValidationSeverity = "warning"

            if self.provider_mode == "live" and self.policy.require_known_availability:
                severity = "error"

            issues.append(self.create_issue(
                code="UNKNOWN_AVAILABILITY",
                message="Seat or berth availability has not been confirmed.",
                severity=severity,
                field="availability",
            ))

        return issues

    def validate_route(self, option: TransportOption, request: JourneySearchRequest) -> list[TransportValidationIssue]:
        """Validate transportation mode, direction and route."""

        issues: list[TransportValidationIssue] = []

        if option.transport_mode != request.transport_mode:
            issues.append(self.create_issue(
                code="TRANSPORT_MODE_MISMATCH",
                message="Transportation mode does not match the request.",
                field="transport_mode",
            ))

        if option.journey_type != request.journey_type:
            issues.append(self.create_issue(
                code="JOURNEY_DIRECTION_MISMATCH",
                message="Journey direction does not match the request.",
                field="journey_type",
            ))

        if option.travellers != request.travellers:
            issues.append(self.create_issue(
                code="TRAVELLER_COUNT_MISMATCH",
                message="Transportation traveller count does not match.",
                field="travellers",
            ))

        if not option.segments:
            issues.append(self.create_issue(
                code="MISSING_SEGMENTS",
                message="Transportation requires at least one segment.",
                field="segments",
            ))

            return issues

        first_segment = option.segments[0]
        last_segment = option.segments[-1]

        if normalize_location_name(first_segment.departure_city) != normalize_location_name(request.origin.city):
            issues.append(self.create_issue(
                code="ORIGIN_MISMATCH",
                message="Transportation origin does not match the request.",
                field="segments",
            ))

        if normalize_location_name(last_segment.arrival_city) != normalize_location_name(request.destination.city):
            issues.append(self.create_issue(
                code="DESTINATION_MISMATCH",
                message="Transportation destination does not match the request.",
                field="segments",
            ))

        for index in range(1, len(option.segments)):
            previous_segment = option.segments[index - 1]
            current_segment = option.segments[index]

            if normalize_location_name(previous_segment.arrival_city) != normalize_location_name(current_segment.departure_city):
                issues.append(self.create_issue(
                    code="DISCONNECTED_SEGMENTS",
                    message="Connecting transportation segments are inconsistent.",
                    field=f"segments.{index}",
                ))

        return issues

    def validate_schedule(self, option: TransportOption, request: JourneySearchRequest) -> list[TransportValidationIssue]:
        """Validate departure times, arrival times and connections."""

        issues: list[TransportValidationIssue] = []

        if not option.segments:
            return issues

        previous_arrival: datetime | None = None

        for index, segment in enumerate(option.segments):
            departure = segment.departure_at
            arrival = segment.arrival_at

            if departure is None or arrival is None:
                severity: ValidationSeverity = "warning"

                if self.provider_mode == "live" and self.policy.require_complete_schedule:
                    severity = "error"

                issues.append(self.create_issue(
                    code="INCOMPLETE_SCHEDULE",
                    message="Transportation departure or arrival time is missing.",
                    severity=severity,
                    field=f"segments.{index}",
                ))

                previous_arrival = None
                continue

            if departure.utcoffset() is None or arrival.utcoffset() is None:
                issues.append(self.create_issue(
                    code="INVALID_SCHEDULE_TIMEZONE",
                    message="Transportation schedules require timezone information.",
                    field=f"segments.{index}",
                ))

                previous_arrival = None
                continue

            departure_utc = departure.astimezone(timezone.utc)
            arrival_utc = arrival.astimezone(timezone.utc)

            if arrival_utc <= departure_utc:
                issues.append(self.create_issue(
                    code="INVALID_ARRIVAL_TIME",
                    message="Arrival must occur after departure.",
                    field=f"segments.{index}.arrival_at",
                ))

            if index == 0 and departure.date() != request.travel_date:
                issues.append(self.create_issue(
                    code="DEPARTURE_DATE_MISMATCH",
                    message="Departure date does not match the requested travel date.",
                    field=f"segments.{index}.departure_at",
                ))

            if previous_arrival is not None:
                if departure_utc < previous_arrival:
                    issues.append(self.create_issue(
                        code="OVERLAPPING_SEGMENTS",
                        message="A connecting journey departs before the previous arrival.",
                        field=f"segments.{index}.departure_at",
                    ))

                elif departure_utc == previous_arrival:
                    issues.append(self.create_issue(
                        code="ZERO_CONNECTION_TIME",
                        message="No connection time exists between transportation segments.",
                        field=f"segments.{index}.departure_at",
                    ))

            if segment.duration_minutes is not None:
                actual_minutes = (
                    arrival_utc - departure_utc
                ).total_seconds() / 60

                if abs(actual_minutes - segment.duration_minutes) > 1:
                    issues.append(self.create_issue(
                        code="SEGMENT_DURATION_MISMATCH",
                        message="Segment duration does not match its schedule.",
                        field=f"segments.{index}.duration_minutes",
                    ))

            previous_arrival = arrival_utc

        return issues

    def validate_duration(self, option: TransportOption) -> list[TransportValidationIssue]:
        """Validate segment durations and total journey duration."""

        issues: list[TransportValidationIssue] = []

        if not option.segments:
            return issues

        if option.total_duration_minutes is None:
            issues.append(self.create_issue(
                code="UNKNOWN_JOURNEY_DURATION",
                message="Total transportation duration is unknown.",
                severity="warning",
                field="total_duration_minutes",
            ))

            return issues

        if option.total_duration_minutes <= 0:
            issues.append(self.create_issue(
                code="INVALID_JOURNEY_DURATION",
                message="Total journey duration must be positive.",
                field="total_duration_minutes",
            ))

        known_segment_duration = sum(
            segment.duration_minutes or 0
            for segment in option.segments
        )

        if option.total_duration_minutes < known_segment_duration:
            issues.append(self.create_issue(
                code="INCONSISTENT_TOTAL_DURATION",
                message="Total duration cannot be shorter than the segment durations.",
                field="total_duration_minutes",
            ))

        departure = option.segments[0].departure_at
        arrival = option.segments[-1].arrival_at

        if departure is not None and arrival is not None:
            if departure.utcoffset() is not None and arrival.utcoffset() is not None:
                actual_duration = (
                    arrival.astimezone(timezone.utc)
                    - departure.astimezone(timezone.utc)
                ).total_seconds() / 60

                if abs(actual_duration - option.total_duration_minutes) > 1:
                    issues.append(self.create_issue(
                        code="TOTAL_DURATION_MISMATCH",
                        message="Total duration does not match the complete journey schedule.",
                        field="total_duration_minutes",
                    ))

        return issues

    def validate_budget(self, option: TransportOption, request: JourneySearchRequest) -> list[TransportValidationIssue]:
        """Validate an individual journey against its budget ceiling."""

        price = option.total_price.amount_inr
        maximum_price = request.maximum_price_inr

        if price is None or not price.is_finite():
            return []

        if maximum_price is not None and price > maximum_price:
            return [
                self.create_issue(
                    code="JOURNEY_BUDGET_EXCEEDED",
                    message="Transportation price exceeds the journey budget.",
                    field="total_price.amount_inr",
                )
            ]

        return []

    def validate_option(self, option: TransportOption, request: JourneySearchRequest, checked_at: datetime | None = None) -> TransportValidationResult:
        """Execute all individual transportation validation rules."""

        current_time = self.get_current_time(checked_at)

        issues: list[TransportValidationIssue] = []

        issues.extend(self.validate_price(option.total_price, current_time))
        issues.extend(self.validate_source(option))
        issues.extend(self.validate_availability(option))
        issues.extend(self.validate_route(option, request))
        issues.extend(self.validate_schedule(option, request))
        issues.extend(self.validate_duration(option))
        issues.extend(self.validate_budget(option, request))

        return TransportValidationResult(
            reference_id=option.option_id,
            checked_at=current_time,
            issues=issues,
        )

    def validate_round_trip(self, combination: RoundTripTransportOption, request: TransportSearchRequest, checked_at: datetime | None = None) -> TransportValidationResult:
        """Validate complete outbound and return transportation."""

        current_time = self.get_current_time(checked_at)

        issues: list[TransportValidationIssue] = []

        outbound = combination.outbound
        return_journey = combination.return_journey

        maximum_budget = get_transport_budget(request)

        outbound_request = JourneySearchRequest(
            origin=request.origin,
            destination=request.destination,
            journey_type="outbound",
            transport_mode=outbound.transport_mode,
            travel_date=request.departure_date,
            travellers=request.travellers,
            maximum_price_inr=maximum_budget,
        )

        return_request = JourneySearchRequest(
            origin=request.destination,
            destination=request.origin,
            journey_type="return",
            transport_mode=return_journey.transport_mode,
            travel_date=request.return_date,
            travellers=request.travellers,
            maximum_price_inr=maximum_budget,
        )

        outbound_validation = self.validate_option(
            outbound,
            outbound_request,
            current_time,
        )

        return_validation = self.validate_option(
            return_journey,
            return_request,
            current_time,
        )

        issues.extend(outbound_validation.issues)
        issues.extend(return_validation.issues)

        if outbound.transport_mode not in request.preferred_modes:
            issues.append(self.create_issue(
                code="UNEXPECTED_OUTBOUND_MODE",
                message="Outbound transportation mode is not permitted.",
            ))

        if return_journey.transport_mode not in request.preferred_modes:
            issues.append(self.create_issue(
                code="UNEXPECTED_RETURN_MODE",
                message="Return transportation mode is not permitted.",
            ))

        outbound_price = outbound.total_price.amount_inr
        return_price = return_journey.total_price.amount_inr

        if outbound_price is None or return_price is None:
            issues.append(self.create_issue(
                code="MISSING_ROUND_TRIP_PRICE",
                message="Both journeys require INR prices.",
                field="total_price_inr",
            ))

        elif outbound_price.is_finite() and return_price.is_finite():
            total_price = outbound_price + return_price

            if total_price > maximum_budget:
                issues.append(self.create_issue(
                    code="ROUND_TRIP_BUDGET_EXCEEDED",
                    message="Combined transportation exceeds the available budget.",
                    field="total_price_inr",
                ))

        if outbound.segments and return_journey.segments:
            outbound_arrival = outbound.segments[-1].arrival_at
            return_departure = return_journey.segments[0].departure_at
            return_arrival = return_journey.segments[-1].arrival_at

            if outbound_arrival is not None and return_departure is not None:
                if outbound_arrival.utcoffset() is not None and return_departure.utcoffset() is not None:
                    if return_departure <= outbound_arrival:
                        issues.append(self.create_issue(
                            code="ROUND_TRIP_SCHEDULE_CONFLICT",
                            message="Return transportation departs before or at outbound arrival.",
                        ))

            if return_arrival is not None:
                if return_arrival.utcoffset() is not None:
                    if return_arrival.date() > request.return_date:
                        issues.append(self.create_issue(
                            code="RETURN_ARRIVAL_AFTER_TRIP",
                            message="Return transportation arrives after the planned trip ends.",
                        ))

        outbound_duration = outbound.total_duration_minutes
        return_duration = return_journey.total_duration_minutes

        if outbound_duration is not None and return_duration is not None:
            total_travel_minutes = outbound_duration + return_duration
            maximum_trip_minutes = request.duration_days * 24 * 60

            if total_travel_minutes >= maximum_trip_minutes:
                issues.append(self.create_issue(
                    code="INSUFFICIENT_TRIP_DURATION",
                    message="Transportation consumes the entire available trip duration.",
                    field="total_duration_minutes",
                ))

        return TransportValidationResult(
            reference_id=combination.combination_id,
            checked_at=current_time,
            issues=issues,
        )
