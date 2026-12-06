
import json
import logging

from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from langchain_core.messages import HumanMessage, SystemMessage

from app.core.config import settings
from app.agents.destination_prompt import DESTINATION_SYSTEM_PROMPT
from app.agents.supervisor import validate_agent_output_fields
from app.schemas.planning import TravelPlanningInput
from app.schemas.destination import DestinationRecommendation, DestinationRecommendations, DestinationExplorationState, DestinationRecommendationBatch, DestinationIdentity, DestinationPreferences

from app.workflows.destination_actions import update_exploration
from app.workflows.state import TravelState, TravelStateUpdate


logger = logging.getLogger(__name__)

DEFAULT_REFERENCE_COUNTRY = "IN"
MAX_DESTINATION_RECOMMENDATIONS = 6


class DestinationAgentError(RuntimeError):
    """Represent a destination recommendation generation error."""


def build_destination_messages( planning_input: TravelPlanningInput, exploration: DestinationExplorationState,reference_country_code: str = DEFAULT_REFERENCE_COUNTRY,) -> list[SystemMessage | HumanMessage]:
    """Construct destination generation instructions and input data."""

    excluded_destinations = [
        DestinationIdentity.from_recommendation(recommendation).model_dump()
        for batch in exploration.active_history
        for recommendation in batch.recommendations
    ]

    preferred_minimum_budget = (planning_input.budget * Decimal( str(settings.DESTINATION_MIN_PREFERRED_BUDGET_UTILIZATION)))

    preferred_maximum_budget = (planning_input.budget * Decimal( str(settings.DESTINATION_MAX_PREFERRED_BUDGET_UTILIZATION)))

    if preferred_minimum_budget > preferred_maximum_budget:
        raise ValueError("Invalid preferred budget utilization range.")    

    payload = {
        "budget_inr": str(planning_input.budget),
        "duration_days": planning_input.duration_days,
        "reference_country_code": reference_country_code,
        "maximum_recommendations": settings.DESTINATION_CANDIDATE_POOL_SIZE,
        "final_recommendation_limit": MAX_DESTINATION_RECOMMENDATIONS,
        "preferred_minimum_budget_inr": str(preferred_minimum_budget),
        "preferred_maximum_budget_inr": str(preferred_maximum_budget),
        "price_type": "estimated",
        "estimation_travellers": 1,
        "actual_traveller_count": None,
        "departure_city": None,
        "travel_dates": None,
        "preferences": exploration.preferences.model_dump(mode="json"),
        "excluded_destinations": excluded_destinations,
    }

    return [
        SystemMessage(content=DESTINATION_SYSTEM_PROMPT),
        HumanMessage(content=json.dumps(payload, ensure_ascii=False)),
    ]


def invoke_destination_llm(planning_input: TravelPlanningInput,exploration: DestinationExplorationState,) -> DestinationRecommendations:
    """Generate a diverse structured destination candidate pool."""

    from app.core.llm import get_structured_llm

    llm = get_structured_llm(DestinationRecommendations, temperature=settings.DESTINATION_LLM_TEMPERATURE,)

    messages = build_destination_messages(planning_input,exploration,)

    response = llm.invoke(messages)

    if isinstance(response, DestinationRecommendations):
        return response

    return DestinationRecommendations.model_validate(response)


def is_destination_feasible(recommendation: DestinationRecommendation, planning_input: TravelPlanningInput) -> bool:
    """Validate preliminary budget and duration constraints."""

    estimated_budget = Decimal(str(recommendation.estimated_budget_inr))

    return (
        estimated_budget.is_finite()
        and Decimal("0") < estimated_budget <= planning_input.budget
        and recommendation.duration_days == planning_input.duration_days
    )


def normalize_destination( recommendation: DestinationRecommendation, reference_country_code: str = DEFAULT_REFERENCE_COUNTRY,) -> DestinationRecommendation:
    """Normalize classification and remove unverified document claims."""

    data = recommendation.model_dump(round_trip=True)

    data["trip_type"] = (
        "domestic"
        if recommendation.country_code == reference_country_code
        else "international"
    )

    data["visa_required"] = None
    data["passport_required"] = None

    disclosure = (
        "Preliminary single-traveller estimate using the reference country. "
        "Actual costs depend on departure city, travel dates and traveller count."
    )

    data["reason"] = f"{recommendation.reason} {disclosure}"

    return DestinationRecommendation.model_validate(data)


