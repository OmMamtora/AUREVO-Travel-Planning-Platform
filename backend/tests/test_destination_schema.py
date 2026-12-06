import unittest

from pydantic import ValidationError

from app.schemas.destination import DestinationRecommendation, DestinationRecommendations


class TestDestinationSchema(unittest.TestCase):

    def setUp(self) -> None:
        """Prepare sample domestic and international destination data."""

        self.domestic_data = {
            "destination": "Kerala",
            "country": "India",
            "country_code": "IN",
            "state": "Kerala",
            "trip_type": "domestic",
            "duration_days": 10,
            "estimated_budget_inr": 65000,
            "local_currency": "INR",
            "visa_required": None,
            "passport_required": None,
            "highlights": ["Munnar", "Alleppey", "Kochi"],
            "reason": "Offers nature and cultural experiences.",
        }

        self.international_data = {
            "destination": "Bali",
            "country": "Indonesia",
            "country_code": "ID",
            "state": "Bali",
            "trip_type": "international",
            "duration_days": 10,
            "estimated_budget_inr": 125000,
            "local_currency": "IDR",
            "visa_required": None,
            "passport_required": None,
            "highlights": ["Ubud", "Tanah Lot", "Nusa Penida"],
            "reason": "Offers beaches and cultural experiences.",
        }

    def test_domestic_destination(self) -> None:
        """Verify valid domestic destination data."""

        destination = DestinationRecommendation(**self.domestic_data)

        self.assertEqual(destination.trip_type, "domestic")
        self.assertEqual(destination.country_code, "IN")

    def test_international_destination(self) -> None:
        """Verify valid international destination data."""

        destination = DestinationRecommendation(**self.international_data)

        self.assertEqual(destination.trip_type, "international")
        self.assertEqual(destination.country_code, "ID")

    def test_invalid_trip_type(self) -> None:
        """Verify that unsupported trip types are rejected."""

        self.domestic_data["trip_type"] = "foreign"

        with self.assertRaises(ValidationError):
            DestinationRecommendation(**self.domestic_data)

    def test_invalid_country_code(self) -> None:
        """Verify that incorrectly formatted country codes are rejected."""

        self.domestic_data["country_code"] = "IND"

        with self.assertRaises(ValidationError):
            DestinationRecommendation(**self.domestic_data)

    def test_invalid_currency_code(self) -> None:
        """Verify that incorrectly formatted currency codes are rejected."""

        self.domestic_data["local_currency"] = "RUPEE"

        with self.assertRaises(ValidationError):
            DestinationRecommendation(**self.domestic_data)

    def test_negative_budget(self) -> None:
        """Verify that negative estimated budgets are rejected."""

        self.domestic_data["estimated_budget_inr"] = -5000

        with self.assertRaises(ValidationError):
            DestinationRecommendation(**self.domestic_data)

    def test_zero_budget(self) -> None:
        """Verify that zero estimated budgets are rejected."""

        self.domestic_data["estimated_budget_inr"] = 0

        with self.assertRaises(ValidationError):
            DestinationRecommendation(**self.domestic_data)

    def test_non_finite_budget(self) -> None:
        """Verify that infinite and NaN budgets are rejected."""

        for budget in [float("inf"), float("-inf"), float("nan")]:
            with self.subTest(budget=budget):
                self.domestic_data["estimated_budget_inr"] = budget

                with self.assertRaises(ValidationError):
                    DestinationRecommendation(**self.domestic_data)

    def test_invalid_duration(self) -> None:
        """Verify that zero travel duration is rejected."""

        self.domestic_data["duration_days"] = 0

        with self.assertRaises(ValidationError):
            DestinationRecommendation(**self.domestic_data)

    def test_empty_destination(self) -> None:
        """Verify that empty destination names are rejected."""

        self.domestic_data["destination"] = "   "

        with self.assertRaises(ValidationError):
            DestinationRecommendation(**self.domestic_data)

    def test_empty_highlights(self) -> None:
        """Verify that empty destination highlights are rejected."""

        self.domestic_data["highlights"] = []

        with self.assertRaises(ValidationError):
            DestinationRecommendation(**self.domestic_data)

    def test_unknown_entry_requirements(self) -> None:
        """Verify that unverified entry requirements remain unknown."""

        destination = DestinationRecommendation(**self.international_data)

        self.assertIsNone(destination.visa_required)
        self.assertIsNone(destination.passport_required)

    def test_optional_state(self) -> None:
        """Verify that state or province information is optional."""

        self.international_data.pop("state")

        destination = DestinationRecommendation(**self.international_data)

        self.assertIsNone(destination.state)

    def test_multiple_recommendations(self) -> None:
        """Verify that multiple destination recommendations are supported."""

        recommendations = DestinationRecommendations(
            recommendations=[self.domestic_data, self.international_data]
        )

        self.assertEqual(len(recommendations.recommendations), 2)
        self.assertEqual(recommendations.recommendations[0].trip_type, "domestic")
        self.assertEqual(recommendations.recommendations[1].trip_type, "international")

    def test_empty_recommendations(self) -> None:
        """Verify that no feasible destinations can be represented."""

        recommendations = DestinationRecommendations(recommendations=[])

        self.assertEqual(recommendations.recommendations, [])

    def test_unexpected_fields(self) -> None:
        """Verify that unexpected destination fields are rejected."""

        self.domestic_data["booking_confirmed"] = True

        with self.assertRaises(ValidationError):
            DestinationRecommendation(**self.domestic_data)


if __name__ == "__main__":
    unittest.main(verbosity=2)