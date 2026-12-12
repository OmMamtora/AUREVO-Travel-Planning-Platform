import logging

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from langchain_core.messages import HumanMessage, SystemMessage

from pydantic import BaseModel, ConfigDict, Field
from types import MappingProxyType
from typing import Literal, Mapping

from app.schemas.supervisor import SupervisorDecision
from app.schemas.workflow import WorkflowStage, UserInputField, UserInputRequest, WorkflowMetadata, WorkflowError
from app.workflows.state import TravelState, TravelStateUpdate
from app.schemas.planning import TravelDetails
from app.agents.supervisor_prompt import SUPERVISOR_SYSTEM_PROMPT
from app.schemas.destination import DestinationIdentity, normalize_destination_text




logger = logging.getLogger(__name__)

SpecializedAgentName = Literal[
    "destination",
    "transport",
    "hotel",
    "research",
    "budget",
    "itinerary"
]


@dataclass(frozen=True, slots = True)
class AgentDefinition:
    """Define the responsibilities and dependecies of a specialized agent."""

    name: SpecializedAgentName
    stage: WorkflowStage
    description: str
    required_state_fields: tuple[str, ...]
    output_fields: tuple[str, ...]

AGENT_REGISTRY: Mapping[SpecializedAgentName, AgentDefinition] = MappingProxyType({
    "destination": AgentDefinition(
        name="destination",
        stage="destination_recommendation",
        description="Generate feasible, preference-aware destination recommendations.",
        required_state_fields=("planning_input","destination_exploration"),
        output_fields=("destination_recommendations","destination_exploration",),
    ),

    "transport": AgentDefinition(
        name ="transport",
        stage = "transport_search",
        description="Search and compare flight and train trasnportation options.",
        required_state_fields=("planning_input","selected_destination","travel_details"),
        output_fields=("transport_recommendations",)
    ),

    "hotel": AgentDefinition(
        name = "hotel",
        stage = "accommodation_search",
        description= "Search and comapre suitable accommodation options.",
        required_state_fields=("planning_input","selected_destination","travel_details"),
        output_fields=("accommodation_recommendations",)
    ),

    "research": AgentDefinition(
        name = "research",
        stage = "research",
        description="Collect relevant and verifiable destination research.",
        required_state_fields=("selected_destination","travel_details"),
        output_fields=("research",)
    ),

    "budget":AgentDefinition(
        name = "budget",
        stage = "budget_optimization",
        description="Optimize travel expenses and recommend suitable travel options.",
        required_state_fields=("planning_input","selected_destination","travel_details","transport_recommendations","accommodation_recommendations","research"),
        output_fields=("budget_allocation","selected_transport","selected_accommodation"),
    ),

    "itinerary":AgentDefinition(
        name = "itinerary",
        stage="itinerary_generation",
        description="Generate a day-wise itinerary using the optimized travel plan.",
        required_state_fields=("planning_input","selected_destination","travel_details","selected_transport","selected_accommodation","budget_allocation","research"),
        output_fields=("itinerary",)
    ),
    
})

AGENT_EXECUTION_ORDER: tuple[SpecializedAgentName, ...] = (
    "destination",
    "transport",
    "hotel",
    "research",
    "budget",
    "itinerary"
)

SHARED_AGENT_OUTPUT_FIELDS: frozenset[str] = frozenset({"messages",})

def get_agent_definition(agent_name: SpecializedAgentName) -> AgentDefinition:
    """Return the registered definition of a specialized agent."""

    if agent_name not in AGENT_REGISTRY:
        raise ValueError(f"Unsupported specialized agent: {agent_name}")

    return AGENT_REGISTRY[agent_name]


def get_agent_stage(agent_name: SpecializedAgentName) -> WorkflowStage:
    """Return the workflow stage associated with an agent."""

    return get_agent_definition(agent_name).stage


def get_required_state_fields(agent_name: SpecializedAgentName) -> tuple[str, ...]:
    """Return the structural state dependencies of an agent."""

    return get_agent_definition(agent_name).required_state_fields


def get_agent_output_fields(agent_name: SpecializedAgentName) -> frozenset[str]:
    """Return the state fields that an agent is permitted to update."""

    definition = get_agent_definition(agent_name)

    return frozenset(definition.output_fields) | SHARED_AGENT_OUTPUT_FIELDS


def is_valid_agent_stage(agent_name: SpecializedAgentName, stage: WorkflowStage) -> bool:
    """Determine whether an agent belongs to the specified workflow stage."""

    return get_agent_stage(agent_name) == stage


