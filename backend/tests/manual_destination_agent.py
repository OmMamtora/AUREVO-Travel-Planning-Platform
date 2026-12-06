import time

from uuid import uuid4

from app.core.config import settings
from app.schemas.destination import DestinationUserAction
from app.workflows.state import initialize_travel_state
from app.workflows.destination_actions import process_destination_action
from app.agents.supervisor import supervisor_agent
from app.agents.destination_agent import destination_agent


def display_recommendations(state):
    """Display the current destination recommendation batch."""

    recommendations = state["destination_recommendations"]

    print("\nDESTINATION RECOMMENDATIONS")
    print("=" * 60)

    for index, item in enumerate(recommendations.recommendations, start=1):
        print(f"\n{index}. {item.destination}, {item.country}")
        print(f"Trip type: {item.trip_type}")
        print(f"Estimated cost: INR {item.estimated_budget_inr:,.2f}")
        print(f"Reason: {item.reason}")

    exploration = state["destination_exploration"]

    print("\nExploration status:", exploration.status)
    print("Generation count:", exploration.generation_count)
    print("Total attempts:", exploration.total_generation_attempts)
    print("Unique destinations:", exploration.total_unique_destinations)


def main():
    budget = input("Enter total budget in INR: ")
    duration = int(input("Enter number of travel days: "))

    state = initialize_travel_state(
        budget=budget,
        duration_days=duration,
        trip_id=uuid4(),
        user_id=uuid4(),
    )

    while True:
        state.update(supervisor_agent(state))

        decision = state["supervisor_decision"]

        if decision.action != "execute_agent" or decision.next_agent != "destination":
            print("Unexpected workflow decision:", decision)
            break

        state.update(destination_agent(state))

        state.update(supervisor_agent(state))

        display_recommendations(state)

        print("\n1. Explore More Destinations")
        print("2. Exit Planning")

        choice = input("Enter your choice: ")

        while choice not in ("1", "2"):
            choice = input("Please enter 1 or 2: ")

        exploration = state["destination_exploration"]

        if choice == "1" and exploration.status == "limit_reached":
            print("Generation limit reached.")
            choice = "2"

        request = state["workflow"].pending_user_input

        state["destination_user_action"] = DestinationUserAction(
            action_id=uuid4(),
            request_id=request.request_id,
            input_revision=exploration.input_revision,
            action="explore_more" if choice == "1" else "exit_planning",
        )

        state.update(supervisor_agent(state))

        if state["supervisor_decision"].action != "process_destination_action":
            raise RuntimeError("Unexpected destination action route.")

        state.update(process_destination_action(state))

        if choice == "2":
            print("Planning cancelled.")
            break

        time.sleep(settings.DESTINATION_GENERATION_COOLDOWN_SECONDS)


if __name__ == "__main__":
    main()