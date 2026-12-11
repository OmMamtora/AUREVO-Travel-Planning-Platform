import unittest

from datetime import date, datetime, timezone
from decimal import Decimal

from pydantic import ValidationError

from app.schemas.common import DataSource, TravelPrice
from app.schemas.transport import TransportSegment, TransportOption, TransportRecommendations
from app.schemas.accommodation import AccommodationOption, AccommodationRecommendations


class TestTravelPrice(unittest.TestCase):

    def test_valid_inr_price(self) -> None:
        """Verify that INR prices are normalized correctly."""

        price = TravelPrice(amount=15000, currency="INR")

        self.assertEqual(price.amount_inr, Decimal("15000"))

    def test_foreign_currency_price(self) -> None:
        """Verify that foreign currency prices support INR conversion."""

        price = TravelPrice(amount=100, currency="USD", amount_inr=8500)

        self.assertEqual(price.currency, "USD")
        self.assertEqual(price.amount_inr, Decimal("8500"))

    def test_unknown_conversion(self) -> None:
        """Verify that unknown exchange rates are not invented."""

        price = TravelPrice(amount=100, currency="USD")

        self.assertIsNone(price.amount_inr)

    def test_negative_price(self) -> None:
        """Verify that negative prices are rejected."""

        with self.assertRaises(ValidationError):
            TravelPrice(amount=-5000, currency="INR")

    def test_inconsistent_inr_price(self) -> None:
        """Verify that inconsistent INR amounts are rejected."""

        with self.assertRaises(ValidationError):
            TravelPrice(amount=5000, currency="INR", amount_inr=6000)

    def test_live_price_without_timestamp(self) -> None:
        """Verify that live prices require a timestamp."""

        with self.assertRaises(ValidationError):
            TravelPrice(amount=5000, currency="INR", price_type="live")

    def test_live_price_with_timestamp(self) -> None:
        """Verify that timestamped live prices are accepted."""

        price = TravelPrice(
            amount=5000,
            currency="INR",
            price_type="live",
            checked_at=datetime.now(timezone.utc),
        )

        self.assertEqual(price.price_type, "live")


class TestTransportSchema(unittest.TestCase):

    def setUp(self) -> None:
        """Prepare sample transport data."""

        self.transport_data = {
            "option_id": "transport-test-001",
            "transport_mode": "flight",
            "journey_type": "outbound",
            "segments": [
                {
                    "operator": "Example Airline",
                    "departure_city": "Pune",
                    "arrival_city": "Delhi",
                    "duration_minutes": 130,
                }
            ],
            "travel_class": "Economy",
            "travellers": 1,
            "total_price": {
                "amount": 6500,
                "currency": "INR",
                "price_type": "mock",
            },
            "source": {
                "source_type": "mock",
                "provider": "Test Provider",
            },
        }

    def test_valid_flight(self) -> None:
        """Verify that valid flight options are accepted."""

        transport = TransportOption(**self.transport_data)

        self.assertEqual(transport.transport_mode, "flight")
        self.assertEqual(transport.availability, "unknown")

    def test_valid_train(self) -> None:
        """Verify that valid train options are accepted."""

        self.transport_data["transport_mode"] = "train"

        transport = TransportOption(**self.transport_data)

        self.assertEqual(transport.transport_mode, "train")

    def test_invalid_transport_mode(self) -> None:
        """Verify that unsupported transport modes are rejected."""

        self.transport_data["transport_mode"] = "helicopter"

        with self.assertRaises(ValidationError):
            TransportOption(**self.transport_data)

    def test_empty_segments(self) -> None:
        """Verify that a journey requires at least one segment."""

        self.transport_data["segments"] = []

        with self.assertRaises(ValidationError):
            TransportOption(**self.transport_data)

    def test_invalid_travellers(self) -> None:
        """Verify that zero travellers are rejected."""

        self.transport_data["travellers"] = 0

        with self.assertRaises(ValidationError):
            TransportOption(**self.transport_data)

    def test_invalid_schedule(self) -> None:
        """Verify that arrival cannot occur before departure."""

        with self.assertRaises(ValidationError):
            TransportSegment(
                operator="Example Airline",
                departure_city="Pune",
                arrival_city="Delhi",
                departure_at=datetime(2027, 1, 10, 12, tzinfo=timezone.utc),
                arrival_at=datetime(2027, 1, 10, 10, tzinfo=timezone.utc),
            )

    def test_missing_timezone(self) -> None:
        """Verify that transport timestamps require timezone information."""

        with self.assertRaises(ValidationError):
            TransportSegment(
                operator="Example Airline",
                departure_city="Pune",
                arrival_city="Delhi",
                departure_at=datetime(2027, 1, 10, 12),
            )

    def test_mock_availability(self) -> None:
        """Verify that mock sources cannot confirm availability."""

        self.transport_data["availability"] = "available"

        with self.assertRaises(ValidationError):
            TransportOption(**self.transport_data)

    def test_mock_live_price(self) -> None:
        """Verify that mock sources cannot claim live pricing."""

        self.transport_data["total_price"]["price_type"] = "live"
        self.transport_data["total_price"]["checked_at"] = datetime.now(timezone.utc)

        with self.assertRaises(ValidationError):
            TransportOption(**self.transport_data)

    def test_empty_transport_recommendations(self) -> None:
        """Verify that no transport options can be represented."""

        recommendations = TransportRecommendations()

        self.assertEqual(recommendations.options, [])

    def test_explicit_unknown_availability(self) -> None:
        """Verify that unknown availability is explicitly accepted."""

        self.transport_data["availability"] = "unknown"

        transport = TransportOption(**self.transport_data)

        self.assertEqual(transport.availability, "unknown")

    def test_invalid_availability_spelling(self) -> None:
        """Verify that incorrectly spelled availability is rejected."""

        self.transport_data["availability"] = "unkown"

        with self.assertRaises(ValidationError):
            TransportOption(**self.transport_data)