def validate_agent_output_fields(agent_name: SpecializedAgentName, output_fields: set[str]) -> None:
    """Reject state updates outside the agent's permitted responsibilities."""

    allowed_fields = get_agent_output_fields(agent_name)
    unauthorized_fields = output_fields - allowed_fields

    if unauthorized_fields:
        fields = ", ".join(sorted(unauthorized_fields))

        raise ValueError(f"Agent '{agent_name}' cannot update state fields: {fields}")

@dataclass(frozen=True, slots=True)
class AgentReadiness:
    """Represent the structural readiness of a specialized agent."""

    agent: SpecializedAgentName
    stage: WorkflowStage
    missing_fields: tuple[str, ...]
    has_output: bool

    @property
    def is_ready(self) -> bool:
        """Determine whether all structural dependencies are available."""

        return not self.missing_fields


@dataclass(frozen=True, slots=True)
class TravelStateAnalysis:
    """Represent a summary of the current travel planning state."""

    workflow_status: str
    current_stage: WorkflowStage

    has_destination_recommendations: bool
    has_selected_destination: bool
    has_transport_recommendations: bool
    has_accommodation_recommendations: bool
    has_research: bool
    has_budget_allocation: bool
    has_itinerary: bool
    has_consolidated_plan: bool

    agent_readiness: tuple[AgentReadiness, ...]

    @property
    def available_agents(self) -> tuple[SpecializedAgentName, ...]:
        """Return structurally ready agents without generated outputs."""

        return tuple(
            item.agent for item in self.agent_readiness
            if item.is_ready and not item.has_output
        )

def is_state_field_available(state: TravelState, field_name: str) -> bool:
    """Determine whether a state field contains usable structural information."""

    value = state.get(field_name)

    if value is None:
        return False

    if isinstance(value, str):
        return bool(value.strip())

    if isinstance(value, (list, tuple, dict, set)):
        return bool(value)

    return True


def get_missing_state_fields(state: TravelState, agent_name: SpecializedAgentName) -> tuple[str, ...]:
    """Identify missing structural dependencies for an agent."""

    required_fields = get_required_state_fields(agent_name)

    missing = tuple(field for field in required_fields if not is_state_field_available(state, field))
    if agent_name != "destination" and not has_feasible_destination(state):
        missing += ("destination_feasibility",)
    return missing


def has_agent_output(state: TravelState, agent_name: SpecializedAgentName) -> bool:
    """Determine whether an agent has generated its required output."""

    if agent_name == "destination":
        return state.get("destination_recommendations") is not None
    
    definition = get_agent_definition(agent_name)

    return all(
        is_state_field_available(state, field)
        for field in definition.output_fields
    )


def is_agent_ready(state: TravelState, agent_name: SpecializedAgentName) -> bool:
    """Determine whether an agent has its structural dependencies."""

    return not get_missing_state_fields(state, agent_name)


def get_available_agents(state: TravelState) -> tuple[SpecializedAgentName, ...]:
    """Return structurally ready agents that have not populated their outputs."""

    return tuple(
        agent for agent in AGENT_EXECUTION_ORDER
        if is_agent_ready(state, agent)
        and not has_agent_output(state, agent)
    )


def analyze_travel_state(state: TravelState) -> TravelStateAnalysis:
    """Analyze workflow information and specialized agent readiness."""

    readiness = tuple(
        AgentReadiness(
            agent=agent,
            stage=get_agent_stage(agent),
            missing_fields=get_missing_state_fields(state, agent),
            has_output=has_agent_output(state, agent),
        )
        for agent in AGENT_EXECUTION_ORDER
    )

    return TravelStateAnalysis(
        workflow_status=state["workflow"].status,
        current_stage=state["workflow"].current_stage,
        has_destination_recommendations=has_agent_output(state, "destination"),
        has_selected_destination=is_state_field_available(state, "selected_destination"),
        has_transport_recommendations=has_agent_output(state, "transport"),
        has_accommodation_recommendations=has_agent_output(state, "hotel"),
        has_research=has_agent_output(state, "research"),
        has_budget_allocation=is_state_field_available(state, "budget_allocation"),
        has_itinerary=has_agent_output(state, "itinerary"),
        has_consolidated_plan=is_state_field_available(state, "plan_hash"),
        agent_readiness=readiness,
    )

# def normalize_travel_details(state: TravelState) -> TravelDetails:
#     """Derive travel dates when possible and validate trip duration."""

#     details = state["travel_details"]
#     duration = state["planning_input"].duration_days

