import unittest

from dataclasses import FrozenInstanceError
from typing import get_type_hints

from app.workflows.state import TravelState, TravelStateUpdate

from app.agents.supervisor import (
    AGENT_REGISTRY,
    AGENT_EXECUTION_ORDER,
    SHARED_AGENT_OUTPUT_FIELDS,
    AgentDefinition,
    get_agent_definition,
    get_agent_stage,
    get_required_state_fields,
    get_agent_output_fields,
    is_valid_agent_stage,
    validate_agent_output_fields,
)


class TestAgentRegistry(unittest.TestCase):

    def test_total_registered_agents(self) -> None:
        """Verify that all six specialized agents are registered."""

        self.assertEqual(len(AGENT_REGISTRY), 6)

    def test_expected_agents(self) -> None:
        """Verify that all required specialized agents exist."""

        expected = {
            "destination",
            "transport",
            "hotel",
            "research",
            "budget",
            "itinerary",
        }

        self.assertEqual(set(AGENT_REGISTRY), expected)

    def test_supervisor_not_registered(self) -> None:
        """Prevent supervisor self-delegation."""

        self.assertNotIn("supervisor", AGENT_REGISTRY)

    def test_execution_order(self) -> None:
        """Verify the default specialized agent execution order."""

        self.assertEqual(
            AGENT_EXECUTION_ORDER,
            (
                "destination",
                "transport",
                "hotel",
                "research",
                "budget",
                "itinerary",
            ),
        )

    def test_execution_order_registry_consistency(self) -> None:
        """Verify that execution order includes every registered agent once."""

        self.assertEqual(set(AGENT_EXECUTION_ORDER), set(AGENT_REGISTRY))
        self.assertEqual(len(AGENT_EXECUTION_ORDER), len(AGENT_REGISTRY))

    def test_get_agent_definition(self) -> None:
        """Verify retrieval of an agent definition."""

        definition = get_agent_definition("destination")

        self.assertIsInstance(definition, AgentDefinition)
        self.assertEqual(definition.name, "destination")

    def test_invalid_agent(self) -> None:
        """Reject unregistered agent names."""

        with self.assertRaises(ValueError):
            get_agent_definition("unknown_agent")

    def test_invalid_supervisor_agent(self) -> None:
        """Reject direct delegation to the supervisor."""

        with self.assertRaises(ValueError):
            get_agent_definition("supervisor")

    def test_agent_stage_mapping(self) -> None:
        """Verify the workflow stage of every specialized agent."""

        expected = {
            "destination": "destination_recommendation",
            "transport": "transport_search",
            "hotel": "accommodation_search",
            "research": "research",
            "budget": "budget_optimization",
            "itinerary": "itinerary_generation",
        }

        for agent, stage in expected.items():
            with self.subTest(agent=agent):
                self.assertEqual(get_agent_stage(agent), stage)

    def test_unique_agent_stages(self) -> None:
        """Verify that specialized agents own distinct workflow stages."""

        stages = [definition.stage for definition in AGENT_REGISTRY.values()]

        self.assertEqual(len(stages), len(set(stages)))

    def test_destination_dependencies(self):
        """Verify destination planning and exploration dependencies."""

        self.assertEqual(
            get_required_state_fields("destination"),
            (
                "planning_input",
                "destination_exploration",
            ),
        )

    def test_transport_dependencies(self) -> None:
        """Verify transportation planning dependencies."""

        fields = get_required_state_fields("transport")

        self.assertIn("selected_destination", fields)
        self.assertIn("travel_details", fields)

    def test_hotel_dependencies(self) -> None:
        """Verify accommodation planning dependencies."""

        fields = get_required_state_fields("hotel")

        self.assertIn("selected_destination", fields)
        self.assertIn("travel_details", fields)

    def test_budget_dependencies(self) -> None:
        """Verify that budget optimization requires travel options."""

        fields = get_required_state_fields("budget")

        self.assertIn("planning_input", fields)
        self.assertIn("transport_recommendations", fields)
        self.assertIn("accommodation_recommendations", fields)
        self.assertIn("research", fields)

    def test_itinerary_dependencies(self) -> None:
        """Verify that itinerary generation requires optimized information."""

        fields = get_required_state_fields("itinerary")

        self.assertIn("budget_allocation", fields)
        self.assertIn("selected_transport", fields)
        self.assertIn("selected_accommodation", fields)
        self.assertIn("research", fields)

    def test_valid_state_dependencies(self) -> None:
        """Verify that all declared dependencies exist in TravelState."""

        state_fields = set(get_type_hints(TravelState))

        for definition in AGENT_REGISTRY.values():
            with self.subTest(agent=definition.name):
                self.assertTrue(
                    set(definition.required_state_fields).issubset(state_fields)
                )

    def test_valid_state_output_fields(self) -> None:
        """Verify that all output fields exist in TravelStateUpdate."""

        update_fields = set(get_type_hints(TravelStateUpdate))

        for agent in AGENT_REGISTRY:
            with self.subTest(agent=agent):
                self.assertTrue(
                    get_agent_output_fields(agent).issubset(update_fields)
                )

    def test_unique_output_ownership(self) -> None:
        """Prevent specialized agents from owning conflicting output fields."""

        fields = [
            field
            for definition in AGENT_REGISTRY.values()
            for field in definition.output_fields
        ]

        self.assertEqual(len(fields), len(set(fields)))

    def test_shared_message_field(self) -> None:
        """Verify that every specialized agent can contribute messages."""

        self.assertEqual(
            SHARED_AGENT_OUTPUT_FIELDS,
            frozenset({"messages"}),
        )

        for agent in AGENT_REGISTRY:
            with self.subTest(agent=agent):
                self.assertIn("messages", get_agent_output_fields(agent))

    def test_budget_selection_ownership(self) -> None:
        """Verify that the budget agent owns optimized travel selections."""

        fields = get_agent_output_fields("budget")

        self.assertIn("budget_allocation", fields)
        self.assertIn("selected_transport", fields)
        self.assertIn("selected_accommodation", fields)

    def test_valid_agent_stage(self) -> None:
        """Accept correct agent-to-stage mappings."""

        self.assertTrue(
            is_valid_agent_stage("hotel", "accommodation_search")
        )

    def test_invalid_agent_stage(self) -> None:
        """Reject incorrect agent-to-stage mappings."""

        self.assertFalse(
            is_valid_agent_stage("hotel", "budget_optimization")
        )

    def test_valid_agent_output(self) -> None:
        """Accept updates within an agent's responsibilities."""

        validate_agent_output_fields(
            "destination",
            {"destination_recommendations", "messages"},
        )

    def test_invalid_agent_output(self) -> None:
        """Reject updates owned by another agent."""

        with self.assertRaises(ValueError):
            validate_agent_output_fields(
                "destination",
                {"budget_allocation"},
            )

    def test_protected_state_fields(self) -> None:
        """Prevent specialized agents from modifying protected fields."""

        protected_fields = {
            "planning_input",
            "travel_details",
            "workflow",
            "selected_destination",
            "plan_version",
            "plan_hash",
            "approval",
            "hotel_bookings",
        }

        for agent in AGENT_REGISTRY:
            for field in protected_fields:
                with self.subTest(agent=agent, field=field):
                    with self.assertRaises(ValueError):
                        validate_agent_output_fields(agent, {field})

    def test_empty_output_fields(self) -> None:
        """Allow an empty update at the field-permission level."""

        validate_agent_output_fields("destination", set())

    def test_immutable_agent_definition(self) -> None:
        """Prevent accidental modification of an agent definition."""

        definition = get_agent_definition("destination")

        with self.assertRaises(FrozenInstanceError):
            definition.name = "hotel"

    def test_read_only_registry(self) -> None:
        """Prevent accidental modification of the agent registry."""

        with self.assertRaises(TypeError):
            AGENT_REGISTRY["destination"] = get_agent_definition("hotel")


if __name__ == "__main__":
    unittest.main(verbosity=2)