def matches_destination_scope(recommendation: DestinationRecommendation, preferences: DestinationPreferences) -> bool:
    """Check whether a recommendation matches the requested scope."""

    return (
        preferences.scope == "both"
        or recommendation.trip_type == preferences.scope
    )


def get_destination_key(recommendation: DestinationRecommendation) -> tuple[str, str, str]:
    """Return the normalized identity of a recommendation."""

    return DestinationIdentity.from_recommendation(recommendation).identity_key

def get_geographical_group(recommendation: DestinationRecommendation,) -> tuple[str, str]:
    """Identify a geographical group for diversity ranking."""

    country = recommendation.country_code.upper()

    if recommendation.trip_type == "domestic":
        region = ( recommendation.state or "unknown").strip().casefold()
        return country, region

    return country, "international"


def rank_geographically_diverse_destinations(recommendations: list[DestinationRecommendation],) -> list[DestinationRecommendation]:
    """Prioritize geographical diversity while preserving candidate order."""

    remaining = list(recommendations)

    ranked: list[DestinationRecommendation] = []

    group_counts: dict[tuple[str, str], int] = {}

    while remaining:
        best_index = min(
            range(len(remaining)),
            key=lambda index: (
                group_counts.get(
                    get_geographical_group(
                        remaining[index]
                    ),
                    0,
                ),
                index,
            ),
        )

        selected = remaining.pop(best_index)
        group = get_geographical_group(selected)
        group_counts[group] = ( group_counts.get(group, 0) + 1)
        ranked.append(selected)

    return ranked

def get_budget_utilization_score(recommendation: DestinationRecommendation,planning_input: TravelPlanningInput,) -> Decimal:
    """Rank destinations by preferred budget utilization."""

    estimated_budget = Decimal(str(recommendation.estimated_budget_inr))

    total_budget = Decimal(str(planning_input.budget))

    minimum = Decimal(str(settings.DESTINATION_MIN_PREFERRED_BUDGET_UTILIZATION))

    maximum = Decimal(str(settings.DESTINATION_MAX_PREFERRED_BUDGET_UTILIZATION))

    if total_budget <= 0:
        raise ValueError("Total budget must be positive.")

    if not Decimal("0") <= minimum <= maximum <= Decimal("1"):
        raise ValueError("Invalid budget utilization range.")

    utilization = estimated_budget / total_budget

    if minimum <= utilization <= maximum:
        return Decimal("1")

    if utilization < minimum:
        return utilization / minimum

    return max(
      Decimal("0"),
        Decimal("1") - (utilization - maximum),
    )

def select_balanced_destinations( recommendations: list[DestinationRecommendation], limit: int = MAX_DESTINATION_RECOMMENDATIONS,) -> list[DestinationRecommendation]:
    """Select geographically diverse domestic and international options."""
    if limit <= 0:
        raise ValueError("Recommendation limit must be positive.")

    domestic = rank_geographically_diverse_destinations([
        item for item in recommendations
        if item.trip_type == "domestic"
    ])

    international = rank_geographically_diverse_destinations([
        item for item in recommendations
        if item.trip_type == "international"
    ])

    selected: list[DestinationRecommendation] = []

    while len(selected) < limit and (domestic or international):
        if domestic:
            selected.append(domestic.pop(0))

        if international and len(selected) < limit:
            selected.append(international.pop(0))

    return selected

