import unittest

from decimal import Decimal
from typing import get_type_hints
from uuid import uuid4

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from app.workflows.checkpoints import travel_checkpoint_serializer
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages

from app.schemas.planning import TravelPlanningInput, TravelDetails
from app.schemas.destination import DestinationRecommendation, DestinationRecommendations
from app.schemas.research import TravelResearch
from app.schemas.workflow import WorkflowMetadata
from app.workflows.state import TravelState, TravelStateUpdate, initialize_travel_state


def mock_destination_agent(state: TravelState) -> TravelStateUpdate:
    """Generate artificial destination recommendations for testing."""

    recommendation = DestinationRecommendation(
        destination="Goa",
        country="India",
        country_code="IN",
        state="Goa",
        trip_type="domestic",
        duration_days=state["planning_input"].duration_days,
        estimated_budget_inr=float(state["planning_input"].budget * Decimal("0.8")),
        local_currency="INR",
        visa_required=None,
        passport_required=None,
        highlights=["Beaches", "Local cuisine", "Cultural experiences"],
        reason="Artificial destination recommendation for workflow testing.",
    )

    return {
        "destination_recommendations": DestinationRecommendations(
            recommendations=[recommendation],
        ),
        "messages": [
            AIMessage(
                content="Destination recommendations generated.",
                id="destination-message",
            ),
        ],
    }


def mock_destination_selection(state: TravelState) -> TravelStateUpdate:
    """Simulate a user's destination selection for testing."""

    recommendations = state["destination_recommendations"].recommendations

    if not recommendations:
        raise ValueError("No destination recommendations available.")

    return {
        "selected_destination": recommendations[0],
        "messages": [
            HumanMessage(
                content=f"I select {recommendations[0].destination}.",
                id="selection-message",
            ),
        ],
    }


def mock_research_agent(state: TravelState) -> TravelStateUpdate:
    """Generate artificial research using the selected destination."""

    destination = state.get("selected_destination")

    if destination is None:
        raise ValueError("A destination must be selected before research.")

    research = TravelResearch(
        destination=destination.destination,
        country=destination.country,
        country_code=destination.country_code,
        status="partial",
        assumptions=["Artificial research generated for testing."],
        missing_information=["Verified external research"],
    )

    return {
        "research": research,
        "messages": [
            AIMessage(
                content=f"Research prepared for {destination.destination}.",
                id="research-message",
            ),
        ],
    }


def build_test_graph(checkpointer=None):
    """Build a temporary LangGraph workflow for state testing."""

    graph = StateGraph(TravelState)

    graph.add_node("destination", mock_destination_agent)
    graph.add_node("selection", mock_destination_selection)
    graph.add_node("research", mock_research_agent)

    graph.add_edge(START, "destination")
    graph.add_edge("destination", "selection")
    graph.add_edge("selection", "research")
    graph.add_edge("research", END)

    return graph.compile(checkpointer=checkpointer)


