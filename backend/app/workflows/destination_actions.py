from datetime import datetime, timezone

from app.schemas.destination import (
    DestinationExplorationState,
    DestinationIdentity,
)
from app.schemas.planning import TravelDetails
from app.workflows.state import TravelState, TravelStateUpdate
from app.agents.supervisor import update_workflow_metadata


class DestinationActionError(ValueError):
    """Represent an invalid destination exploration action."""


def update_exploration(exploration: DestinationExplorationState, **changes) -> DestinationExplorationState:
    """Create a validated exploration state update."""

    data = exploration.model_dump(round_trip=True)
    data.update(changes)

    return DestinationExplorationState.model_validate(data)


def invalidate_downstream_state(state: TravelState) -> TravelStateUpdate:
    """Invalidate planning outputs that depend on the selected destination."""

    return {
        "selected_destination": None,
        "custom_destination": None,
        "destination_feasibility": None,
        "travel_details": TravelDetails(),
        "transport_recommendations": None,
        "selected_transport": [],
        "accommodation_recommendations": None,
        "selected_accommodation": [],
        "research": None,
        "budget_allocation": None,
        "itinerary": None,
        "plan_hash": None,
        "approval": None,
        "plan_version": state.get("plan_version", 1) + 1,
    }


def process_destination_action(state: TravelState) -> TravelStateUpdate:
    """Validate and process a destination exploration decision."""

    workflow = state["workflow"]
    action = state.get("destination_user_action")
    exploration = state["destination_exploration"]

    if action is None:
        raise DestinationActionError("No destination action was supplied.")

    processed_ids = state.get("processed_destination_action_ids", [])

    if action.action_id in processed_ids:
        raise DestinationActionError("This action has already been processed.")

    if workflow.status != "waiting_for_user":
        raise DestinationActionError("The workflow is not waiting for user input.")

    if workflow.current_stage != "destination_selection":
        raise DestinationActionError("Invalid workflow stage for destination exploration.")

    request = workflow.pending_user_input

    if request is None or request.request_id != action.request_id:
        raise DestinationActionError("The user input request is outdated.")

    if action.input_revision != exploration.input_revision:
        raise DestinationActionError("The planning input revision is outdated.")

    if state.get("hotel_bookings"):
        raise DestinationActionError("Existing bookings require a dedicated management workflow.")

    now = max(datetime.now(timezone.utc), workflow.updated_at)

    update: TravelStateUpdate = {
        "destination_user_action": None,
        "processed_destination_action_ids": [
            *processed_ids,
            action.action_id,
        ],
    }

    if action.action == "exit_planning":
        update["destination_exploration"] = update_exploration(
            exploration,
            status="cancelled",
        )

        update["workflow"] = update_workflow_metadata(
            workflow,
            status="cancelled",
            pending_user_input=None,
            updated_at=now,
            completed_at=now,
            message="Travel planning cancelled by the user.",
        )

        return update

    if action.action == "select_destination":
        selected = None

        for batch in exploration.active_history:
            for recommendation in batch.recommendations:
                identity = DestinationIdentity.from_recommendation(recommendation)

                if identity.identity_key == action.selected_destination.identity_key:
                    selected = recommendation
                    break

            if selected is not None:
                break

        if selected is None:
            raise DestinationActionError("The destination is not in the current recommendation history.")

        update.update(invalidate_downstream_state(state))
        update["selected_destination"] = selected

        exploration = update_exploration(
            exploration,
            status="selected",
        )

    elif action.action == "select_custom_destination":
        update.update(invalidate_downstream_state(state))

        update["custom_destination"] = action.custom_destination

        exploration = update_exploration(
            exploration,
            status="selected",
        )

    elif action.action == "explore_more":
        update.update(invalidate_downstream_state(state))

        update["destination_recommendations"] = None

        exploration = update_exploration(
            exploration,
            status="pending",
        )

    elif action.action == "refine_preferences":
        update.update(invalidate_downstream_state(state))

        update["destination_recommendations"] = None

        exploration = update_exploration(
            exploration,
            preferences=action.preferences,
            status="pending",
        )

    elif action.action == "edit_trip_details":
        new_input = action.updated_planning_input

        if new_input == state["planning_input"]:
            raise DestinationActionError("Budget or duration must change.")

        update.update(invalidate_downstream_state(state))

        update["planning_input"] = new_input
        update["destination_recommendations"] = None

        exploration = update_exploration(
            exploration,
            input_revision=exploration.input_revision + 1,
            generation_count=0,
            generation_attempts=0,
            status="pending",
        )

    update["destination_exploration"] = exploration

    update["workflow"] = update_workflow_metadata(
        workflow,
        status="running",
        pending_user_input=None,
        active_error=None,
        completed_at=None,
        completed_stages=["initialization"],
        updated_at=now,
        message="Destination exploration decision processed.",
    )

    return update