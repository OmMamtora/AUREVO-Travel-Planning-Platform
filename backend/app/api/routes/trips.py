import logging
from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import TypeAdapter
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.api.dependencies.auth import get_current_user

from app.models.user import User
from app.models.trip import Trip

from app.schemas.trip import TripCreate, TripResponse, TravelDetailsSubmission

from app.integrations.location.geonames import InvalidLocationError, LocationServiceError, validate_city_country
from app.schemas.planning import TravelDetails
from app.schemas.destination import DestinationRecommendations,DestinationUserAction
from app.schemas.workflow import UserInputRequest

from app.agents.destination_agent import destination_agent
from app.agents.destination_feasibility import assess_destination_feasibility
from app.agents.supervisor import (
    update_workflow_metadata, normalize_travel_details,
    get_missing_travel_details, supervisor_agent, validate_destination_selection,
    has_current_destination_feasibility,
)

from app.workflows.state import TravelState,initialize_travel_state

from app.workflows.destination_actions import DestinationActionError,process_destination_action




router = APIRouter( prefix="/trips",tags=["Trips"])

state_adapter = TypeAdapter(TravelState)
logger = logging.getLogger(__name__)


# Retrieve an authenticated user's trip
def get_owned_trip(trip_id: UUID,user_id: UUID,db: Session,lock: bool = False,) -> Trip:

    query = db.query(Trip).filter(Trip.id == trip_id,Trip.user_id == user_id,)

    if lock:
        query = query.with_for_update()

    trip = query.first()

    if trip is None:
        raise HTTPException(status_code=404,detail="Trip not found.",)
    return trip


# Load an existing workflow or initialize a new one
def load_travel_state(trip: Trip) -> TravelState:

    if trip.planning_state is not None:
        state = state_adapter.validate_python(trip.planning_state)

        if (state["workflow"].trip_id != trip.id or state["workflow"].user_id != trip.user_id):
            raise HTTPException(status_code=500,detail="Invalid saved planning state.",)

        return state

    if trip.budget is None or trip.budget <= 0:
        raise HTTPException(status_code=422,detail="A valid trip budget is required.",)

    return initialize_travel_state(budget=trip.budget,duration_days=trip.duration_days,trip_id=trip.id,user_id=trip.user_id,)


# Persist the existing workflow
def save_travel_state(trip: Trip,travel_state: TravelState,db: Session,) -> None:

    validated_state = state_adapter.validate_python(travel_state)

    trip.planning_state = state_adapter.dump_python(validated_state,mode="json",round_trip=True,)

    planning_input = validated_state["planning_input"]

    trip.budget = int(planning_input.budget)
    trip.duration_days = planning_input.duration_days

    selected = validated_state.get("selected_destination")

    custom = validated_state.get("custom_destination")

    if selected is not None:
        trip.destination = selected.destination
        trip.title = selected.destination

    elif custom is not None:
        trip.destination = custom.destination
        trip.title = custom.destination

    else:
        trip.destination = None
        trip.title = None

    workflow = validated_state["workflow"]

    if workflow.status == "cancelled":
        trip.status = "cancelled"

    elif selected is not None or custom is not None:
        trip.status = "planning"

    else:
        trip.status = "pending"

    db.commit()


# Pause the workflow for destination selection
def wait_for_destination_action(travel_state: TravelState,) -> None:

    workflow = travel_state["workflow"]

    now = max(datetime.now(timezone.utc),workflow.updated_at,)

    request = UserInputRequest(
        request_id=uuid4(),
        stage="destination_selection",
        required_fields=["destination_action"],
        message="Choose a destination or explore more.",
        reason="A destination decision is required.",
        requested_at=now,
    )

    completed_stages = ["initialization"]

    recommendations = travel_state.get("destination_recommendations")

    if (recommendations is not None and recommendations.recommendations):
        completed_stages.append("destination_recommendation")

    travel_state["workflow"] = update_workflow_metadata(
        workflow,
        status="waiting_for_user",
        current_stage="destination_selection",
        started_at=workflow.started_at or now,
        updated_at=now,
        completed_at=None,
        active_error=None,
        pending_user_input=request,
        completed_stages=completed_stages,
        message="Waiting for destination selection.",
    )