def select_budget_optimized_destinations(recommendations: list[DestinationRecommendation],planning_input: TravelPlanningInput,limit: int = MAX_DESTINATION_RECOMMENDATIONS,) -> list[DestinationRecommendation]:
    """Prioritize realistic destinations within the preferred budget range."""

    if limit <= 0:
        raise ValueError("Recommendation limit must be positive.")

    total_budget = Decimal(str(planning_input.budget))

    minimum_ratio = Decimal(
        str(
            settings.DESTINATION_MIN_PREFERRED_BUDGET_UTILIZATION
        )
    )

    maximum_ratio = Decimal(
        str(
            settings.DESTINATION_MAX_PREFERRED_BUDGET_UTILIZATION
        )
    )

    if total_budget <= 0:
        raise ValueError("Total budget must be positive.")

    if not Decimal("0") <= minimum_ratio <= maximum_ratio <= Decimal("1"):
        raise ValueError("Invalid budget utilization range.")

    minimum_budget = total_budget * minimum_ratio
    maximum_budget = total_budget * maximum_ratio

    preferred = []
    near_limit = []
    economical = []

    for recommendation in recommendations:

        estimated_budget = Decimal(
            str(recommendation.estimated_budget_inr)
        )

        if minimum_budget <= estimated_budget <= maximum_budget:
            preferred.append(recommendation)

        elif maximum_budget < estimated_budget <= total_budget:
            near_limit.append(recommendation)

        elif Decimal("0") < estimated_budget < minimum_budget:
            economical.append(recommendation)

    preferred.sort(
        key=lambda item: Decimal(
            str(item.estimated_budget_inr)
        ),
        reverse=True,
    )

    near_limit.sort(
        key=lambda item: Decimal(
            str(item.estimated_budget_inr)
        ),
    )

    economical.sort(
        key=lambda item: Decimal(
            str(item.estimated_budget_inr)
        ),
        reverse=True,
    )

    selected: list[DestinationRecommendation] = []

    for group in (preferred, near_limit, economical):

        remaining_slots = limit - len(selected)

        if remaining_slots <= 0:
            break

        if not group:
            continue

        ranked = rank_geographically_diverse_destinations(
            group
        )

        selected.extend(
            ranked[:remaining_slots]
        )

    return selected




# def validate_destination_recommendations(response: DestinationRecommendations,planning_input: TravelPlanningInput,exploration: DestinationExplorationState,) -> DestinationRecommendations:
#     """Filter invalid, duplicate and previously recommended destinations."""

#     valid_recommendations = []

#     seen = set(exploration.excluded_destination_keys)

#     # Conservative name-country comparison also prevents duplicates
#     # when a previously recommended region is omitted or changed.
#     seen_name_country = {
#         (name, country)
#         for name, country, region in seen
#     }

#     for recommendation in response.recommendations[:settings.DESTINATION_CANDIDATE_POOL_SIZE]:
#         if not is_destination_feasible(recommendation, planning_input):
#             continue

#         normalized = normalize_destination(recommendation)

#         if not matches_destination_scope(normalized, exploration.preferences):
#             continue

#         key = get_destination_key(normalized)

#         name_country = (key[0], key[1])

#         if key in seen or name_country in seen_name_country:
#             continue

#         seen.add(key)
#         seen_name_country.add(name_country)

#         valid_recommendations.append(normalized)

#         balanced = select_budget_optimized_destinations(
#             recommendations=valid_recommendations,
#             planning_input=planning_input,
#             limit=MAX_DESTINATION_RECOMMENDATIONS,
#         )

#     budget_ranked = sorted( valid_recommendations, 
#                         key=lambda recommendation: get_budget_utilization_score(
#                           recommendation,
#                           planning_input,),
#                         reverse=True,)

#     balanced = select_balanced_destinations(budget_ranked)

#     return DestinationRecommendations(recommendations=balanced,)