#     start_date = details.start_date
#     end_date = details.end_date

#     if start_date is not None and end_date is None:
#         end_date = start_date + timedelta(days=duration - 1)

#     elif end_date is not None and start_date is None:
#         start_date = end_date - timedelta(days=duration - 1)

#     if start_date is not None and end_date is not None:
#         actual_duration = (end_date - start_date).days + 1

#         if actual_duration != duration:
#             raise ValueError("Travel dates do not match the requested duration.")

#     return TravelDetails(
#         departure_city=details.departure_city,
#         departure_country_code=details.departure_country_code,
#         start_date=start_date,
#         end_date=end_date,
#         travellers=details.travellers,
#     )


def normalize_travel_details(state: TravelState) -> TravelDetails:
    """Derive travel dates while preserving existing travel details."""

    details = state["travel_details"]
    duration = state["planning_input"].duration_days

    start_date = details.start_date
    end_date = details.end_date

    if start_date is not None and end_date is None:
        end_date = start_date + timedelta(days=duration - 1)

    elif end_date is not None and start_date is None:
        start_date = end_date - timedelta(days=duration - 1)

    if start_date is not None and end_date is not None:
        actual_duration = (end_date - start_date).days + 1

        if actual_duration != duration:
            raise ValueError("Travel dates do not match the requested duration.")

    normalized_data = details.model_dump()

    normalized_data.update({
        "start_date": start_date,
        "end_date": end_date,
    })

    return TravelDetails.model_validate(normalized_data)



def get_missing_travel_details(state: TravelState) -> tuple[UserInputField, ...]:
    """Identify information required for transportation and hotel searches."""

    details = normalize_travel_details(state)

    missing: list[UserInputField] = []

    if not details.departure_city or not details.departure_city.strip():
        missing.append("departure_city")

    if details.departure_country_code is None:
        missing.append("departure_country_code")

    if details.start_date is None:
        missing.append("start_date")

    if details.travellers is None:
        missing.append("travellers")

    return tuple(missing)


def get_missing_user_information(state: TravelState) -> tuple[UserInputField, ...]:
    if state.get("destination_recommendations") is None:
        return ()
    if state.get("selected_destination") is None and state.get("custom_destination") is None:
        return ("destination_action",)
    try:
        return get_missing_travel_details(state)
    except (ValueError, OverflowError):
        return ("start_date", "end_date")

def create_agent_decision(agent_name: SpecializedAgentName, reason: str) -> SupervisorDecision:
    """Create a deterministic decision to execute a specialized agent."""

    return SupervisorDecision(
        action="execute_agent",
        next_agent=agent_name,
        next_stage=get_agent_stage(agent_name),
        reason=reason,
    )


def create_input_decision(stage: WorkflowStage, fields: tuple[UserInputField, ...], reason: str) -> SupervisorDecision:
    """Create a decision requesting necessary user information."""

    return SupervisorDecision(
        action="request_user_input",
        next_stage=stage,
        required_fields=list(fields),
        reason=reason,
    )


def create_failure_decision(stage: WorkflowStage, reason: str) -> SupervisorDecision:
    """Create a safe workflow failure decision."""

    return SupervisorDecision(
        action="fail",
        next_stage=stage,
        reason=reason,
    )


def create_approval_decision() -> SupervisorDecision:
    """Request human review of the consolidated travel plan."""

    return SupervisorDecision(
        action="request_approval",
        next_stage="human_approval",
        required_fields=["approval_decision"],
        reason="The consolidated travel plan requires human approval.",
    )


def is_current_approval(state: TravelState, now: datetime | None = None) -> bool:
    """Check whether approval belongs to the current plan and user."""

    approval = state.get("approval")
    plan_hash = state.get("plan_hash")
    plan_version = state.get("plan_version")
    workflow = state["workflow"]

    if approval is None or not plan_hash or plan_version is None:
        return False

    if approval.status != "approved":
        return False

    if approval.trip_id != workflow.trip_id:
        return False

    if approval.user_id != workflow.user_id:
        return False

    if approval.plan_version != plan_version:
        return False

    if approval.plan_hash != plan_hash:
        return False

    current_time = now or datetime.now(timezone.utc)

    if approval.decided_at is None or approval.decided_at > current_time:
        return False

    if approval.expires_at is not None:
        if current_time >= approval.expires_at:
            return False

    return True