# Pause the workflow for confirmed travel details
def wait_for_travel_details(travel_state: TravelState,) -> None:

    workflow = travel_state["workflow"]

    now = max( datetime.now(timezone.utc), workflow.updated_at,)

    request = UserInputRequest(
        request_id=uuid4(),
        stage="travel_details",
        required_fields=[
            "departure_city",
            "departure_country_code",
            "start_date",
            "travellers",
        ],
        message="Provide your travel details.",
        reason=(
            "Confirmed travel details are required "
            "for destination feasibility."
        ),
        requested_at=now,
    )

    completed_stages = [
        "initialization",
    ]

    if travel_state.get("selected_destination") is not None:
        completed_stages.append(
            "destination_recommendation"
        )

    completed_stages.append(
        "destination_selection"
    )

    travel_state["workflow"] = update_workflow_metadata(
        workflow,
        status="waiting_for_user",
        current_stage="travel_details",
        started_at=workflow.started_at or now,
        updated_at=now,
        completed_at=None,
        active_error=None,
        pending_user_input=request,
        completed_stages=completed_stages,
        message="Waiting for confirmed travel details.",
    )


# Prepare the destination API response
def build_destination_response(trip_id: UUID,travel_state: TravelState,) -> dict:

    recommendations = travel_state.get("destination_recommendations")

    exploration = travel_state["destination_exploration"]

    workflow = travel_state["workflow"]

    selected = travel_state.get("selected_destination")

    custom = travel_state.get("custom_destination")

    request = workflow.pending_user_input
    assessment = travel_state.get("destination_feasibility")
    decision = travel_state.get("supervisor_decision")

    return {
        "travel_details": travel_state["travel_details"].model_dump(mode="json"),
        "destination_feasibility": assessment.model_dump(mode="json") if assessment is not None else None,
        "supervisor_decision": decision.model_dump(mode="json") if decision is not None else None,
        "trip_id": str(trip_id),

        "recommendations": (
            recommendations.model_dump(
                mode="json"
            )["recommendations"]
            if recommendations is not None
            else []
        ),

        "selected_destination": (
            selected.model_dump(mode="json")
            if selected is not None
            else None
        ),

        "custom_destination": (
            custom.model_dump(mode="json")
            if custom is not None
            else None
        ),

        "exploration": exploration.model_dump(
            mode="json"
        ),

        "request_id": (
            str(request.request_id)
            if request is not None
            else None
        ),

        "input_revision": exploration.input_revision,

        "workflow_status": workflow.status,

        "current_stage": workflow.current_stage,

        "message": workflow.message,

        "pending_user_input": (
            request.model_dump(mode="json")
            if request is not None
            else None
        ),
    }


# Execute the existing Destination Agent
def run_destination_generation(travel_state: TravelState,) -> bool:

    previous_count = travel_state["destination_exploration"].generation_count

    result = destination_agent(travel_state)

    travel_state.update(result)

    exploration = travel_state["destination_exploration"]

    wait_for_destination_action(travel_state)

    return exploration.generation_count > previous_count


# Create a new trip
@router.post("/",response_model=TripResponse,status_code=status.HTTP_201_CREATED,)
def create_trip(trip_data: TripCreate,db: Session = Depends(get_db),current_user: User = Depends(get_current_user),):

    trip = Trip(
        user_id=current_user.id,
        title=None,
        destination=None,
        budget=trip_data.budget,
        duration_days=trip_data.duration_days,
        status="pending",
    )

    db.add(trip)
    db.commit()
    db.refresh(trip)

    return trip


