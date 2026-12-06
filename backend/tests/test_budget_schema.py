import unittest

from decimal import Decimal

from pydantic import ValidationError

from app.schemas.budget import BudgetAllocation, BudgetBreakdown


class TestBudgetSchema(unittest.TestCase):

    def setUp(self) -> None:
        """Prepare sample travel expense data."""

        self.expenses = {
            "transportation": 25000,
            "accommodation": 25000,
            "food": 12000,
            "activities": 8000,
            "local_transportation": 5000,
            "visa": 0,
            "travel_insurance": 1000,
            "miscellaneous": 4000,
            "emergency_reserve": 10000,
        }

        self.breakdown = BudgetBreakdown(**self.expenses)

        self.allocation = BudgetAllocation(
            total_budget=100000,
            duration_days=10,
            travellers=2,
            breakdown=self.breakdown,
        )

    def test_valid_budget_breakdown(self) -> None:
        """Verify that valid expense categories are accepted."""

        self.assertEqual(self.breakdown.transportation, Decimal("25000"))
        self.assertEqual(self.breakdown.accommodation, Decimal("25000"))

    def test_total_expenses(self) -> None:
        """Verify expenses excluding emergency reserve."""

        self.assertEqual(self.breakdown.total_expenses, Decimal("80000"))

    def test_total_allocated(self) -> None:
        """Verify expenses including emergency reserve."""

        self.assertEqual(self.allocation.total_allocated, Decimal("90000"))

    def test_remaining_budget(self) -> None:
        """Verify the remaining unallocated budget."""

        self.assertEqual(self.allocation.remaining_budget, Decimal("10000"))

    def test_budget_utilization(self) -> None:
        """Verify budget utilization percentage."""

        self.assertEqual(
            self.allocation.budget_utilization_percentage,
            Decimal("90.00"),
        )

    def test_daily_budget(self) -> None:
        """Verify the average daily budget."""

        self.assertEqual(self.allocation.daily_budget, Decimal("10000.00"))

    def test_daily_expenses(self) -> None:
        """Verify the average daily planned expenses."""

        self.assertEqual(self.allocation.daily_expenses, Decimal("8000.00"))

    def test_cost_per_traveller(self) -> None:
        """Verify the average planned expense per traveller."""

        self.assertEqual(self.allocation.cost_per_traveller, Decimal("40000.00"))

    def test_within_budget(self) -> None:
        """Verify a budget-compliant travel plan."""

        self.assertTrue(self.allocation.is_within_budget)
        self.assertEqual(self.allocation.budget_status, "within_budget")

    def test_exact_budget(self) -> None:
        """Verify an allocation equal to the total budget."""

        allocation = BudgetAllocation(
            total_budget=90000,
            duration_days=10,
            travellers=2,
            breakdown=self.breakdown,
        )

        self.assertTrue(allocation.is_within_budget)
        self.assertEqual(allocation.budget_status, "exact_budget")
        self.assertEqual(allocation.remaining_budget, Decimal("0"))

    def test_over_budget(self) -> None:
        """Verify an allocation exceeding the total budget."""

        allocation = BudgetAllocation(
            total_budget=80000,
            duration_days=10,
            travellers=2,
            breakdown=self.breakdown,
        )

        self.assertFalse(allocation.is_within_budget)
        self.assertEqual(allocation.budget_status, "over_budget")
        self.assertEqual(allocation.remaining_budget, Decimal("-10000"))

    def test_budget_shortfall(self) -> None:
        """Verify the additional amount required for an over-budget plan."""

        allocation = BudgetAllocation(
            total_budget=75000,
            duration_days=10,
            travellers=2,
            breakdown=self.breakdown,
        )

        self.assertEqual(allocation.budget_shortfall, Decimal("15000"))

    def test_no_budget_shortfall(self) -> None:
        """Verify that affordable plans have no budget shortfall."""

        self.assertEqual(self.allocation.budget_shortfall, Decimal("0.00"))

    def test_negative_expense(self) -> None:
        """Verify that negative expense values are rejected."""

        self.expenses["food"] = -5000

        with self.assertRaises(ValidationError):
            BudgetBreakdown(**self.expenses)

    def test_zero_budget(self) -> None:
        """Verify that zero total budget is rejected."""

        with self.assertRaises(ValidationError):
            BudgetAllocation(
                total_budget=0,
                duration_days=10,
                travellers=2,
                breakdown=self.breakdown,
            )

    def test_invalid_duration(self) -> None:
        """Verify that zero travel duration is rejected."""

        with self.assertRaises(ValidationError):
            BudgetAllocation(
                total_budget=100000,
                duration_days=0,
                travellers=2,
                breakdown=self.breakdown,
            )

    def test_invalid_travellers(self) -> None:
        """Verify that zero travellers are rejected."""

        with self.assertRaises(ValidationError):
            BudgetAllocation(
                total_budget=100000,
                duration_days=10,
                travellers=0,
                breakdown=self.breakdown,
            )

    def test_invalid_currency(self) -> None:
        """Verify that budget allocation uses INR only."""

        with self.assertRaises(ValidationError):
            BudgetAllocation(
                total_budget=100000,
                duration_days=10,
                travellers=2,
                currency="USD",
                breakdown=self.breakdown,
            )

    def test_optional_expenses(self) -> None:
        """Verify default values for optional expense categories."""

        breakdown = BudgetBreakdown(
            transportation=10000,
            accommodation=10000,
            food=5000,
            activities=2000,
            local_transportation=1000,
        )

        self.assertEqual(breakdown.visa, Decimal("0.00"))
        self.assertEqual(breakdown.travel_insurance, Decimal("0.00"))
        self.assertEqual(breakdown.emergency_reserve, Decimal("0.00"))

    def test_decimal_rounding(self) -> None:
        """Verify monetary rounding to two decimal places."""

        allocation = BudgetAllocation(
            total_budget=100000,
            duration_days=3,
            travellers=2,
            breakdown=self.breakdown,
        )

        self.assertEqual(allocation.daily_budget, Decimal("33333.33"))

    def test_frozen_model(self) -> None:
        """Verify that direct field reassignment is rejected."""

        with self.assertRaises(ValidationError):
            self.allocation.total_budget = Decimal("200000")

    def test_computed_field_serialization(self) -> None:
        """Verify that computed fields appear in serialized output."""

        result = self.allocation.model_dump()

        self.assertIn("total_allocated", result)
        self.assertIn("remaining_budget", result)
        self.assertIn("budget_status", result)
        self.assertIn("budget_shortfall", result)

    def test_invalid_price_type(self) -> None:
        """Verify that unsupported price classifications are rejected."""

        with self.assertRaises(ValidationError):
            BudgetAllocation(
                total_budget=100000,
                duration_days=10,
                travellers=2,
                price_type="guaranteed",
                breakdown=self.breakdown,
            )

    def test_unexpected_fields(self) -> None:
        """Verify that unexpected budget fields are rejected."""

        self.expenses["unknown_expense"] = 5000

        with self.assertRaises(ValidationError):
            BudgetBreakdown(**self.expenses)


if __name__ == "__main__":
    unittest.main(verbosity=2)