def matches_custom_destination(custom, identity: DestinationIdentity) -> bool:
    return (
        normalize_destination_text(custom.destination) == normalize_destination_text(identity.destination)
        and (custom.country_code is None or custom.country_code == identity.country_code)
        and (not custom.state or normalize_destination_text(custom.state) == normalize_destination_text(identity.state or ""))
    )


def has_current_destination_feasibility(state: TravelState) -> bool:
    assessment = state.get("destination_feasibility")
    selected = state.get("selected_destination")
    custom = state.get("custom_destination")
    exploration = state.get("destination_exploration")
    if assessment is None or exploration is None or (selected is None and custom is None):
        return False
    try:
        if get_missing_travel_details(state):
            return False
        details = normalize_travel_details(state)
        validate_destination_selection(state)
    except (ValueError, OverflowError):
        return False
    if selected is not None and selected.duration_days != state["planning_input"].duration_days:
        return False
    if selected is not None and assessment.destination.identity_key != DestinationIdentity.from_recommendation(selected).identity_key:
        return False
    if custom is not None and selected is not None and assessment.estimated_budget_inr is not None and Decimal(str(selected.estimated_budget_inr)) != assessment.estimated_budget_inr:
        return False
    if custom is not None and not matches_custom_destination(custom, assessment.destination):
        return False
    return (
        assessment.input_revision == exploration.input_revision
        and assessment.planning_input == state["planning_input"]
        and assessment.departure_city == details.departure_city
        and assessment.departure_country_code == details.departure_country_code
        and assessment.travellers == details.travellers
        and assessment.start_date == details.start_date
        and assessment.end_date == details.end_date
    )


def has_feasible_destination(state: TravelState) -> bool:
    return (state.get("selected_destination") is not None
            and has_current_destination_feasibility(state)
            and state["destination_feasibility"].status == "preliminarily_feasible")

