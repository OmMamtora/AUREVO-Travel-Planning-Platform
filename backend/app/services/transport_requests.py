
from decimal import Decimal
from unicodedata import normalize

from app.schemas.transport_search import (
    TransportLocation,
    TransportSearchRequest,
    JourneySearchRequest,
)

from app.workflows.state import TravelState


def normalize_location_name(value: str) -> str:
    """Normalize location names for basic identity comparison."""

    return " ".join(
        normalize("NFKC", value).casefold().split()
    )


def is_same_location(origin: TransportLocation, destination: TransportLocation) -> bool:
    """Compare two locations using conservative identity rules."""

    if origin.country_code != destination.country_code:
        return False

    if normalize_location_name(origin.city) != normalize_location_name(destination.city):
        return False

    if origin.region and destination.region:
        return (
            normalize_location_name(origin.region)
            == normalize_location_name(destination.region)
        )

    if origin.airport_code and destination.airport_code:
        return origin.airport_code == destination.airport_code

    if origin.railway_station_code and destination.railway_station_code:
        return origin.railway_station_code == destination.railway_station_code

    return True


def build_transport_search_request(state: TravelState, transport_budget_inr: Decimal | None = None) -> TransportSearchRequest:
    """Build transportation requirements from the shared travel state."""

    planning_input = state["planning_input"]
    travel_details = state["travel_details"]
    destination = state.get("selected_destination")

    if destination is None:
        raise ValueError("A selected destination is required.")

    if not travel_details.departure_city:
        raise ValueError("Departure city is required.")

    if not travel_details.departure_country_code:
        raise ValueError("Departure country is required.")

    if travel_details.start_date is None:
        raise ValueError("Departure date is required.")

    if travel_details.end_date is None:
        raise ValueError("Return date is required.")

    if travel_details.travellers is None:
        raise ValueError("Traveller count is required.")

    origin = TransportLocation(
        city=travel_details.departure_city,
        country_code=travel_details.departure_country_code,
    )

    destination_location = TransportLocation(
        city=destination.destination,
        country_code=destination.country_code,
        region=destination.state,
    )

    return TransportSearchRequest(
        origin=origin,
        destination=destination_location,
        departure_date=travel_details.start_date,
        return_date=travel_details.end_date,
        duration_days=planning_input.duration_days,
        travellers=travel_details.travellers,
        total_trip_budget_inr=planning_input.budget,
        transport_budget_inr=transport_budget_inr,
        preferred_modes=["flight", "train"],
    )


def get_transport_budget(request: TransportSearchRequest) -> Decimal:
    """Return the maximum permitted combined transportation budget."""

    if request.transport_budget_inr is not None:
        return request.transport_budget_inr

    return request.total_trip_budget_inr


def build_journey_requests(request: TransportSearchRequest) -> list[JourneySearchRequest]:
    """Generate individual outbound and return transportation requests."""

    if is_same_location(request.origin, request.destination):
        return []

    maximum_price = get_transport_budget(request)

    journey_requests: list[JourneySearchRequest] = []

    for transport_mode in request.preferred_modes:
        outbound_request = JourneySearchRequest(
            origin=request.origin,
            destination=request.destination,
            journey_type="outbound",
            transport_mode=transport_mode,
            travel_date=request.departure_date,
            travellers=request.travellers,
            maximum_price_inr=maximum_price,
        )

        return_request = JourneySearchRequest(
            origin=request.destination,
            destination=request.origin,
            journey_type="return",
            transport_mode=transport_mode,
            travel_date=request.return_date,
            travellers=request.travellers,
            maximum_price_inr=maximum_price,
        )

        journey_requests.extend([
            outbound_request,
            return_request,
        ])

    return journey_requests
