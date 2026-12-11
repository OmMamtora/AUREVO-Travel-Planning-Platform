
from datetime import date, timedelta
from decimal import Decimal

from app.integrations.transport.factory import create_transport_registry

from app.schemas.transport_search import (
    TransportLocation,
    TransportSearchRequest,
)

from app.services.transport_service import TransportSearchService


def main() -> None:
    """Run an interactive synthetic transportation search."""

    print("\n" + "=" * 65)
    print("AUREVO - TRANSPORT SEARCH")
    print("DEVELOPMENT MODE - SYNTHETIC DATA ONLY")
    print("=" * 65)

    origin_city = input("Departure city: ").strip()
    origin_country = input("Departure country code: ").strip().upper()

    destination_city = input("Destination city: ").strip()
    destination_country = input("Destination country code: ").strip().upper()

    budget = Decimal(input("Total trip budget (INR): "))
    duration_days = int(input("Travel duration (days): "))
    travellers = int(input("Number of travellers: "))

    departure_date = date.fromisoformat(
        input("Departure date (YYYY-MM-DD): ")
    )

    return_date = departure_date + timedelta(
        days=duration_days - 1
    )

    request = TransportSearchRequest(
        origin=TransportLocation(
            city=origin_city,
            country_code=origin_country,
        ),
        destination=TransportLocation(
            city=destination_city,
            country_code=destination_country,
        ),
        departure_date=departure_date,
        return_date=return_date,
        duration_days=duration_days,
        travellers=travellers,
        total_trip_budget_inr=budget,
    )

    registry = create_transport_registry("mock")

    service = TransportSearchService(
        registry=registry,
        provider_mode="mock",
    )

    result = service.search(request)

    print("\n" + "=" * 65)
    print("TRANSPORTATION SEARCH RESULT")
    print("=" * 65)

    print(f"Status: {result.status}")
    print(f"Provider mode: {result.provider_mode}")
    print(f"Outbound options: {result.total_outbound_options}")
    print(f"Return options: {result.total_return_options}")
    print(f"Round-trip combinations: {result.total_round_trip_options}")
    print(f"Failed searches: {result.failed_searches}")

    print("\nPROVIDER RESPONSES")

    for response in result.provider_responses:
        print(
            f"{response.provider} | "
            f"{response.request.journey_type} | "
            f"{response.status} | "
            f"Options: {len(response.options)}"
        )

    print("\nROUND-TRIP COMBINATIONS")

    combinations = sorted(
        result.round_trip_options,
        key=lambda option: option.total_price_inr,
    )

    for index, combination in enumerate(combinations[:10], start=1):
        print("\n" + "-" * 65)

        print(f"Option {index}")

        print(
            f"Outbound: {combination.outbound.transport_mode.upper()} "
            f"- {combination.outbound.travel_class}"
        )

        print(
            f"Return: {combination.return_journey.transport_mode.upper()} "
            f"- {combination.return_journey.travel_class}"
        )

        print(
            f"Total price: INR {combination.total_price_inr:,.2f}"
        )

        print(
            f"Total duration: {combination.total_duration_minutes} minutes"
        )

        print(f"Mixed mode: {combination.is_mixed_mode}")
        print(f"Travellers: {combination.travellers}")

    print("\nWARNINGS")

    for warning in result.warnings:
        print(f"- {warning}")

    print("\nSearch completed.")


if __name__ == "__main__":
    main()