def select_next_action(state: TravelState) -> SupervisorDecision:
    """Determine the next workflow operation using deterministic rules."""

    workflow = state["workflow"]

    if workflow.status == "completed":
        return SupervisorDecision(
            action="complete",
            next_stage="completed",
            reason="The travel planning workflow is already completed.",
        )

    if workflow.status == "cancelled":
        return SupervisorDecision(
            action="cancel",
            next_stage=workflow.current_stage,
            reason="The travel planning workflow has been cancelled.",
        )

    if workflow.current_stage in ("hotel_booking", "booking_confirmation"):
        raise ValueError("Booking workflows must be handled by the booking service.")

    if workflow.status == "failed":
        return create_failure_decision(
            workflow.current_stage,
            "The workflow contains an unresolved failure.",
        )


    if (workflow.status == "waiting_for_user" and workflow.current_stage == "destination_selection" and state.get("destination_user_action") is not None):
        return SupervisorDecision(
            action="process_destination_action",
            next_stage="destination_selection",
            reason="Process the user's destination exploration decision.",
        )
    
    if workflow.status == "waiting_for_user":
        return SupervisorDecision(
            action="wait",
            next_stage=workflow.current_stage,
            reason="The workflow is waiting for the requested user information.",
        )

    analysis = analyze_travel_state(state)

    # Step 1: Generate destination recommendations.
    recommendations = state.get("destination_recommendations")

    if recommendations is None:
        return create_agent_decision(
            "destination",
            "Generate destination recommendations using the current exploration context.",
        )

    # Step 2: Request the user's destination decision.

    selected_destination = state.get("selected_destination")
    custom_destination = state.get("custom_destination")

    if selected_destination is None and custom_destination is None:
        return create_input_decision(
            "destination_selection",
            ("destination_action",),
            "Select a destination, explore more destinations, refine preferences, edit trip details or choose your own destination.",
        )

    validate_destination_selection(state)

    # Step 3: Collect necessary travel details.
    try:
        missing_fields = get_missing_travel_details(state)

    except (ValueError, OverflowError):
        return create_input_decision(
            "travel_details",
            ("start_date", "end_date"),
            "The supplied travel dates do not match the trip duration.",
        )

    if missing_fields:
        return create_input_decision(
            "travel_details",
            missing_fields,
            "Additional information is required for travel searches.",
        )

    if not has_current_destination_feasibility(state) or (
        state["destination_feasibility"].status == "preliminarily_feasible"
        and state.get("selected_destination") is None
    ):
        return SupervisorDecision(
            action="assess_destination_feasibility",
            next_stage="destination_feasibility",
            reason="Assess destination feasibility using confirmed travel details.",
        )
    if not has_feasible_destination(state):
        return create_input_decision(
            "destination_feasibility", ("destination_feasibility",),
            "Preliminary feasibility is not established. Review or revise the trip.",
        )

    # Step 4: Generate transportation options.
    if not analysis.has_transport_recommendations:
        return create_agent_decision(
            "transport",
            "Transportation options have not been generated.",
        )

    if not state["transport_recommendations"].options:
        return create_failure_decision(
            "transport_search",
            "No suitable transportation options were returned.",
        )

    # Step 5: Generate accommodation options.
    if not analysis.has_accommodation_recommendations:
        return create_agent_decision(
            "hotel",
            "Accommodation options have not been generated.",
        )

    if not state["accommodation_recommendations"].options:
        return create_failure_decision(
            "accommodation_search",
            "No suitable accommodation options were returned.",
        )

    # Step 6: Generate destination research.
    if not analysis.has_research:
        return create_agent_decision(
            "research",
            "Required destination research has not been generated.",
        )

    research = state["research"]

    if research.status in ("pending", "failed"):
        return create_failure_decision(
            "research",
            "Destination research is incomplete or unsuccessful.",
        )

    # Step 7: Optimize the travel budget.
    if not analysis.has_budget_allocation:
        return create_agent_decision(
            "budget",
            "The travel budget has not been optimized.",
        )

    allocation = state["budget_allocation"]

    if not allocation.is_within_budget:
        return create_failure_decision(
            "budget_optimization",
            "No feasible travel allocation within the requested budget was produced.",
        )

    if not state.get("selected_transport") or not state.get("selected_accommodation"):
        return create_failure_decision(
            "budget_optimization",
            "The optimized travel plan does not contain required travel selections.",
        )

    # Step 8: Generate the day-wise itinerary.
    if not analysis.has_itinerary:
        return create_agent_decision(
            "itinerary",
            "The day-wise travel itinerary has not been generated.",
        )

    # Step 9: Consolidate the complete travel plan.
    if not analysis.has_consolidated_plan:
        return SupervisorDecision(
            action="consolidate_plan",
            next_stage="plan_consolidation",
            reason="The required agent outputs are ready for consolidation.",
        )

    # Step 10: Process human approval.
    approval = state.get("approval")

    if approval is not None:
        same_plan = (
            approval.trip_id == workflow.trip_id
            and approval.user_id == workflow.user_id
            and approval.plan_version == state.get("plan_version")
            and approval.plan_hash == state.get("plan_hash")
        )

        if same_plan and approval.status == "rejected":
            return SupervisorDecision(
                action="cancel",
                next_stage="human_approval",
                reason="The user rejected the consolidated travel plan.",
            )

        if same_plan and approval.status == "modification_requested":
            return SupervisorDecision(
                action="replan",
                next_stage="human_approval",
                reason="The user requested modifications to the travel plan.",
            )

    if not is_current_approval(state):
        return create_approval_decision()

    # Step 11: Complete travel planning.
    return SupervisorDecision(
        action="complete",
        next_stage="completed",
        reason="The current travel plan has received valid human approval.",
    )

