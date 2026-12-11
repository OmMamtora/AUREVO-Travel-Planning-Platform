import unittest

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from pydantic import ValidationError

from app.schemas.planning import TravelPlanningInput

from app.schemas.destination import (
    DestinationRecommendation,
    DestinationPreferences,
    DestinationIdentity,
    DestinationRecommendationBatch,
    DestinationExplorationState,
    DestinationUserAction,
    CustomDestinationInput,
    DestinationFeasibilityResult,
)


class TestDestinationExploration(unittest.TestCase):
    """Test destination exploration schemas and validation rules."""

    def setUp(self):
        self.now = datetime.now(timezone.utc)

        self.planning_input = TravelPlanningInput(
            budget=150000,
            duration_days=10,
        )

    def create_recommendation(self, **changes):
        """Create a synthetic destination recommendation for testing."""

        data = {
            "destination": "Goa",
            "country": "India",
            "country_code": "IN",
            "state": "Goa",
            "trip_type": "domestic",
            "duration_days": 10,
            "estimated_budget_inr": 50000,
            "local_currency": "INR",
            "visa_required": None,
            "passport_required": None,
            "highlights": ["Beaches"],
            "reason": "Synthetic recommendation for schema testing.",
        }

        data.update(changes)

        return DestinationRecommendation(**data)

    def create_batch(self, **changes):
        """Create a synthetic recommendation batch."""

        data = {
            "batch_id": uuid4(),
            "input_revision": 1,
            "batch_number": 1,
            "planning_input": self.planning_input,
            "recommendations": [self.create_recommendation()],
            "generated_at": self.now,
        }

        data.update(changes)

        return DestinationRecommendationBatch(**data)

    def create_action(self, action, **changes):
        """Create a synthetic destination exploration action."""

        return DestinationUserAction(
            action_id=uuid4(),
            request_id=uuid4(),
            input_revision=1,
            action=action,
            **changes,
        )

    def create_feasibility(self, **changes):
        """Create a preliminary feasibility assessment."""

        data = {
            "destination": DestinationIdentity(
                destination="Goa",
                country_code="IN",
            ),
            "input_revision": 1,
            "planning_input": self.planning_input,
            "departure_city": "Pune",
            "departure_country_code": "IN",
            "travellers": 2,
            "status": "preliminarily_feasible",
            "estimated_budget_inr": Decimal("100000"),
            "reason": "Synthetic feasibility assessment.",
            "assessed_at": self.now,
        }

        data.update(changes)

        data.setdefault(
            "start_date",
            self.now.date() + timedelta(days=30),
        )

        data.setdefault(
            "end_date",
            data["start_date"] + timedelta(
                days=data["planning_input"].duration_days - 1
            ),
        )

        return DestinationFeasibilityResult(**data)
    
    def test_default_preferences(self):
        preferences = DestinationPreferences()

        self.assertEqual(preferences.interests, ())
        self.assertEqual(preferences.scope, "both")

    def test_multiple_preferences(self):
        preferences = DestinationPreferences(
            interests=("beaches", "adventure"),
            scope="international",
        )

        self.assertEqual(len(preferences.interests), 2)

    def test_duplicate_preferences(self):
        with self.assertRaises(ValidationError):
            DestinationPreferences(interests=("beaches", "beaches"))

    def test_invalid_preference(self):
        with self.assertRaises(ValidationError):
            DestinationPreferences(interests=("invalid",))

    def test_invalid_scope(self):
        with self.assertRaises(ValidationError):
            DestinationPreferences(scope="invalid")

    def test_destination_identity_normalization(self):
        first = DestinationIdentity(
            destination="New Delhi",
            country_code="IN",
        )

        second = DestinationIdentity(
            destination=" NEW   DELHI ",
            country_code="IN",
        )

        self.assertEqual(first.identity_key, second.identity_key)

    def test_destination_identity_from_recommendation(self):
        identity = DestinationIdentity.from_recommendation(
            self.create_recommendation()
        )

        self.assertEqual(identity.destination, "Goa")
        self.assertEqual(identity.country_code, "IN")

    def test_different_countries_have_different_identities(self):
        first = DestinationIdentity(destination="Example", country_code="IN")
        second = DestinationIdentity(destination="Example", country_code="US")

        self.assertNotEqual(first.identity_key, second.identity_key)

    def test_valid_batch(self):
        batch = self.create_batch()

        self.assertEqual(len(batch.recommendations), 1)

    def test_empty_batch(self):
        batch = self.create_batch(recommendations=[])

        self.assertEqual(batch.recommendations, [])

    def test_maximum_six_recommendations(self):
        recommendations = [
            self.create_recommendation(destination=f"Test destination {index}")
            for index in range(7)
        ]

        with self.assertRaises(ValidationError):
            self.create_batch(recommendations=recommendations)

    def test_duplicate_destinations_in_batch(self):
        recommendations = [
            self.create_recommendation(),
            self.create_recommendation(destination=" GOA "),
        ]

        with self.assertRaises(ValidationError):
            self.create_batch(recommendations=recommendations)

    def test_over_budget_recommendation(self):
        with self.assertRaises(ValidationError):
            self.create_batch(
                recommendations=[
                    self.create_recommendation(estimated_budget_inr=200000)
                ]
            )

    def test_incorrect_duration(self):
        with self.assertRaises(ValidationError):
            self.create_batch(
                recommendations=[
                    self.create_recommendation(duration_days=5)
                ]
            )

    def test_unverified_visa_requirement(self):
        with self.assertRaises(ValidationError):
            self.create_batch(
                recommendations=[
                    self.create_recommendation(visa_required=True)
                ]
            )

    def test_unverified_passport_requirement(self):
        with self.assertRaises(ValidationError):
            self.create_batch(
                recommendations=[
                    self.create_recommendation(passport_required=False)
                ]
            )

    def test_destination_scope_validation(self):
        with self.assertRaises(ValidationError):
            self.create_batch(
                preferences=DestinationPreferences(scope="international")
            )

    def test_batch_timezone_validation(self):
        with self.assertRaises(ValidationError):
            self.create_batch(generated_at=datetime.now())

    def test_initial_exploration_state(self):
        exploration = DestinationExplorationState()

        self.assertEqual(exploration.input_revision, 1)
        self.assertEqual(exploration.generation_count, 0)
        self.assertEqual(exploration.total_unique_destinations, 0)

    def test_exploration_history(self):
        exploration = DestinationExplorationState(
            recommendation_history=[self.create_batch()],
            generation_count=1,
            generation_attempts=1,
            total_generation_attempts=1,
            last_generation_at=self.now,
        )

        self.assertEqual(len(exploration.active_history), 1)
        self.assertEqual(exploration.total_unique_destinations, 1)

    def test_duplicate_destinations_across_batches(self):
        first = self.create_batch()

        second = self.create_batch(
            batch_number=2,
            recommendations=[
                self.create_recommendation(destination="GOA")
            ],
        )

        with self.assertRaises(ValidationError):
            DestinationExplorationState(
                recommendation_history=[first, second],
                generation_count=2,
                generation_attempts=2,
                total_generation_attempts=2,
                last_generation_at=self.now,
            )

    def test_unique_destinations_across_batches(self):
        first = self.create_batch()

        second = self.create_batch(
            batch_number=2,
            recommendations=[
                self.create_recommendation(
                    destination="Kerala",
                    state="Kerala",
                )
            ],
        )

        exploration = DestinationExplorationState(
            recommendation_history=[first, second],
            generation_count=2,
            generation_attempts=2,
            total_generation_attempts=2,
            last_generation_at=self.now,
        )

        self.assertEqual(exploration.total_unique_destinations, 2)

    def test_revision_history_reset(self):
        exploration = DestinationExplorationState(
            recommendation_history=[self.create_batch()],
            input_revision=2,
            generation_count=0,
            generation_attempts=0,
            total_generation_attempts=1,
            last_generation_at=self.now,
        )

        self.assertEqual(exploration.active_history, [])
        self.assertEqual(exploration.excluded_destination_keys, set())
        self.assertEqual(len(exploration.recommendation_history), 1)

    def test_destination_allowed_in_new_revision(self):
        first = self.create_batch()

        second = self.create_batch(
            input_revision=2,
            planning_input=TravelPlanningInput(
                budget=200000,
                duration_days=10,
            ),
        )

        exploration = DestinationExplorationState(
            recommendation_history=[first, second],
            input_revision=2,
            generation_count=1,
            generation_attempts=1,
            total_generation_attempts=2,
            last_generation_at=self.now,
        )

        self.assertEqual(exploration.total_unique_destinations, 1)

    def test_invalid_generation_counters(self):
        with self.assertRaises(ValidationError):
            DestinationExplorationState(
                generation_count=2,
                generation_attempts=1,
                total_generation_attempts=1,
                last_generation_at=self.now,
            )

    def test_failed_generation_attempt(self):
        exploration = DestinationExplorationState(
            generation_count=0,
            generation_attempts=1,
            total_generation_attempts=1,
            last_generation_at=self.now,
        )

        self.assertEqual(exploration.recommendation_history, [])

    def test_explore_more_action(self):
        action = self.create_action("explore_more")

        self.assertEqual(action.action, "explore_more")

    def test_refine_preferences_action(self):
        action = self.create_action(
            "refine_preferences",
            preferences=DestinationPreferences(interests=("nature",)),
        )

        self.assertEqual(action.preferences.interests, ("nature",))

    def test_clear_preferences_action(self):
        action = self.create_action(
            "refine_preferences",
            preferences=DestinationPreferences(),
        )

        self.assertEqual(action.preferences.interests, ())
        self.assertEqual(action.preferences.scope, "both")

    def test_edit_trip_details_action(self):
        action = self.create_action(
            "edit_trip_details",
            updated_planning_input=TravelPlanningInput(
                budget=200000,
                duration_days=12,
            ),
        )

        self.assertEqual(action.updated_planning_input.duration_days, 12)

    def test_select_destination_action(self):
        action = self.create_action(
            "select_destination",
            selected_destination=DestinationIdentity(
                destination="Goa",
                country_code="IN",
            ),
        )

        self.assertEqual(action.selected_destination.destination, "Goa")

    def test_custom_destination_action(self):
        action = self.create_action(
            "select_custom_destination",
            custom_destination=CustomDestinationInput(destination="Kyoto"),
        )

        self.assertEqual(action.custom_destination.destination, "Kyoto")

    def test_exit_planning_action(self):
        action = self.create_action("exit_planning")

        self.assertEqual(action.action, "exit_planning")

    def test_missing_action_payload(self):
        with self.assertRaises(ValidationError):
            self.create_action("refine_preferences")

    def test_unexpected_action_payload(self):
        with self.assertRaises(ValidationError):
            self.create_action(
                "explore_more",
                updated_planning_input=self.planning_input,
            )

    def test_preliminary_feasibility(self):
        result = self.create_feasibility()

        self.assertEqual(result.status, "preliminarily_feasible")
        self.assertEqual(result.price_type, "estimated")

    def test_over_budget_feasibility(self):
        with self.assertRaises(ValidationError):
            self.create_feasibility(
                estimated_budget_inr=Decimal("200000")
            )

    def test_missing_feasibility_estimate(self):
        with self.assertRaises(ValidationError):
            self.create_feasibility(estimated_budget_inr=None)

    def test_uncertain_feasibility(self):
        result = self.create_feasibility(
            status="uncertain",
            estimated_budget_inr=None,
        )

        self.assertIsNone(result.estimated_budget_inr)

    def test_exploration_serialization(self):
        exploration = DestinationExplorationState(
            recommendation_history=[self.create_batch()],
            generation_count=1,
            generation_attempts=1,
            total_generation_attempts=1,
            last_generation_at=self.now,
        )

        serialized = exploration.model_dump_json()

        restored = DestinationExplorationState.model_validate_json(
            serialized
        )

        self.assertEqual(restored, exploration)


if __name__ == "__main__":
    unittest.main()
