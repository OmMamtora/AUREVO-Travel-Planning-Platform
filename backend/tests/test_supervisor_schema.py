import unittest

from pydantic import ValidationError

from app.schemas.supervisor import SupervisorDecision


class TestSupervisorSchema(unittest.TestCase):

    def setUp(self) -> None:
        """Prepare a valid supervisor decision."""

        self.data = {
            "action": "execute_agent",
            "next_agent": "destination",
            "next_stage": "destination_recommendation",
            "reason": "Destination recommendations are missing.",
        }

    def test_valid_agent_decision(self) -> None:
        """Verify a valid agent execution decision."""

        decision = SupervisorDecision(**self.data)

        self.assertEqual(decision.next_agent, "destination")
        self.assertEqual(decision.action, "execute_agent")

    def test_default_decision_source(self) -> None:
        """Verify that deterministic decisions are the default."""

        decision = SupervisorDecision(**self.data)

        self.assertEqual(decision.decision_source, "deterministic")

    def test_llm_assisted_decision(self) -> None:
        """Verify that LLM-assisted decisions are supported."""

        self.data["decision_source"] = "llm_assisted"

        decision = SupervisorDecision(**self.data)

        self.assertEqual(decision.decision_source, "llm_assisted")

    def test_invalid_action(self) -> None:
        """Reject unsupported supervisor actions."""

        self.data["action"] = "invalid_action"

        with self.assertRaises(ValidationError):
            SupervisorDecision(**self.data)

    def test_invalid_agent(self) -> None:
        """Reject unsupported agent names."""

        self.data["next_agent"] = "unknown_agent"

        with self.assertRaises(ValidationError):
            SupervisorDecision(**self.data)

    def test_invalid_stage(self) -> None:
        """Reject unsupported workflow stages."""

        self.data["next_stage"] = "invalid_stage"

        with self.assertRaises(ValidationError):
            SupervisorDecision(**self.data)

    def test_missing_target_agent(self) -> None:
        """Reject execution decisions without a target agent."""

        self.data["next_agent"] = None

        with self.assertRaises(ValidationError):
            SupervisorDecision(**self.data)

    def test_supervisor_self_delegation(self) -> None:
        """Prevent direct supervisor self-delegation."""

        self.data["next_agent"] = "supervisor"

        with self.assertRaises(ValidationError):
            SupervisorDecision(**self.data)

    def test_non_agent_action_with_target(self) -> None:
        """Reject target agents for non-agent actions."""

        self.data["action"] = "cancel"

        with self.assertRaises(ValidationError):
            SupervisorDecision(**self.data)

    def test_valid_retry_decision(self) -> None:
        """Verify that retry decisions are supported."""

        self.data["action"] = "retry_agent"

        decision = SupervisorDecision(**self.data)

        self.assertEqual(decision.action, "retry_agent")

    def test_valid_user_input_request(self) -> None:
        """Verify that additional user input can be requested."""

        decision = SupervisorDecision(
            action="request_user_input",
            next_stage="travel_details",
            reason="Travel information is required.",
            required_fields=["departure_city", "travellers"],
        )

        self.assertEqual(len(decision.required_fields), 2)

    def test_empty_required_fields(self) -> None:
        """Reject user input requests without required fields."""

        with self.assertRaises(ValidationError):
            SupervisorDecision(
                action="request_user_input",
                next_stage="travel_details",
                reason="Travel information is required.",
            )

    def test_duplicate_required_fields(self) -> None:
        """Reject duplicate requested fields."""

        with self.assertRaises(ValidationError):
            SupervisorDecision(
                action="request_user_input",
                next_stage="travel_details",
                reason="Travel information is required.",
                required_fields=["travellers", "travellers"],
            )

    def test_unsupported_user_input_field(self) -> None:
        """Reject unsupported sensitive information requests."""

        with self.assertRaises(ValidationError):
            SupervisorDecision(
                action="request_user_input",
                next_stage="travel_details",
                reason="Additional information is required.",
                required_fields=["credit_card_number"],
            )

    def test_agent_action_with_required_fields(self) -> None:
        """Reject input fields attached to agent execution."""

        self.data["required_fields"] = ["departure_city"]

        with self.assertRaises(ValidationError):
            SupervisorDecision(**self.data)

    def test_valid_approval_request(self) -> None:
        """Verify that human approval can be requested."""

        decision = SupervisorDecision(
            action="request_approval",
            next_stage="human_approval",
            reason="The travel plan is ready for review.",
            required_fields=["approval_decision"],
        )

        self.assertEqual(decision.action, "request_approval")

    def test_invalid_approval_stage(self) -> None:
        """Reject approval requests at unrelated stages."""

        with self.assertRaises(ValidationError):
            SupervisorDecision(
                action="request_approval",
                next_stage="transport_search",
                reason="Approval is required.",
                required_fields=["approval_decision"],
            )

    def test_invalid_approval_fields(self) -> None:
        """Reject unrelated fields in approval requests."""

        with self.assertRaises(ValidationError):
            SupervisorDecision(
                action="request_approval",
                next_stage="human_approval",
                reason="Approval is required.",
                required_fields=["travellers"],
            )

    def test_approval_through_generic_input(self) -> None:
        """Prevent generic input requests from replacing approval."""

        with self.assertRaises(ValidationError):
            SupervisorDecision(
                action="request_user_input",
                next_stage="human_approval",
                reason="Approval is required.",
                required_fields=["approval_decision"],
            )

    def test_valid_consolidation(self) -> None:
        """Verify a valid plan consolidation decision."""

        decision = SupervisorDecision(
            action="consolidate_plan",
            next_stage="plan_consolidation",
            reason="Required agent outputs are available.",
        )

        self.assertEqual(decision.action, "consolidate_plan")

    def test_invalid_consolidation_stage(self) -> None:
        """Reject consolidation at an unrelated stage."""

        with self.assertRaises(ValidationError):
            SupervisorDecision(
                action="consolidate_plan",
                next_stage="transport_search",
                reason="Consolidate the plan.",
            )

    def test_valid_completion(self) -> None:
        """Verify a valid completion decision."""

        decision = SupervisorDecision(
            action="complete",
            next_stage="completed",
            reason="All planning stages are completed.",
        )

        self.assertEqual(decision.action, "complete")

    def test_invalid_completion_stage(self) -> None:
        """Reject completion without the terminal stage."""

        with self.assertRaises(ValidationError):
            SupervisorDecision(
                action="complete",
                next_stage="human_approval",
                reason="Complete the workflow.",
            )

    def test_non_completion_terminal_stage(self) -> None:
        """Reject terminal stages for non-completion actions."""

        with self.assertRaises(ValidationError):
            SupervisorDecision(
                action="wait",
                next_stage="completed",
                reason="Wait for information.",
            )

    def test_unauthorized_booking_action(self) -> None:
        """Reject direct booking actions."""

        with self.assertRaises(ValidationError):
            SupervisorDecision(
                action="book_hotel",
                next_stage="hotel_booking",
                reason="Book the selected hotel.",
            )

    def test_unauthorized_booking_stage(self) -> None:
        """Reject direct routing to booking stages."""

        with self.assertRaises(ValidationError):
            SupervisorDecision(
                action="execute_agent",
                next_agent="hotel",
                next_stage="hotel_booking",
                reason="Book the selected hotel.",
            )

    def test_empty_reason(self) -> None:
        """Reject decisions without an explanation."""

        self.data["reason"] = "   "

        with self.assertRaises(ValidationError):
            SupervisorDecision(**self.data)

    def test_extra_fields(self) -> None:
        """Reject unexpected decision fields."""

        self.data["authorized"] = True

        with self.assertRaises(ValidationError):
            SupervisorDecision(**self.data)

    def test_frozen_decision(self) -> None:
        """Prevent direct reassignment of decision fields."""

        decision = SupervisorDecision(**self.data)

        with self.assertRaises(ValidationError):
            decision.action = "complete"

    def test_round_trip_serialization(self) -> None:
        """Verify that supervisor decisions can be reconstructed."""

        decision = SupervisorDecision(**self.data)

        serialized = decision.model_dump_json()

        restored = SupervisorDecision.model_validate_json(serialized)

        self.assertEqual(restored, decision)


if __name__ == "__main__":
    unittest.main(verbosity=2)