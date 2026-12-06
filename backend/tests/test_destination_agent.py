
import json
import unittest

from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

from app.schemas.destination import (
    DestinationRecommendation,
    DestinationRecommendations,
    DestinationPreferences,
    DestinationUserAction,
    DestinationIdentity,
)
from app.schemas.planning import TravelPlanningInput

from app.workflows.state import initialize_travel_state

from app.workflows.destination_actions import (
    process_destination_action,
    DestinationActionError,
    update_exploration,
)

from app.agents.destination_agent import (
    build_destination_messages,
    destination_agent,
    is_destination_feasible,
    validate_destination_recommendations,
    get_generation_block_reason,
)

from app.agents.supervisor import supervisor_agent


class TestDestinationAgent(unittest.TestCase):
    """Test destination discovery and exploration behavior."""

    def setUp(self):
        self.state = initialize_travel_state(
            budget=150000,
            duration_days=10,
            trip_id=uuid4(),
            user_id=uuid4(),
        )

    def recommendation(self, name="Goa", **changes):
        """Create a synthetic destination for testing."""

        data = {
            "destination": name,
            "country": "India",
            "country_code": "IN",
            "state": name,
            "trip_type": "domestic",
            "duration_days": 10,
            "estimated_budget_inr": 50000,
            "local_currency": "INR",
            "visa_required": None,
            "passport_required": None,
            "highlights": ["Synthetic attraction"],
            "reason": "Synthetic test recommendation.",
        }

        data.update(changes)

        return DestinationRecommendation(**data)

    def generate(self, recommendations):
        """Execute a generation using a mocked LLM response."""

        response = DestinationRecommendations(
            recommendations=recommendations,
        )

        with patch(
            "app.agents.destination_agent.invoke_destination_llm",
            return_value=response,
        ):
            with patch(
                "app.agents.destination_agent.get_generation_block_reason",
                return_value=None,
            ):
                self.state.update(destination_agent(self.state))

    def wait_for_user(self):
        """Move the workflow into the destination decision stage."""

        self.state.update(supervisor_agent(self.state))

    def apply_action(self, action_type, **changes):
        """Process a validated synthetic user decision."""

        request = self.state["workflow"].pending_user_input

        action = DestinationUserAction(
            action_id=uuid4(),
            request_id=request.request_id,
            input_revision=self.state["destination_exploration"].input_revision,
            action=action_type,
            **changes,
        )

        self.state["destination_user_action"] = action

        self.state.update(process_destination_action(self.state))

    def test_initial_input_remains_two_fields(self):
        self.assertEqual(
            set(self.state["planning_input"].model_dump()),
            {"budget", "duration_days"},
        )

    def test_initial_preferences_are_optional(self):
        exploration = self.state["destination_exploration"]

        self.assertEqual(exploration.preferences.interests, ())
        self.assertEqual(exploration.preferences.scope, "both")

    def test_prompt_contains_budget_and_duration(self):
        messages = build_destination_messages(
            self.state["planning_input"],
            self.state["destination_exploration"],
        )

        payload = json.loads(messages[1].content)

        self.assertEqual(payload["duration_days"], 10)
        self.assertEqual(payload["budget_inr"], "150000")

    def test_prompt_does_not_confirm_traveller_count(self):
        messages = build_destination_messages(
            self.state["planning_input"],
            self.state["destination_exploration"],
        )

        payload = json.loads(messages[1].content)

        self.assertIsNone(payload["actual_traveller_count"])

    def test_budget_validation(self):
        recommendation = self.recommendation(
            estimated_budget_inr=200000,
        )

        self.assertFalse(
            is_destination_feasible(
                recommendation,
                self.state["planning_input"],
            )
        )

    def test_duration_validation(self):
        recommendation = self.recommendation(duration_days=5)

        self.assertFalse(
            is_destination_feasible(
                recommendation,
                self.state["planning_input"],
            )
        )

    def test_initial_supervisor_route(self):
        update = supervisor_agent(self.state)

        self.assertEqual(
            update["supervisor_decision"].next_agent,
            "destination",
        )

    def test_initial_generation(self):
        self.generate([self.recommendation()])

        exploration = self.state["destination_exploration"]

        self.assertEqual(exploration.generation_count, 1)
        self.assertEqual(exploration.generation_attempts, 1)
        self.assertEqual(exploration.total_unique_destinations, 1)

    def test_no_automatic_destination_selection(self):
        self.generate([self.recommendation()])

        self.assertIsNone(self.state["selected_destination"])

    def test_wait_for_destination_action(self):
        self.generate([self.recommendation()])
        self.wait_for_user()

        self.assertEqual(
            self.state["workflow"].status,
            "waiting_for_user",
        )

        self.assertEqual(
            self.state["workflow"].pending_user_input.required_fields,
            ["destination_action"],
        )

    def test_empty_results_allow_user_decision(self):
        self.generate([])
        self.wait_for_user()

        self.assertEqual(
            self.state["workflow"].status,
            "waiting_for_user",
        )

    def test_explore_more_preserves_budget(self):
        self.generate([self.recommendation()])
        self.wait_for_user()

        original = self.state["planning_input"]

        self.apply_action("explore_more")

        self.assertEqual(self.state["planning_input"], original)
        self.assertIsNone(self.state["destination_recommendations"])

    def test_explore_more_routes_to_destination(self):
        self.generate([self.recommendation()])
        self.wait_for_user()
        self.apply_action("explore_more")

        decision = supervisor_agent(self.state)["supervisor_decision"]

        self.assertEqual(decision.next_agent, "destination")

    def test_cross_batch_duplicate_filtering(self):
        self.generate([self.recommendation()])
        self.wait_for_user()
        self.apply_action("explore_more")

        self.generate([
            self.recommendation("GOA"),
            self.recommendation("Kerala"),
        ])

        recommendations = self.state["destination_recommendations"].recommendations

        self.assertEqual(len(recommendations), 1)
        self.assertEqual(recommendations[0].destination, "Kerala")

    def test_history_exclusions_in_prompt(self):
        self.generate([self.recommendation()])

        messages = build_destination_messages(
            self.state["planning_input"],
            self.state["destination_exploration"],
        )

        payload = json.loads(messages[1].content)

        self.assertEqual(
            payload["excluded_destinations"][0]["destination"],
            "Goa",
        )

    def test_duplicate_with_changed_region(self):
        self.generate([self.recommendation()])
        self.wait_for_user()
        self.apply_action("explore_more")

        self.generate([
            self.recommendation("Goa", state=None),
        ])

        self.assertEqual(
            self.state["destination_recommendations"].recommendations,
            [],
        )

    def test_refine_preserves_history(self):
        self.generate([self.recommendation()])
        self.wait_for_user()

        self.apply_action(
            "refine_preferences",
            preferences=DestinationPreferences(
                interests=("mountains",),
            ),
        )

        exploration = self.state["destination_exploration"]

        self.assertEqual(exploration.total_unique_destinations, 1)
        self.assertEqual(exploration.preferences.interests, ("mountains",))

    def test_domestic_scope(self):
        exploration = update_exploration(
            self.state["destination_exploration"],
            preferences=DestinationPreferences(scope="domestic"),
        )

        response = DestinationRecommendations(
            recommendations=[
                self.recommendation(),
                self.recommendation(
                    "Bangkok",
                    country="Thailand",
                    country_code="TH",
                    local_currency="THB",
                ),
            ],
        )

        validated = validate_destination_recommendations(
            response,
            self.state["planning_input"],
            exploration,
        )

        self.assertEqual(len(validated.recommendations), 1)
        self.assertEqual(validated.recommendations[0].trip_type, "domestic")

    def test_document_requirements_remain_unknown(self):
        self.generate([
            self.recommendation(
                visa_required=True,
                passport_required=True,
            ),
        ])

        recommendation = self.state["destination_recommendations"].recommendations[0]

        self.assertIsNone(recommendation.visa_required)
        self.assertIsNone(recommendation.passport_required)

    def test_maximum_six_destinations(self):
        self.generate([
            self.recommendation(f"Synthetic destination {index}")
            for index in range(10)
        ])

        self.assertEqual(
            len(self.state["destination_recommendations"].recommendations),
            6,
        )

    def test_edit_trip_resets_active_history(self):
        self.generate([self.recommendation()])
        self.wait_for_user()

        self.apply_action(
            "edit_trip_details",
            updated_planning_input=TravelPlanningInput(
                budget=200000,
                duration_days=12,
            ),
        )

        exploration = self.state["destination_exploration"]

        self.assertEqual(exploration.input_revision, 2)
        self.assertEqual(exploration.active_history, [])
        self.assertEqual(exploration.generation_count, 0)
        self.assertEqual(exploration.total_generation_attempts, 1)
        self.assertEqual(self.state["planning_input"].duration_days, 12)

    def test_previous_batch_selection(self):
        self.generate([self.recommendation()])
        self.wait_for_user()
        self.apply_action("explore_more")

        self.generate([self.recommendation("Kerala")])
        self.wait_for_user()

        self.apply_action(
            "select_destination",
            selected_destination=DestinationIdentity(
                destination="Goa",
                country_code="IN",
                state="Goa",
            ),
        )

        self.assertEqual(
            self.state["selected_destination"].destination,
            "Goa",
        )

    def test_exit_planning(self):
        self.generate([self.recommendation()])
        self.wait_for_user()
        self.apply_action("exit_planning")

        self.assertEqual(self.state["workflow"].status, "cancelled")

    def test_failed_llm_attempt_is_counted(self):
        with patch(
            "app.agents.destination_agent.invoke_destination_llm",
            side_effect=TimeoutError,
        ):
            update = destination_agent(self.state)

        exploration = update["destination_exploration"]

        self.assertEqual(exploration.generation_attempts, 1)
        self.assertEqual(exploration.generation_count, 0)

    def test_cooldown(self):
        now = datetime.now(timezone.utc)

        exploration = update_exploration(
            self.state["destination_exploration"],
            generation_attempts=1,
            total_generation_attempts=1,
            last_generation_at=now,
        )

        with patch(
            "app.agents.destination_agent.settings.DESTINATION_GENERATION_COOLDOWN_SECONDS",
            5,
        ):
            self.assertIsNotNone(
                get_generation_block_reason(exploration, now)
            )

    def test_generation_limit(self):
        now = datetime.now(timezone.utc)

        exploration = update_exploration(
            self.state["destination_exploration"],
            generation_attempts=10,
            total_generation_attempts=10,
            last_generation_at=now - timedelta(seconds=60),
        )

        with patch(
            "app.agents.destination_agent.settings.DESTINATION_MAX_REVISION_ATTEMPTS",
            10,
        ):
            self.assertIsNotNone(
                get_generation_block_reason(exploration, now)
            )

    def test_invalid_request_id(self):
        self.generate([self.recommendation()])
        self.wait_for_user()

        self.state["destination_user_action"] = DestinationUserAction(
            action_id=uuid4(),
            request_id=uuid4(),
            input_revision=1,
            action="explore_more",
        )

        with self.assertRaises(DestinationActionError):
            process_destination_action(self.state)

    def test_no_premature_travel_details(self):
        self.generate([self.recommendation()])
        self.wait_for_user()

        details = self.state["travel_details"]

        self.assertIsNone(details.departure_city)
        self.assertIsNone(details.travellers)
        self.assertIsNone(details.start_date)


if __name__ == "__main__":
    unittest.main()