# Retrieve authenticated user's trips
@router.get("/",response_model=list[TripResponse],)
def get_trips(db: Session = Depends(get_db),current_user: User = Depends(get_current_user),):

    trips = db.query(Trip).filter(Trip.user_id == current_user.id).all()
    summaries = []
    for trip in trips:
        summary = TripResponse.model_validate(trip)
        if trip.planning_state is not None:
            state = load_travel_state(trip)
            destination = state.get("selected_destination") or state.get("custom_destination")
            assessment = state.get("destination_feasibility")
            summary = summary.model_copy(update={
                "travel_details": state["travel_details"],
                "destination_country_code": getattr(destination, "country_code", None),
                "destination_country": getattr(destination, "country", None),
                "destination_state": getattr(destination, "state", None),
                "current_stage": state["workflow"].current_stage,
                "feasibility_status": assessment.status if assessment is not None else None,
            })
        summaries.append(summary)
    return summaries


# Generate and persist initial recommendations
@router.post("/{trip_id}/destinations",)
def generate_destinations(trip_id: UUID,db: Session = Depends(get_db),current_user: User = Depends(get_current_user),):

    trip = get_owned_trip(trip_id,current_user.id,db,lock=True,)
    travel_state = load_travel_state(trip)

    exploration = travel_state["destination_exploration"]

    # Return existing recommendations instead of
    # generating another initial batch.
    if (exploration.generation_count > 0 or travel_state["workflow"].status == "cancelled" or travel_state.get("selected_destination") is not None or travel_state.get("custom_destination") is not None):
        response = build_destination_response(trip_id,travel_state,)
        db.rollback()
        return response

    generated = run_destination_generation(travel_state)

    response = build_destination_response(trip_id,travel_state,)

    save_travel_state(trip,travel_state,db,)

    if not generated:
        raise HTTPException(
            status_code=503,
            detail=(
                "Unable to generate destinations at "
                "the moment. Please try again."
            ),
        )
    return response


# Retrieve saved recommendations
@router.get("/{trip_id}/destinations",)
def get_destinations(trip_id: UUID,db: Session = Depends(get_db),current_user: User = Depends(get_current_user),):

    trip = get_owned_trip(trip_id,current_user.id,db,)

    if trip.planning_state is None:
        raise HTTPException(
            status_code=404,
            detail="No saved destination planning state.",
        )

    travel_state = load_travel_state(trip)

    return build_destination_response(trip_id,travel_state,)


# Process existing destination exploration actions
@router.post("/{trip_id}/destinations/actions",)
def handle_destination_action(trip_id: UUID,action: DestinationUserAction,db: Session = Depends(get_db),current_user: User = Depends(get_current_user),):

    trip = get_owned_trip(trip_id,current_user.id,db,lock=True,)

    if trip.planning_state is None:
        raise HTTPException(
            status_code=409,
            detail="Generate destinations first.",
        )

    travel_state = load_travel_state(trip)

    # Preserve the integer budget and duration
    # constraints of the existing Trip model.
    if action.action == "edit_trip_details":

        new_input = action.updated_planning_input

        TripCreate(budget=new_input.budget,duration_days=new_input.duration_days,)
    travel_state["destination_user_action"] = action

    try:

        result = process_destination_action(travel_state)
        travel_state.update(result)

    except DestinationActionError as exc:

        db.rollback()

        raise HTTPException(status_code=409,detail=str(exc),) from exc

    if action.action in ("explore_more","refine_preferences","edit_trip_details",):

        run_destination_generation(travel_state)

    elif action.action in ("select_destination","select_custom_destination",):

        wait_for_travel_details(travel_state)

    response = build_destination_response(trip_id,travel_state,)

    save_travel_state(trip,travel_state,db,)

    return response

