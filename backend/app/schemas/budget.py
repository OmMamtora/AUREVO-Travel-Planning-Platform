from decimal import Decimal, ROUND_HALF_UP
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field

from app.schemas.common import PriceType


BudgetStatus = Literal["within_budget", "exact_budget", "over_budget"]


class BudgetBreakdown(BaseModel):
    """Represent the individual expense categories of a travel plan."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    transportation: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    accommodation: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    food: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    activities: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    local_transportation: Decimal = Field(ge=0, max_digits=14, decimal_places=2)

    visa: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=14, decimal_places=2)
    travel_insurance: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=14, decimal_places=2)
    miscellaneous: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=14, decimal_places=2)
    emergency_reserve: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=14, decimal_places=2)

    @computed_field
    @property
    def total_expenses(self) -> Decimal:
        """Calculate total planned travel expenses excluding emergency reserve."""

        return (
            self.transportation
            + self.accommodation
            + self.food
            + self.activities
            + self.local_transportation
            + self.visa
            + self.travel_insurance
            + self.miscellaneous
        )

    @computed_field
    @property
    def total_allocated(self) -> Decimal:
        """Calculate the total allocation including emergency reserve."""

        return self.total_expenses + self.emergency_reserve


class BudgetAllocation(BaseModel):
    """Represent the complete budget allocation for a travel plan."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    total_budget: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    duration_days: int = Field(gt=0)
    travellers: int = Field(gt=0)

    currency: Literal["INR"] = "INR"
    price_type: PriceType = "estimated"

    breakdown: BudgetBreakdown

    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @computed_field
    @property
    def total_expenses(self) -> Decimal:
        """Return the total planned travel expenses."""

        return self.breakdown.total_expenses

    @computed_field
    @property
    def total_allocated(self) -> Decimal:
        """Return the total allocated budget."""

        return self.breakdown.total_allocated

    @computed_field
    @property
    def remaining_budget(self) -> Decimal:
        """Calculate the unallocated portion of the user's budget."""

        return self.total_budget - self.total_allocated

    @computed_field
    @property
    def budget_utilization_percentage(self) -> Decimal:
        """Calculate the percentage of the total budget allocated."""

        percentage = (self.total_allocated / self.total_budget) * Decimal("100")

        return percentage.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @computed_field
    @property
    def daily_budget(self) -> Decimal:
        """Calculate the average available budget per travel day."""

        daily_amount = self.total_budget / self.duration_days

        return daily_amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @computed_field
    @property
    def daily_expenses(self) -> Decimal:
        """Calculate the average planned expenses per travel day."""

        daily_amount = self.total_expenses / self.duration_days

        return daily_amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @computed_field
    @property
    def cost_per_traveller(self) -> Decimal:
        """Calculate the average planned expense per traveller."""

        individual_cost = self.total_expenses / self.travellers

        return individual_cost.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @computed_field
    @property
    def budget_status(self) -> BudgetStatus:
        """Determine whether the allocation fits within the user's budget."""

        if self.total_allocated > self.total_budget:
            return "over_budget"

        if self.total_allocated == self.total_budget:
            return "exact_budget"

        return "within_budget"

    @computed_field
    @property
    def is_within_budget(self) -> bool:
        """Determine whether the travel plan satisfies the budget constraint."""

        return self.total_allocated <= self.total_budget

    @computed_field
    @property
    def budget_shortfall(self) -> Decimal:
        """Calculate the additional amount required for an over-budget plan."""

        return max(Decimal("0.00"), self.total_allocated - self.total_budget)