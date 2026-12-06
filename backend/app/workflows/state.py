from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4


from typing import Annotated, NotRequired, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

from app.schemas.supervisor import SupervisorDecision
from app.schemas.planning import TravelPlanningInput, TravelDetails
from app.schemas.destination import DestinationRecommendation, DestinationRecommendations
from app.schemas.transport import TransportOption, TransportRecommendations
from app.schemas.accommodation import AccommodationOption, AccommodationRecommendations
from app.schemas.budget import BudgetAllocation
from app.schemas.itinerary import TravelItinerary
from app.schemas.research import TravelResearch
from app.schemas.booking import HumanApproval, HotelBookingState
from app.schemas.workflow import WorkflowMetadata, WorkflowStage

from app.schemas.destination import DestinationExplorationState, DestinationUserAction, DestinationFeasibilityResult, CustomDestinationInput



DEFAULT_PLANNING_STAGES: tuple[WorkflowStage, ...] = (
    "initialization",
    "destination_recommendation",
    "destination_selection",
    "travel_details",
    "destination_feasibility",
    "transport_search",
    "accommodation_search",
    "research",
    "budget_optimization",
    "itinerary_generation",
    "plan_consolidation",
    "human_approval",
)

class TravelState(TypedDict):
    """Represent the shared state of the AUREVO multi-agent travel workflow."""

    # Core planning information
    planning_input: TravelPlanningInput
    travel_details: TravelDetails

    # Workflow execution information
    workflow: WorkflowMetadata

    # Agent communication
    messages: Annotated[list[AnyMessage], add_messages]

    # Destination planning
    destination_recommendations: NotRequired[DestinationRecommendations | None]
    selected_destination: NotRequired[DestinationRecommendation | None]

    # Transportation planning
    transport_recommendations: NotRequired[TransportRecommendations | None]
    selected_transport: NotRequired[list[TransportOption]]

    # Accommodation planning
    accommodation_recommendations: NotRequired[AccommodationRecommendations | None]
    selected_accommodation: NotRequired[list[AccommodationOption]]

    # Reseach information
    research: NotRequired[TravelResearch | None]

    # Budget optimization
    budget_allocation: NotRequired[BudgetAllocation | None]

    # Itinerary generation
    itinerary: NotRequired[TravelItinerary | None]

    # Consolidated plan versioning
    plan_version: NotRequired[int]
    plan_hash: NotRequired[str | None]

    # Human-in-the-loop approval
    approval: NotRequired[HumanApproval | None]

    # Hotel Booking Information
    hotel_bookings: NotRequired[list[HotelBookingState]]

    # Supervisor routing decision
    supervisor_decision: NotRequired[SupervisorDecision]

    destination_exploration: NotRequired[DestinationExplorationState]

    destination_user_action: NotRequired[DestinationUserAction | None]

    destination_feasibility: NotRequired[DestinationFeasibilityResult | None]

    custom_destination: NotRequired[CustomDestinationInput | None]

    processed_destination_action_ids: NotRequired[list[UUID]]



class TravelStateUpdate(TypedDict, total=False):
    """Represent a partial state update returned by a workflow node."""

    planning_input: TravelPlanningInput
    travel_details: TravelDetails

    workflow: WorkflowMetadata

    messages: list[AnyMessage]

    # Destination planning
    destination_recommendations: DestinationRecommendations | None
    selected_destination: DestinationRecommendation | None

    # Transportation planning
    transport_recommendations: TransportRecommendations | None
    selected_transport: list[TransportOption]

    # Accommodation planning
    accommodation_recommendations: AccommodationRecommendations | None
    selected_accommodation: list[AccommodationOption]

    # Research information
    research: TravelResearch | None

    # Budget optimization
    budget_allocation: BudgetAllocation | None

    # Itinerary generation
    itinerary: TravelItinerary | None

    # Consolidated plan versioning
    plan_version: int
    plan_hash: str | None

    # Human-in-the-loop approval
    approval: HumanApproval | None

    # Hotel booking information
    hotel_bookings: list[HotelBookingState]

    # Supervisor routing decision
    supervisor_decision: SupervisorDecision

    # Destination exploration
    destination_exploration: DestinationExplorationState
    destination_user_action: DestinationUserAction | None
    destination_feasibility: DestinationFeasibilityResult | None
    custom_destination: CustomDestinationInput | None
    processed_destination_action_ids: list[UUID]


def initialize_travel_state(budget: Decimal | int | float | str, duration_days: int, trip_id: UUID, user_id: UUID) -> TravelState:
    """Initialize a new travel planning workflow using validated user input."""

    if not isinstance(trip_id, UUID):
        raise TypeError("Trip ID must be a valid UUID.")

    if not isinstance(user_id, UUID):
        raise TypeError("User ID must be a valid UUID.")

    planning_input = TravelPlanningInput( budget=budget, duration_days=duration_days)

    travel_details = TravelDetails()

    current_time = datetime.now(timezone.utc)

    workflow = WorkflowMetadata(
        workflow_id=uuid4(),
        trip_id=trip_id,
        user_id=user_id,
        status="pending",
        current_stage="initialization",
        planned_stages=list(DEFAULT_PLANNING_STAGES),
        created_at=current_time,
        updated_at=current_time,
        message="Travel planning workflow initialized.",
    )

    state: TravelState = {
        "planning_input": planning_input,
        "travel_details": travel_details,
        "workflow": workflow,
        "messages": [],
        "selected_destination": None,
        "selected_transport": [],
        "selected_accommodation": [],
        "plan_version": 1,
        "plan_hash": None,
        "approval": None,
        "hotel_bookings": [],

        # Destination exploration
        "destination_exploration": DestinationExplorationState(),
        "destination_user_action": None,
        "destination_feasibility": None,
        "custom_destination": None,
        "processed_destination_action_ids": [],
    }

    return state