import unittest

from datetime import date
from decimal import Decimal

from pydantic import ValidationError

from app.schemas.planning import TravelPlanningInput, TravelDetails


class TestTravelPlanningInput(unittest.TestCase):

    def test_valid_input(self) -> None:
        """Verify valid budget and trip duration."""

        travel_input = TravelPlanningInput(budget=150000, duration_days=10)

        self.assertEqual(travel_input.budget, Decimal("150000"))
        self.assertEqual(travel_input.duration_days, 10)

    def test_zero_budget(self) -> None:
        """Verify that zero budget is rejected."""

        with self.assertRaises(ValidationError):
            TravelPlanningInput(budget=0, duration_days=10)

    def test_negative_budget(self) -> None:
        """Verify that negative budget is rejected."""

        with self.assertRaises(ValidationError):
            TravelPlanningInput(budget=-5000, duration_days=10)

    def test_zero_duration(self) -> None:
        """Verify that zero travel duration is rejected."""

        with self.assertRaises(ValidationError):
            TravelPlanningInput(budget=50000, duration_days=0)

    def test_negative_duration(self) -> None:
        """Verify that negative travel duration is rejected."""

        with self.assertRaises(ValidationError):
            TravelPlanningInput(budget=50000, duration_days=-5)

    def test_missing_budget(self) -> None:
        """Verify that budget is mandatory."""

        with self.assertRaises(ValidationError):
            TravelPlanningInput(duration_days=10)

    def test_missing_duration(self) -> None:
        """Verify that travel duration is mandatory."""

        with self.assertRaises(ValidationError):
            TravelPlanningInput(budget=50000)

    def test_unexpected_fields(self) -> None:
        """Verify that additional initial input fields are rejected."""

        with self.assertRaises(ValidationError):
            TravelPlanningInput(budget=50000, duration_days=5, destination="Goa")


class TestTravelDetails(unittest.TestCase):

    def test_empty_travel_details(self) -> None:
        """Verify that additional travel details are optional."""

        details = TravelDetails()

        self.assertIsNone(details.departure_city)
        self.assertIsNone(details.departure_country_code)
        self.assertIsNone(details.start_date)
        self.assertIsNone(details.end_date)
        self.assertIsNone(details.travellers)

    def test_valid_travel_details(self) -> None:
        """Verify valid additional travel information."""

        details = TravelDetails(
            departure_city="Pune",
            departure_country_code="IN",
            start_date=date(2027, 1, 10),
            end_date=date(2027, 1, 15),
            travellers=2,
        )

        self.assertEqual(details.departure_city, "Pune")
        self.assertEqual(details.departure_country_code, "IN")
        self.assertEqual(details.travellers, 2)

    def test_invalid_travel_dates(self) -> None:
        """Verify that invalid date ranges are rejected."""

        with self.assertRaises(ValidationError):
            TravelDetails(start_date=date(2027, 1, 20), end_date=date(2027, 1, 15))

    def test_invalid_travellers(self) -> None:
        """Verify that zero travellers are rejected."""

        with self.assertRaises(ValidationError):
            TravelDetails(travellers=0)

    def test_invalid_country_code(self) -> None:
        """Verify that incorrectly formatted country codes are rejected."""

        with self.assertRaises(ValidationError):
            TravelDetails(departure_country_code="IND")


if __name__ == "__main__":
    unittest.main(verbosity=2)