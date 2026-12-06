import json
import logging

from datetime import datetime, timezone
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.supervisor import normalize_travel_details
from app.schemas.destination import (
    DestinationRecommendation,
    DestinationIdentity,
    DestinationFeasibilityResult,
)
from app.workflows.state import TravelState, TravelStateUpdate


logger = logging.getLogger(__name__)


class FeasibilityEstimate(BaseModel):
    """Represent a preliminary LLM-generated destination assessment."""

    model_config = ConfigDict(extra="forbid")

    destination: DestinationRecommendation

    estimated_total_inr: Decimal = Field(
        gt=0,
        max_digits=14,
        decimal_places=2,
    )

    assumptions: list[str] = Field(default_factory=list)

    warnings: list[str] = Field(default_factory=list)


FEASIBILITY_SYSTEM_PROMPT = """
You are AUREVO's preliminary destination feasibility assistant.

Assess the requested destination using the supplied budget,
departure city, departure country, travel dates and traveller count.

Estimate the total cost for all travellers, including transportation,
accommodation, food, activities, local transportation and other
applicable expenses.

Do not substitute a different destination.

Do not claim that estimated prices are verified or live.

Set visa_required and passport_required to null.

Use realistic assumptions and explain important uncertainties.

Do not reduce the estimated cost merely to fit the user's budget.

Return only the requested structured output.
"""


def assess_destination_feasibility(state: TravelState) -> TravelStateUpdate:
    """Reassess a destination using confirmed travel details."""

    from app.core.llm import get_structured_llm

    details = normalize_travel_details(state)
    planning_input = state["planning_input"]
    exploration = state["destination_exploration"]

    selected = state.get("selected_destination")
    custom = state.get("custom_destination")

    if selected is None and custom is None:
        raise ValueError("A destination must be selected before reassessment.")

    if not all((
        details.departure_city,
        details.departure_country_code,
        details.start_date,
        details.end_date,
        details.travellers,
    )):
        raise ValueError("Confirmed travel details are required.")

    requested = custom if custom is not None else selected

    payload = {
        "requested_destination": requested.model_dump(mode="json"),
        "planning_input": planning_input.model_dump(mode="json"),
        "travel_details": details.model_dump(mode="json"),
    }

    llm = get_structured_llm(FeasibilityEstimate)

    response = llm.invoke([
        SystemMessage(content=FEASIBILITY_SYSTEM_PROMPT),
        HumanMessage(content=json.dumps(payload)),
    ])

    estimate = (
        response
        if isinstance(response, FeasibilityEstimate)
        else FeasibilityEstimate.model_validate(response)
    )

    candidate = estimate.destination

    candidate_identity = DestinationIdentity.from_recommendation(candidate)

    if selected is not None and custom is None:
        expected_identity = DestinationIdentity.from_recommendation(selected)

        if candidate_identity.identity_key != expected_identity.identity_key:
            raise ValueError("The assessment changed the selected destination.")

    if custom is not None:
        from app.schemas.destination import normalize_destination_text

        if normalize_destination_text(candidate.destination) != normalize_destination_text(custom.destination):
            raise ValueError("The assessment changed the requested custom destination.")

        if custom.country_code and candidate.country_code != custom.country_code:
            raise ValueError("The assessment changed the requested country.")

        if custom.state and normalize_destination_text(candidate.state or "") != normalize_destination_text(custom.state):
            raise ValueError("The assessment changed the requested region.")

    total = estimate.estimated_total_inr

    status = (
        "preliminarily_feasible"
        if total <= planning_input.budget
        else "potentially_infeasible"
    )

    assessment = DestinationFeasibilityResult(
        destination=candidate_identity,
        input_revision=exploration.input_revision,
        planning_input=planning_input,
        departure_city=details.departure_city,
        departure_country_code=details.departure_country_code,
        start_date=details.start_date,
        end_date=details.end_date,
        travellers=details.travellers,
        status=status,
        estimated_budget_inr=total,
        reason="Preliminary assessment using confirmed travel details.",
        assumptions=estimate.assumptions,
        warnings=[
            *estimate.warnings,
            "Costs are estimates and require actual travel price verification.",
        ],
        assessed_at=datetime.now(timezone.utc),
    )

    update: TravelStateUpdate = {
        "destination_feasibility": assessment,
        "travel_details": details,
    }

    if custom is not None:
        data = candidate.model_dump(round_trip=True)

        data.update({
            "duration_days": planning_input.duration_days,
            "estimated_budget_inr": float(total),
            "trip_type": (
                "domestic"
                if candidate.country_code == details.departure_country_code
                else "international"
            ),
            "visa_required": None,
            "passport_required": None,
        })

        update["selected_destination"] = DestinationRecommendation.model_validate(data)

    return update