def validate_destination_recommendations(response: DestinationRecommendations,planning_input: TravelPlanningInput,exploration: DestinationExplorationState,) -> DestinationRecommendations:
    """Filter invalid, duplicate and previously recommended destinations."""

    valid_recommendations = []

    seen = set(exploration.excluded_destination_keys)

    # Prevent duplicates when a previously recommended
    # region is omitted or changed.
    seen_name_country = {(name, country)
        for name, country, region in seen
    }

    for recommendation in response.recommendations[:settings.DESTINATION_CANDIDATE_POOL_SIZE]:
        if not is_destination_feasible(recommendation,planning_input,):
            continue

        normalized = normalize_destination(recommendation)

        if not matches_destination_scope(normalized,exploration.preferences,):
            continue

        key = get_destination_key(normalized)

        name_country = (key[0], key[1])

        if key in seen or name_country in seen_name_country:
            continue

        seen.add(key)
        seen_name_country.add(name_country)

        valid_recommendations.append(normalized)

    # Apply budget-optimized ranking after validating
    # all generated candidates.
    balanced = select_budget_optimized_destinations(
        recommendations=valid_recommendations,
        planning_input=planning_input,
        limit=MAX_DESTINATION_RECOMMENDATIONS,
    )

    return DestinationRecommendations(recommendations=balanced,)


def get_generation_block_reason(exploration: DestinationExplorationState,now: datetime,) -> str | None:
    """Determine whether another destination generation is permitted."""

    if exploration.total_generation_attempts >= settings.DESTINATION_MAX_WORKFLOW_ATTEMPTS:
        return "The workflow destination generation limit has been reached."

    if exploration.generation_attempts >= settings.DESTINATION_MAX_REVISION_ATTEMPTS:
        return "The current trip destination generation limit has been reached."

    if exploration.last_generation_at is not None:
        elapsed = (
            now - exploration.last_generation_at
        ).total_seconds()

        if elapsed < settings.DESTINATION_GENERATION_COOLDOWN_SECONDS:
            return "Please wait before exploring more destinations."

    return None


def destination_agent(state: TravelState) -> TravelStateUpdate:
    """Generate and store a controlled batch of destination recommendations."""

    planning_input = state["planning_input"]
    exploration = state["destination_exploration"]

    now = datetime.now(timezone.utc)

    block_reason = get_generation_block_reason(exploration, now)

    if block_reason is not None:
        logger.info("Destination generation blocked: %s", block_reason)

        status = (
            "limit_reached"
            if exploration.total_generation_attempts >= settings.DESTINATION_MAX_WORKFLOW_ATTEMPTS
            or exploration.generation_attempts >= settings.DESTINATION_MAX_REVISION_ATTEMPTS
            else "awaiting_user"
        )

        update: TravelStateUpdate = {
            "destination_recommendations": DestinationRecommendations(
                recommendations=[],
            ),
            "destination_exploration": update_exploration(
                exploration,
                status=status,
            ),
        }

        validate_agent_output_fields("destination", set(update.keys()))

        return update

    attempted = update_exploration(
        exploration,
        generation_attempts=exploration.generation_attempts + 1,
        total_generation_attempts=exploration.total_generation_attempts + 1,
        last_generation_at=now,
        status="generating",
    )

    try:
        response = invoke_destination_llm(
            planning_input,
            attempted,
        )

        validated = validate_destination_recommendations(
            response,
            planning_input,
            attempted,
        )

    except Exception as exc:
        logger.warning("Destination generation unsuccessful: %s - %s", type(exc).__name__,str(exc))

        update = {
            "destination_recommendations": DestinationRecommendations(
                recommendations=[],
            ),
            "destination_exploration": update_exploration(
                attempted,
                status="awaiting_user",
            ),
        }

        validate_agent_output_fields("destination", set(update.keys()))

        return update

    generated_at = datetime.now(timezone.utc)

    batch = DestinationRecommendationBatch(
        batch_id=uuid4(),
        input_revision=attempted.input_revision,
        batch_number=attempted.generation_count + 1,
        planning_input=planning_input,
        preferences=attempted.preferences,
        recommendations=validated.recommendations,
        generated_at=generated_at,
    )

    updated_exploration = update_exploration(
        attempted,
        recommendation_history=[
            *attempted.recommendation_history,
            batch,
        ],
        generation_count=attempted.generation_count + 1,
        last_generation_at=generated_at,
        status=(
            "awaiting_user"
            if validated.recommendations
            else "no_new_results"
        ),
    )

    update = {
        "destination_recommendations": validated,
        "destination_exploration": updated_exploration,
    }

    validate_agent_output_fields("destination", set(update.keys()))

    return update