class TestTravelState(unittest.TestCase):

    def setUp(self) -> None:
        """Prepare an independent travel state for each test."""

        self.trip_id = uuid4()
        self.user_id = uuid4()

        self.state = initialize_travel_state(
            budget=150000,
            duration_days=10,
            trip_id=self.trip_id,
            user_id=self.user_id,
        )

    def test_required_state_fields(self) -> None:
        """Verify that the core state fields are required."""

        expected_fields = {
            "planning_input",
            "travel_details",
            "workflow",
            "messages",
        }

        self.assertEqual(
            set(TravelState.__required_keys__),
            expected_fields,
        )

    def test_optional_state_fields(self) -> None:
        """Verify that generated agent outputs are optional."""

        expected_fields = {
            "destination_recommendations",
            "selected_destination",
            "transport_recommendations",
            "selected_transport",
            "accommodation_recommendations",
            "selected_accommodation",
            "research",
            "budget_allocation",
            "itinerary",
            "plan_version",
            "plan_hash",
            "approval",
            "hotel_bookings",
            "supervisor_decision",
            "processed_destination_action_ids",
            "custom_destination",
            "destination_user_action",
            "destination_feasibility",
            "destination_exploration",
        }

        self.assertEqual(
            set(TravelState.__optional_keys__),
            expected_fields,
        )

    def test_partial_update_fields(self) -> None:
        """Verify that partial state updates have no mandatory keys."""

        self.assertEqual(
            TravelStateUpdate.__required_keys__,
            frozenset(),
        )

    def test_state_update_field_consistency(self) -> None:
        """Verify that both state definitions contain the same fields."""

        state_fields = set(get_type_hints(TravelState))
        update_fields = set(get_type_hints(TravelStateUpdate))

        self.assertEqual(state_fields, update_fields)

    def test_graph_compilation(self) -> None:
        """Verify that TravelState supports LangGraph compilation."""

        graph = build_test_graph()

        self.assertIsNotNone(graph)

    def test_graph_execution(self) -> None:
        """Verify that the complete test workflow executes."""

        graph = build_test_graph()

        result = graph.invoke(self.state)

        self.assertIn("destination_recommendations", result)
        self.assertIn("selected_destination", result)
        self.assertIn("research", result)

    def test_destination_agent_partial_update(self) -> None:
        """Verify that the destination agent returns only owned fields."""

        update = mock_destination_agent(self.state)

        self.assertEqual(
            set(update.keys()),
            {"destination_recommendations", "messages"},
        )

    def test_planning_input_preservation(self) -> None:
        """Verify that original budget and duration remain unchanged."""

        graph = build_test_graph()

        result = graph.invoke(self.state)

        self.assertEqual(result["planning_input"].budget, Decimal("150000"))
        self.assertEqual(result["planning_input"].duration_days, 10)

    def test_travel_details_preservation(self) -> None:
        """Verify that unrelated travel details remain unchanged."""

        graph = build_test_graph()

        result = graph.invoke(self.state)

        self.assertEqual(
            result["travel_details"],
            self.state["travel_details"],
        )

    def test_workflow_metadata_preservation(self) -> None:
        """Verify that agents do not overwrite workflow identifiers."""

        graph = build_test_graph()

        result = graph.invoke(self.state)

        self.assertEqual(result["workflow"].workflow_id, self.state["workflow"].workflow_id)
        self.assertEqual(result["workflow"].trip_id, self.trip_id)
        self.assertEqual(result["workflow"].user_id, self.user_id)

    def test_structured_output_preservation(self) -> None:
        """Verify that structured outputs remain Pydantic models."""

        graph = build_test_graph()

        result = graph.invoke(self.state)

        self.assertIsInstance(result["planning_input"], TravelPlanningInput)
        self.assertIsInstance(result["travel_details"], TravelDetails)
        self.assertIsInstance(result["workflow"], WorkflowMetadata)
        self.assertIsInstance(result["destination_recommendations"], DestinationRecommendations)
        self.assertIsInstance(result["selected_destination"], DestinationRecommendation)
        self.assertIsInstance(result["research"], TravelResearch)

    def test_agent_communication(self) -> None:
        """Verify that subsequent nodes receive previous node outputs."""

        graph = build_test_graph()

        result = graph.invoke(self.state)

        destination = result["selected_destination"]
        research = result["research"]

        self.assertEqual(destination.destination, research.destination)
        self.assertEqual(destination.country_code, research.country_code)

    def test_destination_budget_constraint(self) -> None:
        """Verify the artificial recommendation respects the test budget."""

        graph = build_test_graph()

        result = graph.invoke(self.state)

        recommendation = result["selected_destination"]

        self.assertLessEqual(
            Decimal(str(recommendation.estimated_budget_inr)),
            result["planning_input"].budget,
        )

    def test_destination_duration_constraint(self) -> None:
        """Verify the artificial recommendation preserves trip duration."""

        graph = build_test_graph()

        result = graph.invoke(self.state)

        self.assertEqual(
            result["selected_destination"].duration_days,
            result["planning_input"].duration_days,
        )

    def test_message_history(self) -> None:
        """Verify that messages from all nodes are preserved."""

        self.state["messages"] = [
            HumanMessage(content="Plan my trip.", id="initial-message"),
        ]

        graph = build_test_graph()

        result = graph.invoke(self.state)

        message_ids = [message.id for message in result["messages"]]

        self.assertEqual(
            message_ids,
            [
                "initial-message",
                "destination-message",
                "selection-message",
                "research-message",
            ],
        )

    def test_message_reducer_append(self) -> None:
        """Verify that new messages are appended."""

        existing = [
            HumanMessage(content="Plan my trip.", id="message-1"),
        ]

        incoming = [
            AIMessage(content="Planning started.", id="message-2"),
        ]

        messages = add_messages(existing, incoming)

        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[0].id, "message-1")
        self.assertEqual(messages[1].id, "message-2")

    def test_message_reducer_replacement(self) -> None:
        """Verify that matching message IDs replace existing messages."""

        existing = [
            AIMessage(content="Old response.", id="message-1"),
        ]

        incoming = [
            AIMessage(content="Updated response.", id="message-1"),
        ]

        messages = add_messages(existing, incoming)

        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0].content, "Updated response.")

    def test_graph_message_replacement(self) -> None:
        """Verify that the compiled graph applies the message reducer."""

        self.state["messages"] = [
            AIMessage(content="Old destination response.", id="destination-message"),
        ]

        graph = build_test_graph()

        result = graph.invoke(self.state)

        destination_messages = [
            message for message in result["messages"]
            if message.id == "destination-message"
        ]

        self.assertEqual(len(destination_messages), 1)
        self.assertEqual(
            destination_messages[0].content,
            "Destination recommendations generated.",
        )

    def test_structured_field_replacement(self) -> None:
        """Verify that structured fields are replaced rather than appended."""

        old_recommendation = DestinationRecommendation(
            destination="Old destination",
            country="India",
            country_code="IN",
            trip_type="domestic",
            duration_days=10,
            estimated_budget_inr=50000,
            local_currency="INR",
            highlights=["Artificial attraction"],
            reason="Artificial previous recommendation.",
        )

        self.state["destination_recommendations"] = DestinationRecommendations(
            recommendations=[old_recommendation],
        )

        graph = build_test_graph()

        result = graph.invoke(self.state)

        recommendations = result["destination_recommendations"].recommendations

        self.assertEqual(len(recommendations), 1)
        self.assertEqual(recommendations[0].destination, "Goa")

    def test_no_automatic_approval(self) -> None:
        """Verify that agent execution does not grant user approval."""

        graph = build_test_graph()

        result = graph.invoke(self.state)

        self.assertIsNone(result["approval"])
        self.assertIsNone(result["plan_hash"])

    def test_no_automatic_booking(self) -> None:
        """Verify that planning does not create hotel bookings."""

        graph = build_test_graph()

        result = graph.invoke(self.state)

        self.assertEqual(result["hotel_bookings"], [])

    def test_unexecuted_agent_outputs(self) -> None:
        """Verify that unexecuted agents do not produce populated results."""

        graph = build_test_graph()

        result = graph.invoke(self.state)

        fields = [
            "transport_recommendations",
            "accommodation_recommendations",
            "budget_allocation",
            "itinerary",
        ]

        for field in fields:
            with self.subTest(field=field):
                self.assertIsNone(result.get(field))

    def test_research_requires_destination(self) -> None:
        """Verify that research cannot proceed without a destination."""

        with self.assertRaises(ValueError):
            mock_research_agent(self.state)

    def test_in_memory_checkpoint(self) -> None:
        """Verify that LangGraph stores workflow checkpoints."""

        checkpointer = InMemorySaver(serde=travel_checkpoint_serializer())

        graph = build_test_graph(checkpointer)

        config = {
            "configurable": {
                "thread_id": str(self.state["workflow"].workflow_id),
            },
        }

        graph.invoke(self.state, config=config)

        snapshot = graph.get_state(config)

        self.assertIn("research", snapshot.values)
        self.assertEqual(
            snapshot.values["selected_destination"].destination,
            "Goa",
        )

    def test_checkpoint_structured_models(self) -> None:
        """Verify that checkpoint restoration preserves structured models."""

        graph = build_test_graph(InMemorySaver(serde=travel_checkpoint_serializer()))

        config = {
            "configurable": {
                "thread_id": str(self.state["workflow"].workflow_id),
            },
        }

        graph.invoke(self.state, config=config)

        snapshot = graph.get_state(config)

        self.assertIsInstance(snapshot.values["planning_input"], TravelPlanningInput)
        self.assertIsInstance(snapshot.values["workflow"], WorkflowMetadata)
        self.assertIsInstance(snapshot.values["research"], TravelResearch)

        self.assertEqual(
            snapshot.values["planning_input"].budget,
            Decimal("150000"),
        )

    def test_checkpoint_history(self) -> None:
        """Verify that intermediate workflow checkpoints are available."""

        graph = build_test_graph(InMemorySaver(serde=travel_checkpoint_serializer()))

        config = {
            "configurable": {
                "thread_id": str(self.state["workflow"].workflow_id),
            },
        }

        graph.invoke(self.state, config=config)

        history = list(graph.get_state_history(config))

        self.assertGreaterEqual(len(history), 3)

    def test_checkpoint_thread_isolation(self) -> None:
        """Verify that separate workflow threads remain independent."""

        graph = build_test_graph(InMemorySaver(serde=travel_checkpoint_serializer()))

        second_state = initialize_travel_state(
            budget=50000,
            duration_days=5,
            trip_id=uuid4(),
            user_id=uuid4(),
        )

        first_config = {
            "configurable": {
                "thread_id": str(self.state["workflow"].workflow_id),
            },
        }

        second_config = {
            "configurable": {
                "thread_id": str(second_state["workflow"].workflow_id),
            },
        }

        graph.invoke(self.state, config=first_config)
        graph.invoke(second_state, config=second_config)

        first_snapshot = graph.get_state(first_config)
        second_snapshot = graph.get_state(second_config)

        self.assertEqual(
            first_snapshot.values["planning_input"].budget,
            Decimal("150000"),
        )

        self.assertEqual(
            second_snapshot.values["planning_input"].budget,
            Decimal("50000"),
        )

        self.assertNotEqual(
            first_snapshot.values["workflow"].workflow_id,
            second_snapshot.values["workflow"].workflow_id,
        )

    def test_checkpoint_update(self) -> None:
        """Verify that an existing checkpoint can receive a partial update."""

        graph = build_test_graph(InMemorySaver(serde=travel_checkpoint_serializer()))

        config = {
            "configurable": {
                "thread_id": str(self.state["workflow"].workflow_id),
            },
        }

        graph.invoke(self.state, config=config)

        graph.update_state(
            config,
            {
                "travel_details": TravelDetails(
                    departure_city="Pune",
                    travellers=2,
                ),
            },
            as_node="research",
        )

        snapshot = graph.get_state(config)

        self.assertEqual(snapshot.values["travel_details"].departure_city, "Pune")
        self.assertEqual(snapshot.values["travel_details"].travellers, 2)
        self.assertEqual(snapshot.values["planning_input"].budget, Decimal("150000"))

    def test_planning_input_serialization(self) -> None:
        """Verify that planning input supports JSON round-trip serialization."""

        planning_input = self.state["planning_input"]

        serialized = planning_input.model_dump_json(round_trip=True)

        restored = TravelPlanningInput.model_validate_json(serialized)

        self.assertEqual(restored, planning_input)

    def test_workflow_serialization(self) -> None:
        """Verify that workflow metadata supports round-trip serialization."""

        workflow = self.state["workflow"]

        serialized = workflow.model_dump_json(round_trip=True)

        restored = WorkflowMetadata.model_validate_json(serialized)

        self.assertEqual(restored, workflow)

    def test_research_serialization(self) -> None:
        """Verify that generated research supports round-trip serialization."""

        graph = build_test_graph()

        result = graph.invoke(self.state)

        research = result["research"]

        serialized = research.model_dump_json(round_trip=True)

        restored = TravelResearch.model_validate_json(serialized)

        self.assertEqual(restored, research)

    def test_parallel_independent_updates(self) -> None:
        """Verify that parallel nodes can update different state fields."""

        def update_details(state: TravelState) -> TravelStateUpdate:
            return {
                "travel_details": TravelDetails(
                    departure_city="Pune",
                    travellers=2,
                ),
            }

        def update_research(state: TravelState) -> TravelStateUpdate:
            return {
                "research": TravelResearch(
                    destination="Goa",
                    country="India",
                    country_code="IN",
                    status="partial",
                    missing_information=["Verified external research"],
                ),
            }

        builder = StateGraph(TravelState)

        builder.add_node("details", update_details)
        builder.add_node("research", update_research)

        builder.add_edge(START, "details")
        builder.add_edge(START, "research")

        builder.add_edge("details", END)
        builder.add_edge("research", END)

        graph = builder.compile()

        result = graph.invoke(self.state)

        self.assertEqual(result["travel_details"].departure_city, "Pune")
        self.assertEqual(result["research"].destination, "Goa")
        self.assertEqual(result["planning_input"].budget, Decimal("150000"))


if __name__ == "__main__":
    unittest.main(verbosity=2)