# Submit confirmed details and execute preliminary feasibility.
@router.post("/{trip_id}/travel-details")
def submit_travel_details(
    trip_id: UUID,
    submission: TravelDetailsSubmission,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    trip = get_owned_trip(trip_id, current_user.id, db, lock=True)
    try:
        if trip.planning_state is None:
            raise HTTPException(status_code=409, detail="Select a destination first.")
        state = load_travel_state(trip)
        workflow = state["workflow"]
        request = workflow.pending_user_input
        if (workflow.status != "waiting_for_user"
            or workflow.current_stage != "travel_details"
            or request is None or request.stage != "travel_details"
            or request.request_id != submission.request_id
            or state["destination_exploration"].input_revision != submission.input_revision):
            raise HTTPException(status_code=409, detail="Travel details request is outdated or already processed.")
        if state.get("hotel_bookings"):
            raise HTTPException(status_code=409, detail="Existing bookings require a dedicated management workflow.")
        try:
            validate_destination_selection(state)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

                # Independently verify the selected departure location.
        try:
            verified_location = validate_city_country(
                geoname_id=submission.departure_geoname_id,
                city=submission.departure_city,
                country_code=submission.departure_country_code,
            )

        except InvalidLocationError as exc:
            raise HTTPException(
                status_code=422,
                detail=str(exc),
            ) from exc

        except LocationServiceError as exc:
            logger.warning(
                "Departure location verification unavailable: %s",
                type(exc).__name__,
            )

            raise HTTPException(
                status_code=503,
                detail=(
                    "Unable to verify your departure location. "
                    "Please try again."
                ),
            ) from exc

        # Store verified geographical values instead of
        # trusting the submitted city and country.
        try:
            travel_details_data = submission.model_dump(exclude={ "request_id", "input_revision",})
            travel_details_data["departure_geoname_id"] = (verified_location.geoname_id)

            travel_details_data["departure_city"] = (verified_location.city)
            travel_details_data["departure_country_code"] = (verified_location.country_code)
            state["travel_details"] = TravelDetails.model_validate(travel_details_data)
            state["travel_details"] = normalize_travel_details(state)

            if get_missing_travel_details(state):
                raise ValueError(
                    "Provide a departure or return date "
                    "and all required travel details."
                )

        except (ValueError, OverflowError) as exc:
            raise HTTPException( status_code=422,detail=str(exc),) from exc

        # Consume the pending request before invoking the supervisor.
        state["workflow"] = update_workflow_metadata(
            workflow, status="running", pending_user_input=None,
            updated_at=max(datetime.now(timezone.utc), workflow.updated_at),
        )
        # Force reassessment; supervisor owns dependent output invalidation.
        state["destination_feasibility"] = None
        state.update(supervisor_agent(state))
        decision = state["supervisor_decision"]
        if decision.action != "assess_destination_feasibility":
            raise HTTPException(status_code=409, detail="Travel details could not advance to feasibility.")
        try:
            update = assess_destination_feasibility(state)
            candidate = {**state, **update}
            if not has_current_destination_feasibility(candidate):
                raise ValueError("Assessment does not match the current trip.")
            if candidate["destination_feasibility"].status == "preliminarily_feasible" and candidate.get("selected_destination") is None:
                raise ValueError("Feasible destination was not resolved.")
        except Exception as exc:
            logger.warning("Destination feasibility unavailable: %s", type(exc).__name__)
            # Roll back the transaction so the original request can be retried.
            raise HTTPException(status_code=503, detail="Destination assessment unavailable. Please retry your travel details.") from exc
        state.update(update)
        state.update(supervisor_agent(state))
        decision = state["supervisor_decision"]
        feasible = state["destination_feasibility"].status == "preliminarily_feasible"
        if feasible:
            valid_next = decision.action == "execute_agent" and decision.next_agent == "transport"
        else:
            valid_next = decision.action == "request_user_input" and decision.next_stage == "destination_feasibility"
        if not valid_next:
            raise HTTPException(status_code=500, detail="Unexpected feasibility routing decision.")
        response = build_destination_response(trip_id, state)
        save_travel_state(trip, state, db)
        return response
    except Exception:
        db.rollback()
        raise
