import unittest

from copy import deepcopy
from datetime import date, time
from decimal import Decimal

from pydantic import ValidationError

from app.schemas.itinerary import ItineraryActivity, DailyItinerary, TravelItinerary


class TestItinerarySchema(unittest.TestCase):

    def setUp(self) -> None:
        """Prepare sample itinerary activities and travel days."""

        self.activity_data = {
            "activity_id": "activity-001",
            "title": "Visit historical attraction",
            "description": "Explore the attraction and learn about its history.",
            "activity_type": "sightseeing",
            "location": "Delhi",
            "start_time": time(10, 0),
            "end_time": time(12, 0),
            "duration_minutes": 120,
            "estimated_cost_inr": 500,
            "expense_category": "activities",
            "cost_status": "additional",
        }

        self.hotel_data = {
            "activity_id": "activity-002",
            "title": "Hotel check-in",
            "description": "Check in to the selected accommodation.",
            "activity_type": "accommodation",
            "location": "Delhi",
            "estimated_cost_inr": 10000,
            "expense_category": "accommodation",
            "cost_status": "already_allocated",
            "related_option_id": "hotel-test-001",
        }

        self.day_data = {
            "day_number": 1,
            "travel_date": date(2027, 1, 10),
            "title": "Arrival and sightseeing",
            "summary": "Explore the destination and check in to the hotel.",
            "city": "Delhi",
            "country_code": "IN",
            "activities": [self.activity_data, self.hotel_data],
        }

        self.second_day_data = deepcopy(self.day_data)
        self.second_day_data["day_number"] = 2
        self.second_day_data["travel_date"] = date(2027, 1, 11)

        for index, activity in enumerate(self.second_day_data["activities"], start=3):
            activity["activity_id"] = f"activity-{index:03d}"

        self.itinerary_data = {
            "destination": "Delhi",
            "country": "India",
            "country_code": "IN",
            "duration_days": 2,
            "travellers": 1,
            "start_date": date(2027, 1, 10),
            "end_date": date(2027, 1, 11),
            "days": [self.day_data, self.second_day_data],
        }

    def test_valid_activity(self) -> None:
        """Verify that valid activities are accepted."""

        activity = ItineraryActivity(**self.activity_data)

        self.assertEqual(activity.activity_type, "sightseeing")
        self.assertEqual(activity.additional_cost_inr, Decimal("500"))

    def test_invalid_activity_type(self) -> None:
        """Verify that unsupported activity types are rejected."""

        self.activity_data["activity_type"] = "invalid"

        with self.assertRaises(ValidationError):
            ItineraryActivity(**self.activity_data)

    def test_invalid_activity_schedule(self) -> None:
        """Verify that invalid activity times are rejected."""

        self.activity_data["end_time"] = time(9, 0)

        with self.assertRaises(ValidationError):
            ItineraryActivity(**self.activity_data)

    def test_invalid_activity_duration(self) -> None:
        """Verify that zero activity duration is rejected."""

        self.activity_data["duration_minutes"] = 0

        with self.assertRaises(ValidationError):
            ItineraryActivity(**self.activity_data)

    def test_negative_activity_cost(self) -> None:
        """Verify that negative expenses are rejected."""

        self.activity_data["estimated_cost_inr"] = -500

        with self.assertRaises(ValidationError):
            ItineraryActivity(**self.activity_data)

    def test_missing_additional_cost(self) -> None:
        """Verify that additional expenses require a cost."""

        self.activity_data["estimated_cost_inr"] = None

        with self.assertRaises(ValidationError):
            ItineraryActivity(**self.activity_data)

    def test_missing_expense_category(self) -> None:
        """Verify that additional expenses require a category."""

        self.activity_data["expense_category"] = None

        with self.assertRaises(ValidationError):
            ItineraryActivity(**self.activity_data)

    def test_already_allocated_expense(self) -> None:
        """Verify that previously allocated expenses are not counted again."""

        activity = ItineraryActivity(**self.hotel_data)

        self.assertEqual(activity.additional_cost_inr, Decimal("0.00"))

    def test_missing_option_reference(self) -> None:
        """Verify that previously allocated expenses require a reference."""

        self.hotel_data["related_option_id"] = None

        with self.assertRaises(ValidationError):
            ItineraryActivity(**self.hotel_data)

    def test_free_activity(self) -> None:
        """Verify that free activities have zero cost."""

        self.activity_data["cost_status"] = "free"
        self.activity_data["estimated_cost_inr"] = 0

        activity = ItineraryActivity(**self.activity_data)

        self.assertEqual(activity.additional_cost_inr, Decimal("0.00"))

    def test_invalid_free_activity(self) -> None:
        """Verify that free activities cannot have positive expenses."""

        self.activity_data["cost_status"] = "free"

        with self.assertRaises(ValidationError):
            ItineraryActivity(**self.activity_data)

    def test_unknown_activity_cost(self) -> None:
        """Verify that unknown expenses remain unresolved."""

        self.activity_data["cost_status"] = "unknown"
        self.activity_data["estimated_cost_inr"] = None

        activity = ItineraryActivity(**self.activity_data)

        self.assertIsNone(activity.estimated_cost_inr)

    def test_unknown_cost_with_amount(self) -> None:
        """Verify that unknown expenses cannot contain assumed amounts."""

        self.activity_data["cost_status"] = "unknown"

        with self.assertRaises(ValidationError):
            ItineraryActivity(**self.activity_data)

    def test_unverified_live_price(self) -> None:
        """Verify that itinerary activities cannot claim live prices."""

        self.activity_data["price_type"] = "live"

        with self.assertRaises(ValidationError):
            ItineraryActivity(**self.activity_data)

    def test_mock_price_classification(self) -> None:
        """Verify that mock sources require mock pricing."""

        self.activity_data["source"] = {
            "source_type": "mock",
            "provider": "Test Provider",
        }

        with self.assertRaises(ValidationError):
            ItineraryActivity(**self.activity_data)

        self.activity_data["price_type"] = "mock"

        activity = ItineraryActivity(**self.activity_data)

        self.assertEqual(activity.price_type, "mock")

    def test_valid_daily_itinerary(self) -> None:
        """Verify that valid daily itineraries are accepted."""

        day = DailyItinerary(**self.day_data)

        self.assertEqual(day.day_number, 1)
        self.assertEqual(day.total_activities, 2)

    def test_daily_additional_cost(self) -> None:
        """Verify that daily costs exclude previously allocated expenses."""

        day = DailyItinerary(**self.day_data)

        self.assertEqual(day.total_additional_cost_inr, Decimal("500"))

    def test_daily_unknown_costs(self) -> None:
        """Verify that unresolved daily expenses are detected."""

        self.activity_data["cost_status"] = "unknown"
        self.activity_data["estimated_cost_inr"] = None

        day = DailyItinerary(**self.day_data)

        self.assertTrue(day.has_unknown_costs)

    def test_invalid_day_number(self) -> None:
        """Verify that day numbers must be positive."""

        self.day_data["day_number"] = 0

        with self.assertRaises(ValidationError):
            DailyItinerary(**self.day_data)

    def test_empty_activities(self) -> None:
        """Verify that a travel day requires at least one activity."""

        self.day_data["activities"] = []

        with self.assertRaises(ValidationError):
            DailyItinerary(**self.day_data)

    def test_duplicate_daily_activity_ids(self) -> None:
        """Verify that duplicate activity identifiers are rejected."""

        self.hotel_data["activity_id"] = "activity-001"

        with self.assertRaises(ValidationError):
            DailyItinerary(**self.day_data)

    def test_valid_travel_itinerary(self) -> None:
        """Verify that complete travel itineraries are accepted."""

        itinerary = TravelItinerary(**self.itinerary_data)

        self.assertEqual(itinerary.duration_days, 2)
        self.assertEqual(len(itinerary.days), 2)
        self.assertEqual(itinerary.total_activities, 4)

    def test_itinerary_total_additional_cost(self) -> None:
        """Verify total additional expenses across all travel days."""

        itinerary = TravelItinerary(**self.itinerary_data)

        self.assertEqual(itinerary.total_additional_cost_inr, Decimal("1000"))

    def test_invalid_itinerary_duration(self) -> None:
        """Verify that itinerary length must match travel duration."""

        self.itinerary_data["duration_days"] = 5

        with self.assertRaises(ValidationError):
            TravelItinerary(**self.itinerary_data)

    def test_invalid_day_sequence(self) -> None:
        """Verify that itinerary days must be sequential."""

        self.second_day_data["day_number"] = 3

        with self.assertRaises(ValidationError):
            TravelItinerary(**self.itinerary_data)

    def test_invalid_trip_dates(self) -> None:
        """Verify that trip dates must match the requested duration."""

        self.itinerary_data["end_date"] = date(2027, 1, 15)

        with self.assertRaises(ValidationError):
            TravelItinerary(**self.itinerary_data)

    def test_invalid_daily_date(self) -> None:
        """Verify that each daily date matches its trip position."""

        self.second_day_data["travel_date"] = date(2027, 1, 12)

        with self.assertRaises(ValidationError):
            TravelItinerary(**self.itinerary_data)

    def test_undated_itinerary(self) -> None:
        """Verify that itineraries can be created before dates are known."""

        self.itinerary_data["start_date"] = None
        self.itinerary_data["end_date"] = None

        for day in self.itinerary_data["days"]:
            day["travel_date"] = None

        itinerary = TravelItinerary(**self.itinerary_data)

        self.assertIsNone(itinerary.start_date)
        self.assertEqual(len(itinerary.days), 2)

    def test_duplicate_global_activity_ids(self) -> None:
        """Verify that activity identifiers are unique across travel days."""

        self.second_day_data["activities"][0]["activity_id"] = "activity-001"

        with self.assertRaises(ValidationError):
            TravelItinerary(**self.itinerary_data)

    def test_itinerary_unknown_costs(self) -> None:
        """Verify that unresolved itinerary expenses are detected."""

        self.activity_data["cost_status"] = "unknown"
        self.activity_data["estimated_cost_inr"] = None

        itinerary = TravelItinerary(**self.itinerary_data)

        self.assertTrue(itinerary.has_unknown_costs)

    def test_computed_field_serialization(self) -> None:
        """Verify that computed itinerary fields appear in serialized output."""

        itinerary = TravelItinerary(**self.itinerary_data)

        result = itinerary.model_dump()

        self.assertIn("total_additional_cost_inr", result)
        self.assertIn("total_activities", result)
        self.assertIn("has_unknown_costs", result)

    def test_round_trip_serialization(self) -> None:
        """Verify that itinerary state can be serialized and reconstructed."""

        itinerary = TravelItinerary(**self.itinerary_data)

        data = itinerary.model_dump(mode="json", round_trip=True)

        restored = TravelItinerary.model_validate(data)

        self.assertEqual(restored, itinerary)


if __name__ == "__main__":
    unittest.main(verbosity=2)