class TestAccommodationSchema(unittest.TestCase):

    def setUp(self) -> None:
        """Prepare sample accommodation data."""

        self.hotel_data = {
            "option_id": "hotel-test-001",
            "hotel_name": "Example Hotel",
            "city": "Delhi",
            "country_code": "IN",
            "check_in": date(2027, 1, 10),
            "check_out": date(2027, 1, 15),
            "nights": 5,
            "travellers": 2,
            "rooms": 1,
            "star_rating": 4,
            "guest_rating": 8.5,
            "total_price": {
                "amount": 20000,
                "currency": "INR",
                "price_type": "mock",
            },
            "source": {
                "source_type": "mock",
                "provider": "Test Provider",
            },
        }

    
    def test_valid_accommodation(self) -> None:
        """Verify that valid accommodation options are accepted."""

        hotel = AccommodationOption(**self.hotel_data)

        self.assertEqual(hotel.nights, 5)
        self.assertEqual(hotel.rooms, 1)
        self.assertEqual(hotel.total_price.amount_inr, Decimal("20000"))

    def test_invalid_stay_dates(self) -> None:
        """Verify that check-out must occur after check-in."""

        self.hotel_data["check_out"] = date(2027, 1, 9)

        with self.assertRaises(ValidationError):
            AccommodationOption(**self.hotel_data)

    def test_invalid_nights(self) -> None:
        """Verify that nights must match the stay dates."""

        self.hotel_data["nights"] = 10

        with self.assertRaises(ValidationError):
            AccommodationOption(**self.hotel_data)

    def test_invalid_rooms(self) -> None:
        """Verify that zero rooms are rejected."""

        self.hotel_data["rooms"] = 0

        with self.assertRaises(ValidationError):
            AccommodationOption(**self.hotel_data)

    def test_invalid_star_rating(self) -> None:
        """Verify that invalid star ratings are rejected."""

        self.hotel_data["star_rating"] = 6

        with self.assertRaises(ValidationError):
            AccommodationOption(**self.hotel_data)

    def test_invalid_guest_rating(self) -> None:
        """Verify that invalid guest ratings are rejected."""

        self.hotel_data["guest_rating"] = 11

        with self.assertRaises(ValidationError):
            AccommodationOption(**self.hotel_data)

    def test_invalid_coordinates(self) -> None:
        """Verify that invalid coordinates are rejected."""

        self.hotel_data["latitude"] = 100
        self.hotel_data["longitude"] = 77

        with self.assertRaises(ValidationError):
            AccommodationOption(**self.hotel_data)

    def test_incomplete_coordinates(self) -> None:
        """Verify that latitude and longitude are provided together."""

        self.hotel_data["latitude"] = 28.61

        with self.assertRaises(ValidationError):
            AccommodationOption(**self.hotel_data)

    def test_mock_availability(self) -> None:
        """Verify that mock hotels cannot confirm availability."""

        self.hotel_data["availability"] = "available"

        with self.assertRaises(ValidationError):
            AccommodationOption(**self.hotel_data)

    def test_mock_live_nightly_price(self) -> None:
        """Verify that mock hotels cannot claim live nightly prices."""

        self.hotel_data["price_per_night"] = {
            "amount": 4000,
            "currency": "INR",
            "price_type": "live",
            "checked_at": datetime.now(timezone.utc),
        }

        with self.assertRaises(ValidationError):
            AccommodationOption(**self.hotel_data)

    def test_empty_accommodation_recommendations(self) -> None:
        """Verify that no accommodation options can be represented."""

        recommendations = AccommodationRecommendations()

        self.assertEqual(recommendations.options, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