class SupervisorExplanation(BaseModel):
    """Represent an optional LLM-generated decision explanation."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    explanation: str = Field(min_length=1, max_length=500)


def generate_supervisor_explanation(decision: SupervisorDecision) -> str:
    """Generate an optional explanation without changing the workflow decision."""

    try:
        from app.core.llm import get_structured_llm

        llm = get_structured_llm(SupervisorExplanation)

        messages = [
            SystemMessage(content = SUPERVISOR_SYSTEM_PROMPT),
            HumanMessage(content=decision.model_dump_json())
        ]

        result = llm.invoke(messages)

        if isinstance(result, SupervisorExplanation):
            explanation = result
        else:
             explanation = SupervisorExplanation.model_validate(result)

        return explanation.explanation

    except Exception as e:
        logger.warning("Supervisor explanation unavailable: %s", type(e).__name__,)
        return decision.reason


def validate_destination_selection(state: TravelState) -> None:
    selected = state.get("selected_destination")
    custom = state.get("custom_destination")
    planning_input = state["planning_input"]
    if custom is not None:
        if selected is None:
            return
        if not matches_custom_destination(custom, DestinationIdentity.from_recommendation(selected)):
            raise ValueError("Resolved destination does not match the custom request.")
    else:
        exploration = state.get("destination_exploration")
        if selected is None or exploration is None or not any(
            batch.planning_input == planning_input and selected in batch.recommendations
            for batch in exploration.active_history
        ):
            raise ValueError("Selected destination is not in the current recommendation history.")
        if Decimal(str(selected.estimated_budget_inr)) > planning_input.budget:
            raise ValueError("The selected destination exceeds the requested budget.")
    if custom is None and selected.duration_days != planning_input.duration_days:
        raise ValueError("Destination duration does not match the requested duration.")

def validate_optimized_plan(state: TravelState) -> None:
    """Validate budget allocation and selected travel options."""

    allocation = state.get("budget_allocation")
    transport = state.get("transport_recommendations")
    accommodation = state.get("accommodation_recommendations")

    selected_transport = state.get("selected_transport", [])
    selected_accommodation = state.get("selected_accommodation", [])

    if allocation is None:
        raise ValueError("Budget allocation is missing.")

    if transport is None or accommodation is None:
        raise ValueError("Required travel recommendations are missing.")

    if not selected_transport or not selected_accommodation:
        raise ValueError("Optimized travel selections are missing.")

    if allocation.total_budget != state["planning_input"].budget:
        raise ValueError("Budget allocation does not match the user budget.")

    if allocation.duration_days != state["planning_input"].duration_days:
        raise ValueError("Budget allocation does not match the trip duration.")

    if allocation.travellers != state["travel_details"].travellers:
        raise ValueError("Budget allocation does not match the traveller count.")

    if not allocation.is_within_budget:
        raise ValueError("The optimized travel plan exceeds the budget.")

    transport_ids = [option.option_id for option in selected_transport]
    hotel_ids = [option.option_id for option in selected_accommodation]

    if len(transport_ids) != len(set(transport_ids)):
        raise ValueError("Duplicate transportation selections are not permitted.")

    if len(hotel_ids) != len(set(hotel_ids)):
        raise ValueError("Duplicate accommodation selections are not permitted.")

    for option in selected_transport:
        if option not in transport.options:
            raise ValueError("Selected transportation is not in the recommendations.")

        if option.availability == "unavailable":
            raise ValueError("Selected transportation is unavailable.")

        if option.travellers != allocation.travellers:
            raise ValueError("Transportation traveller count does not match.")

    for option in selected_accommodation:
        if option not in accommodation.options:
            raise ValueError("Selected accommodation is not in the recommendations.")

        if option.availability == "unavailable":
            raise ValueError("Selected accommodation is unavailable.")

        if option.travellers != allocation.travellers:
            raise ValueError("Accommodation traveller count does not match.")

    transport_total = Decimal("0.00")
    accommodation_total = Decimal("0.00")

    for option in selected_transport:
        if option.total_price.amount_inr is None:
            raise ValueError("Transportation price requires INR conversion.")

        transport_total += option.total_price.amount_inr

    for option in selected_accommodation:
        if option.total_price.amount_inr is None:
            raise ValueError("Accommodation price requires INR conversion.")

        accommodation_total += option.total_price.amount_inr

    if transport_total > allocation.breakdown.transportation:
        raise ValueError("Selected transportation exceeds its budget allocation.")

    if accommodation_total > allocation.breakdown.accommodation:
        raise ValueError("Selected accommodation exceeds its budget allocation.")

def validate_itinerary_consistency(state: TravelState) -> None:
    """Validate itinerary consistency with the selected travel plan."""

    itinerary = state.get("itinerary")
    destination = state.get("selected_destination")
    allocation = state.get("budget_allocation")

    if itinerary is None or destination is None or allocation is None:
        raise ValueError("Required itinerary information is missing.")

    details = normalize_travel_details(state)

    if itinerary.destination != destination.destination:
        raise ValueError("Itinerary destination does not match the selection.")

    if itinerary.country_code != destination.country_code:
        raise ValueError("Itinerary country does not match the selection.")

    if itinerary.duration_days != state["planning_input"].duration_days:
        raise ValueError("Itinerary duration does not match the requested duration.")

    if itinerary.travellers != details.travellers:
        raise ValueError("Itinerary traveller count does not match.")

    if itinerary.start_date != details.start_date:
        raise ValueError("Itinerary start date does not match.")

    if itinerary.end_date != details.end_date:
        raise ValueError("Itinerary end date does not match.")

    if itinerary.has_unknown_costs:
        raise ValueError("The itinerary contains unresolved activity costs.")

    category_totals: dict[str, Decimal] = {}

    for day in itinerary.days:
        for activity in day.activities:
            if activity.cost_status != "additional":
                continue

            category = activity.expense_category

            if category is None or activity.estimated_cost_inr is None:
                raise ValueError("An additional itinerary expense is incomplete.")

            category_totals[category] = (
                category_totals.get(category, Decimal("0.00"))
                + activity.estimated_cost_inr
            )

    for category, total in category_totals.items():
        category_budget = getattr(allocation.breakdown, category)

        if category == "transportation":
            category_budget -= sum(
                option.total_price.amount_inr
                for option in state["selected_transport"]
            )

        elif category == "accommodation":
            category_budget -= sum(
                option.total_price.amount_inr
                for option in state["selected_accommodation"]
            )

        if total > category_budget:
            raise ValueError(f"Itinerary expenses exceed the {category} allocation.")


def validate_supervisor_decision(state: TravelState, decision: SupervisorDecision) -> None:
    """Validate a proposed decision against mandatory workflow rules."""

    expected = select_next_action(state)

    actual_route = (
        decision.action,
        decision.next_agent,
        decision.next_stage,
        tuple(decision.required_fields),
    )

    expected_route = (
        expected.action,
        expected.next_agent,
        expected.next_stage,
        tuple(expected.required_fields),
    )

    if actual_route != expected_route:
        raise ValueError("Supervisor decision violates the required workflow route.")

    if decision.action in ("execute_agent", "retry_agent"):
        agent = decision.next_agent

        if agent not in AGENT_REGISTRY:
            raise ValueError("Unsupported specialized agent.")

        if not is_valid_agent_stage(agent, decision.next_stage):
            raise ValueError("Agent does not belong to the requested workflow stage.")

        if not is_agent_ready(state, agent):
            raise ValueError("Agent structural dependencies are missing.")

        if agent != "destination":
            validate_destination_selection(state)

            if get_missing_travel_details(state):
                raise ValueError("Required travel details are missing.")

            if not has_current_destination_feasibility(state):
                raise ValueError(
                    "A current destination feasibility assessment is required."
                )

            if state["destination_feasibility"].status != "preliminarily_feasible":
                raise ValueError(
                    "Destination feasibility has not been established."
                )

        if agent == "itinerary":
            validate_optimized_plan(state)

    if decision.action in ("consolidate_plan", "request_approval", "complete"):
        if state["workflow"].status == "completed":
            return

        validate_destination_selection(state)
        if not has_feasible_destination(state):
            raise ValueError("Current destination feasibility is required.")
        validate_optimized_plan(state)
        validate_itinerary_consistency(state)

        research = state.get("research")

        if research is None:
            raise ValueError("Required travel research is missing.")

        if research.has_critical_unverified_findings:
            raise ValueError("Critical research findings require verification.")

        if research.has_conflicting_information:
            raise ValueError("Conflicting research information must be resolved.")

    if decision.action == "complete":
        if not is_current_approval(state):
            raise ValueError("Valid human approval is required.")

def update_workflow_metadata(workflow: WorkflowMetadata, **changes) -> WorkflowMetadata:
    """Create a validated workflow metadata update without mutating the original."""

    data = workflow.model_dump(round_trip=True)

    data.update(changes)

    return WorkflowMetadata.model_validate(data)

def get_completed_planning_stages(state: TravelState) -> list[WorkflowStage]:
    completed = ["initialization"]
    def result():
        return [stage for stage in state["workflow"].planned_stages if stage in completed]
    if state.get("destination_recommendations") is None:
        return result()
    completed.append("destination_recommendation")
    try:
        validate_destination_selection(state)
    except ValueError:
        return result()
    completed.append("destination_selection")
    try:
        if get_missing_travel_details(state):
            return result()
    except (ValueError, OverflowError):
        return result()
    completed.append("travel_details")
    if not has_feasible_destination(state):
        return result()
    completed.append("destination_feasibility")
    transport = state.get("transport_recommendations")
    if transport is None or not transport.options:
        return result()
    completed.append("transport_search")
    accommodation = state.get("accommodation_recommendations")
    if accommodation is None or not accommodation.options:
        return result()
    completed.append("accommodation_search")
    research = state.get("research")
    if research is None or research.status not in ("partial", "completed"):
        return result()
    completed.append("research")
    if state.get("budget_allocation") is None:
        return result()
    validate_optimized_plan(state)
    completed.append("budget_optimization")
    if state.get("itinerary") is None:
        return result()
    validate_itinerary_consistency(state)
    completed.append("itinerary_generation")
    if not state.get("plan_hash") or research.has_critical_unverified_findings or research.has_conflicting_information:
        return result()
    completed.append("plan_consolidation")
    if is_current_approval(state):
        completed.append("human_approval")
    return result()

def build_failure_update(state: TravelState, decision: SupervisorDecision, now: datetime) -> TravelStateUpdate:
    """Prepare a validated update for an unsuccessful planning workflow."""

    workflow = state["workflow"]

    if workflow.status == "failed":
        return {
            "workflow": workflow,
            "supervisor_decision": decision,
        }

    error = WorkflowError(
        error_id=uuid4(),
        error_code="SUPERVISOR_PLANNING_FAILURE",
        category="validation",
        message=decision.reason,
        stage=decision.next_stage,
        agent="supervisor",
        retryable=False,
        occurred_at=now,
    )

    updated_workflow = update_workflow_metadata(
        workflow,
        status="failed",
        current_stage=decision.next_stage,
        started_at=workflow.started_at or now,
        updated_at=now,
        completed_at=now,
        pending_user_input=None,
        active_error=error,
        errors=[*workflow.errors, error],
        message=decision.reason,
    )

    return {
        "workflow": updated_workflow,
        "supervisor_decision": decision,
    }

def supervisor_agent(state: TravelState) -> TravelStateUpdate:
    """Analyze travel state and prepare the next validated workflow operation."""

    workflow = state["workflow"]

    now = max(datetime.now(timezone.utc), workflow.updated_at)

    working_state: TravelState = state.copy()

    try:
        if workflow.status in ("completed", "cancelled", "failed", "waiting_for_user"):
            decision = select_next_action(working_state)

            return {
                "supervisor_decision": decision,
                "workflow": workflow,
            }

        if workflow.current_stage in ("hotel_booking", "booking_confirmation"):
            raise ValueError("Booking operations are outside the planning supervisor.")

        # Normalize dates only after destination selection.
        if (
            working_state.get("selected_destination") is not None
            or working_state.get("custom_destination") is not None
        ):
            try:
                working_state["travel_details"] = normalize_travel_details(
                    working_state
                )

            except (ValueError, OverflowError):
                pass

            
        # Generate and validate the next decision.
        decision = select_next_action(working_state)

        validate_supervisor_decision(working_state, decision)

        if decision.action == "fail":
            return build_failure_update(working_state, decision, now)

        invalidated: TravelStateUpdate = {}
        if decision.action == "assess_destination_feasibility":
            invalidated = {
                "destination_feasibility": None,
                "transport_recommendations": None, "selected_transport": [],
                "accommodation_recommendations": None, "selected_accommodation": [],
                "research": None, "budget_allocation": None, "itinerary": None,
                "plan_hash": None, "approval": None,
                "plan_version": working_state.get("plan_version", 1) + 1,
            }
            if working_state.get("custom_destination") is not None:
                invalidated["selected_destination"] = None
            working_state.update(invalidated)
        completed_stages = get_completed_planning_stages(working_state)

        changes = {
            "status": "running",
            "current_stage": decision.next_stage,
            "started_at": workflow.started_at or now,
            "updated_at": now,
            "completed_at": None,
            "pending_user_input": None,
            "active_error": None,
            "completed_stages": completed_stages,
            "message": decision.reason,
        }

        # Pause for necessary user information or approval.
        if decision.action in ("request_user_input", "request_approval"):
            request = UserInputRequest(
                request_id=uuid4(),
                stage=decision.next_stage,
                required_fields=decision.required_fields,
                message=decision.reason,
                reason=decision.reason,
                requested_at=now,
            )

            changes["status"] = "waiting_for_user"
            changes["pending_user_input"] = request

        # Stop a rejected travel plan.
        elif decision.action == "cancel":
            changes["status"] = "cancelled"
            changes["completed_at"] = now

        # Complete an approved travel plan.
        elif decision.action == "complete":
            if set(completed_stages) != set(workflow.planned_stages):
                raise ValueError("Required workflow stages are incomplete.")

            changes["status"] = "completed"
            changes["current_stage"] = "completed"
            changes["completed_at"] = now

        updated_workflow = update_workflow_metadata(workflow, **changes)

        return {
            **invalidated,
            "workflow": updated_workflow,
            "travel_details": working_state["travel_details"],
            "supervisor_decision": decision,
        }

    except (ValueError, OverflowError) as exc:
        logger.warning(
            "Supervisor validation failed: %s",
            type(exc).__name__,
        )

        if workflow.current_stage in ("hotel_booking", "booking_confirmation"):
            raise

        failure = create_failure_decision(
            workflow.current_stage,
            "Travel planning could not continue because workflow validation failed.",
        )

        return build_failure_update(state, failure, now)

