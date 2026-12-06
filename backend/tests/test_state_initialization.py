import unittest

from decimal import Decimal
from uuid import UUID, uuid4

from pydantic import ValidationError

from app.schemas.planning import TravelPlanningInput, TravelDetails
from app.schemas.workflow import WorkflowMetadata
from app.workflows.state import DEFAULT_PLANNING_STAGES, initialize_travel_state


class TestStateInitialization(unittest.TestCase):

    def setUp(self) -> None:
        """Prepare identifiers for an artificial travel planning workflow."""

        self.trip_id = uuid4()
        self.user_id = uuid4()

    def create_state(self):
        """Create a sample initialized travel state."""

        return initialize_travel_state(
            budget=150000,
            duration_days=10,
            trip_id=self.trip_id,
            user_id=self.user_id,
        )

    def test_valid_initialization(self) -> None:
        """Verify that a valid travel state is initialized."""

        state = self.create_state()

        self.assertIsInstance(state, dict)
        self.assertIsInstance(state["planning_input"], TravelPlanningInput)
        self.assertIsInstance(state["travel_details"], TravelDetails)
        self.assertIsInstance(state["workflow"], WorkflowMetadata)

    def test_budget_validation(self) -> None:
        """Verify that budget is stored as a Decimal."""

        state = self.create_state()

        self.assertEqual(state["planning_input"].budget, Decimal("150000"))
        self.assertIsInstance(state["planning_input"].budget, Decimal)

    def test_duration_validation(self) -> None:
        """Verify that the requested travel duration is preserved."""

        state = self.create_state()

        self.assertEqual(state["planning_input"].duration_days, 10)

    def test_negative_budget(self) -> None:
        """Verify that negative budgets are rejected."""

        with self.assertRaises(ValidationError):
            initialize_travel_state(-50000, 10, self.trip_id, self.user_id)

    def test_zero_budget(self) -> None:
        """Verify that zero budgets are rejected."""

        with self.assertRaises(ValidationError):
            initialize_travel_state(0, 10, self.trip_id, self.user_id)

    def test_zero_duration(self) -> None:
        """Verify that zero travel duration is rejected."""

        with self.assertRaises(ValidationError):
            initialize_travel_state(150000, 0, self.trip_id, self.user_id)

    def test_negative_duration(self) -> None:
        """Verify that negative travel duration is rejected."""

        with self.assertRaises(ValidationError):
            initialize_travel_state(150000, -5, self.trip_id, self.user_id)

    def test_invalid_trip_id(self) -> None:
        """Verify that invalid trip identifiers are rejected."""

        with self.assertRaises(TypeError):
            initialize_travel_state(150000, 10, "invalid", self.user_id)

    def test_invalid_user_id(self) -> None:
        """Verify that invalid user identifiers are rejected."""

        with self.assertRaises(TypeError):
            initialize_travel_state(150000, 10, self.trip_id, "invalid")

    def test_workflow_identifier(self) -> None:
        """Verify that a workflow receives a UUID."""

        state = self.create_state()

        self.assertIsInstance(state["workflow"].workflow_id, UUID)

    def test_unique_workflow_identifiers(self) -> None:
        """Verify that separate workflows receive different identifiers."""

        first_state = self.create_state()
        second_state = self.create_state()

        self.assertNotEqual(
            first_state["workflow"].workflow_id,
            second_state["workflow"].workflow_id,
        )

    def test_trip_identifier(self) -> None:
        """Verify that the existing trip identifier is preserved."""

        state = self.create_state()

        self.assertEqual(state["workflow"].trip_id, self.trip_id)

    def test_user_identifier(self) -> None:
        """Verify that the authenticated user identifier is preserved."""

        state = self.create_state()

        self.assertEqual(state["workflow"].user_id, self.user_id)

    def test_initial_workflow_status(self) -> None:
        """Verify that new workflows have pending status."""

        state = self.create_state()

        self.assertEqual(state["workflow"].status, "pending")

    def test_initial_workflow_stage(self) -> None:
        """Verify that workflows start at initialization."""

        state = self.create_state()

        self.assertEqual(state["workflow"].current_stage, "initialization")

    def test_initial_progress(self) -> None:
        """Verify that new workflows have zero execution progress."""

        state = self.create_state()

        self.assertEqual(state["workflow"].progress_percentage, 0.0)

    def test_planned_stages(self) -> None:
        """Verify that the default planning stages are initialized."""

        state = self.create_state()

        self.assertEqual( state["workflow"].planned_stages,list(DEFAULT_PLANNING_STAGES),)
        
    def test_no_booking_stages_initially(self) -> None:
        """Verify that booking is not automatically included."""

        state = self.create_state()

        self.assertNotIn("hotel_booking", state["workflow"].planned_stages)
        self.assertNotIn("booking_confirmation", state["workflow"].planned_stages)

    def test_empty_travel_details(self) -> None:
        """Verify that additional user information is not assumed."""

        state = self.create_state()

        details = state["travel_details"]

        self.assertIsNone(details.departure_city)
        self.assertIsNone(details.departure_country_code)
        self.assertIsNone(details.start_date)
        self.assertIsNone(details.end_date)
        self.assertIsNone(details.travellers)

    def test_empty_messages(self) -> None:
        """Verify that message history starts empty."""

        state = self.create_state()

        self.assertEqual(state["messages"], [])

    def test_empty_selections(self) -> None:
        """Verify that travel options are not automatically selected."""

        state = self.create_state()

        self.assertIsNone(state["selected_destination"])
        self.assertEqual(state["selected_transport"], [])
        self.assertEqual(state["selected_accommodation"], [])

    def test_initial_plan_version(self) -> None:
        """Verify that the initial plan version is one."""

        state = self.create_state()

        self.assertEqual(state["plan_version"], 1)
        self.assertIsNone(state["plan_hash"])

    def test_no_initial_approval(self) -> None:
        """Verify that the user has not automatically approved the plan."""

        state = self.create_state()

        self.assertIsNone(state["approval"])

    def test_no_initial_bookings(self) -> None:
        """Verify that no bookings exist initially."""

        state = self.create_state()

        self.assertEqual(state["hotel_bookings"], [])

    def test_uninitialized_agent_outputs(self) -> None:
        """Verify that agent outputs are absent before execution."""

        state = self.create_state()

        output_fields = [
            "destination_recommendations",
            "transport_recommendations",
            "accommodation_recommendations",
            "research",
            "budget_allocation",
            "itinerary",
        ]

        for field in output_fields:
            with self.subTest(field=field):
                self.assertNotIn(field, state)

    def test_timezone_aware_timestamps(self) -> None:
        """Verify that workflow timestamps contain timezone information."""

        state = self.create_state()

        workflow = state["workflow"]

        self.assertIsNotNone(workflow.created_at.utcoffset())
        self.assertIsNotNone(workflow.updated_at.utcoffset())
        self.assertEqual(workflow.created_at, workflow.updated_at)

    def test_independent_state_collections(self) -> None:
        """Verify that separate workflows do not share mutable collections."""

        first_state = self.create_state()
        second_state = self.create_state()

        self.assertIsNot(first_state["messages"], second_state["messages"])
        self.assertIsNot(first_state["hotel_bookings"], second_state["hotel_bookings"])
        self.assertIsNot(first_state["selected_transport"], second_state["selected_transport"])
        self.assertIsNot(first_state["selected_accommodation"], second_state["selected_accommodation"])
        self.assertIsNot(
            first_state["workflow"].planned_stages,
            second_state["workflow"].planned_stages,
        )

    def test_no_initial_execution_information(self) -> None:
        """Verify that no agent has executed during initialization."""

        state = self.create_state()

        workflow = state["workflow"]

        self.assertEqual(workflow.agent_executions, [])
        self.assertEqual(workflow.completed_stages, [])
        self.assertEqual(workflow.errors, [])
        self.assertIsNone(workflow.active_error)
        self.assertIsNone(workflow.pending_user_input)
        self.assertIsNone(workflow.started_at)
        self.assertIsNone(workflow.completed_at)


if __name__ == "__main__":
    unittest.main(verbosity=2)