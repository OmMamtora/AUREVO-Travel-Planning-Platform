import unittest

from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from app.api.routes import trips
from app.schemas.trip import TravelDetailsSubmission

from app.schemas.destination import (
    CustomDestinationInput,
    DestinationRecommendations,
    DestinationRecommendation,
    DestinationIdentity,
    DestinationFeasibilityResult,
)

from app.workflows.state import initialize_travel_state

from app.integrations.location import geonames

from app.integrations.location.geonames import (
    CityLocation,
    LocationServiceError,
)


class TestTravelDetailsAPI(unittest.TestCase):

    def setUp(self):
        self.user = SimpleNamespace(id=uuid4())
        self.trip_id = uuid4()

        self.state = initialize_travel_state(
            50000,
            5,
            self.trip_id,
            self.user.id,
        )

        self.state["destination_recommendations"] = (
            DestinationRecommendations(recommendations=[])
        )

        self.state["custom_destination"] = (
            CustomDestinationInput(destination="Goa")
        )

        trips.wait_for_travel_details(self.state)

        self.trip = SimpleNamespace(
            planning_state={},
            id=self.trip_id,
            user_id=self.user.id,
        )

        self.db = Mock()

        self.assessment_status = "preliminarily_feasible"
        self.assessment_error = None
        self.location_error = None

        self.verified_location = CityLocation(
            geoname_id=1259229,
            city="Pune",
            state="Maharashtra",
            country="India",
            country_code="IN",
        )

        self.payload = dict(
            request_id=(
                self.state["workflow"]
                .pending_user_input.request_id
            ),
            input_revision=1,
            departure_geoname_id=1259229,
            departure_city=" Pune ",
            departure_country_code="IN",
            start_date="2027-01-15",
            travellers=2,
        )

    def assess(self, state):

        if self.assessment_error:
            raise self.assessment_error

        details = state["travel_details"]

        total = {
            "preliminarily_feasible": Decimal("40000"),
            "potentially_infeasible": Decimal("60000"),
            "uncertain": None,
        }[self.assessment_status]

        selected = DestinationRecommendation(
            destination="Goa",
            country="India",
            country_code="IN",
            state="Goa",
            trip_type="domestic",
            duration_days=5,
            estimated_budget_inr=float(total or 40000),
            local_currency="INR",
            highlights=["Beaches"],
            reason="Test estimate",
        )

        result = DestinationFeasibilityResult(
            destination=(
                DestinationIdentity.from_recommendation(
                    selected
                )
            ),
            input_revision=(
                state["destination_exploration"]
                .input_revision
            ),
            planning_input=state["planning_input"],
            departure_city=details.departure_city,
            departure_country_code=(
                details.departure_country_code
            ),
            travellers=details.travellers,
            start_date=details.start_date,
            end_date=details.end_date,
            status=self.assessment_status,
            estimated_budget_inr=total,
            reason="Test assessment",
            assessed_at=datetime.now(timezone.utc),
        )

        return {
            "destination_feasibility": result,
            "selected_destination": selected,
        }

    def submit(self, **changes):

        payload = TravelDetailsSubmission(
            **(self.payload | changes)
        )

        with (
            patch.object(
                trips,
                "get_owned_trip",
                return_value=self.trip,
            ) as owned,

            patch.object(
                trips,
                "load_travel_state",
                return_value=self.state,
            ),

            patch.object(
                trips,
                "save_travel_state",
            ) as save,

            patch.object(
                trips,
                "assess_destination_feasibility",
                side_effect=self.assess,
            ) as assess,

            patch.object(
                geonames,
                "get_city_by_id",
                return_value=self.verified_location,
                side_effect=self.location_error,
            ) as location_lookup,
        ):

            try:
                return trips.submit_travel_details(
                    self.trip_id,
                    payload,
                    self.db,
                    self.user,
                )

            finally:
                owned.assert_called_once_with(
                    self.trip_id,
                    self.user.id,
                    self.db,
                    lock=True,
                )

                self.save = save
                self.agent = assess
                self.location_lookup = location_lookup

    def assert_rejected(self, status, **changes):

        with self.assertRaises(HTTPException) as caught:
            self.submit(**changes)

        self.assertEqual(
            caught.exception.status_code,
            status,
        )

        self.save.assert_not_called()
        self.db.rollback.assert_called()

    # ==================================================
    # TRAVEL DETAILS AND WORKFLOW TESTS
    # ==================================================

    def test_success_routes_to_feasibility(self):

        result = self.submit()

        self.assertEqual(
            result["travel_details"]["end_date"],
            "2027-01-19",
        )

        self.assertEqual(
            result["travel_details"]["departure_city"],
            "Pune",
        )

        self.assertEqual(
            result["travel_details"]["departure_geoname_id"],
            1259229,
        )

        self.assertEqual(
            result["travel_details"]["departure_country_code"],
            "IN",
        )

        self.location_lookup.assert_called_once_with(
            1259229
        )

        self.assertEqual(
            result["supervisor_decision"]["action"],
            "execute_agent",
        )

        self.assertEqual(
            result["supervisor_decision"]["next_agent"],
            "transport",
        )

        self.assertIsNone(
            result["pending_user_input"]
        )

        self.assertEqual(
            result["destination_feasibility"]["status"],
            "preliminarily_feasible",
        )

        self.agent.assert_called_once()
        self.save.assert_called_once()

    def test_end_date_only(self):

        result = self.submit(
            start_date=None,
            end_date="2027-01-19",
        )

        self.assertEqual(
            result["travel_details"]["start_date"],
            "2027-01-15",
        )

    def test_stale_request(self):

        self.assert_rejected(
            409,
            request_id=uuid4(),
        )

    def test_stale_revision(self):

        self.assert_rejected(
            409,
            input_revision=2,
        )

    def test_duration_mismatch(self):

        self.assert_rejected(
            422,
            end_date="2027-01-20",
        )

    def test_missing_dates(self):

        self.assert_rejected(
            422,
            start_date=None,
        )

    def test_duplicate_submission(self):

        self.submit()
        self.assert_rejected(409)

    def test_invalid_travellers(self):

        with self.assertRaises(ValidationError):
            TravelDetailsSubmission(
                **(
                    self.payload
                    | {"travellers": 0}
                )
            )

    def test_blank_city(self):

        with self.assertRaises(ValidationError):
            TravelDetailsSubmission(
                **(
                    self.payload
                    | {"departure_city": "  "}
                )
            )

    # ==================================================
    # DESTINATION FEASIBILITY TESTS
    # ==================================================

    def test_over_budget_pauses(self):

        self.assessment_status = (
            "potentially_infeasible"
        )

        result = self.submit()

        self.assertEqual(
            result["workflow_status"],
            "waiting_for_user",
        )

        self.assertEqual(
            result["current_stage"],
            "destination_feasibility",
        )

        self.assertEqual(
            result["destination_feasibility"]["status"],
            "potentially_infeasible",
        )

        self.save.assert_called_once()

    def test_uncertain_pauses(self):

        self.assessment_status = "uncertain"

        result = self.submit()

        self.assertEqual(
            result["workflow_status"],
            "waiting_for_user",
        )

        self.assertEqual(
            result["destination_feasibility"]["status"],
            "uncertain",
        )

    def test_provider_failure_rolls_back(self):

        self.assessment_error = TimeoutError()

        self.assert_rejected(503)

    def test_saved_response_includes_assessment(self):

        self.submit()

        result = trips.build_destination_response(
            self.trip_id,
            self.state,
        )

        self.assertEqual(
            result["destination_feasibility"]["status"],
            "preliminarily_feasible",
        )

        self.assertEqual(
            result["travel_details"]["end_date"],
            "2027-01-19",
        )

    # ==================================================
    # GEOGRAPHICAL VALIDATION TESTS
    # ==================================================

    def test_invalid_departure_country(self):

        self.assert_rejected(
            422,
            departure_country_code="GB",
        )

        self.agent.assert_not_called()

    def test_invalid_departure_city(self):

        self.assert_rejected(
            422,
            departure_city="Mumbai",
        )

        self.agent.assert_not_called()

    def test_missing_geoname_id(self):

        payload = self.payload.copy()

        payload.pop("departure_geoname_id")

        with self.assertRaises(ValidationError):
            TravelDetailsSubmission(**payload)

    def test_invalid_geoname_id(self):

        for invalid_id in (
            0,
            -1,
            "1259229",
            True,
        ):

            with self.subTest(
                geoname_id=invalid_id
            ):

                with self.assertRaises(ValidationError):
                    TravelDetailsSubmission(
                        **(
                            self.payload
                            | {
                                "departure_geoname_id":
                                    invalid_id
                            }
                        )
                    )

    def test_location_provider_failure(self):

        original_request = (
            self.state["workflow"]
            .pending_user_input
        )

        self.location_error = LocationServiceError(
            "Provider unavailable."
        )

        self.assert_rejected(503)

        self.agent.assert_not_called()

        self.assertEqual(
            self.state["workflow"].pending_user_input,
            original_request,
        )

    def test_location_provider_failure_can_retry(self):

        self.location_error = LocationServiceError(
            "Provider unavailable."
        )

        self.assert_rejected(503)

        self.agent.assert_not_called()

        self.location_error = None

        result = self.submit()

        self.assertEqual(
            result["travel_details"]["departure_geoname_id"],
            1259229,
        )

        self.save.assert_called_once()

    def test_verified_location_is_canonical(self):

        result = self.submit(
            departure_city="pune"
        )

        self.assertEqual(
            result["travel_details"]["departure_city"],
            "Pune",
        )

        self.assertEqual(
            result["travel_details"]["departure_country_code"],
            "IN",
        )

    def test_stale_request_skips_location_lookup(self):

        self.assert_rejected(
            409,
            request_id=uuid4(),
        )

        self.location_lookup.assert_not_called()
        self.agent.assert_not_called()


# ======================================================
# TRAVEL STATE PERSISTENCE TESTS
# ======================================================

class TestTravelStatePersistence(unittest.TestCase):

    setUp = TestTravelDetailsAPI.setUp
    assess = TestTravelDetailsAPI.assess
    submit = TestTravelDetailsAPI.submit
    assert_rejected = TestTravelDetailsAPI.assert_rejected

    def persist(self):
        """Exercise the real JSONB serialization helpers."""

        import json

        trips.save_travel_state(
            self.trip,
            self.state,
            self.db,
        )

        self.trip.planning_state = json.loads(
            json.dumps(self.trip.planning_state)
        )

        return trips.load_travel_state(
            self.trip
        )

    def test_pending_request_round_trip(self):

        restored = self.persist()

        self.assertEqual(
            restored["workflow"],
            self.state["workflow"],
        )

        self.assertEqual(
            restored["custom_destination"],
            self.state["custom_destination"],
        )

        self.assertEqual(
            restored["destination_exploration"],
            self.state["destination_exploration"],
        )

    def test_feasible_round_trip(self):

        expected = self.submit()

        restored = self.persist()

        self.assertEqual(
            trips.build_destination_response(
                self.trip_id,
                restored,
            ),
            expected,
        )

        self.assertEqual(
            restored["selected_destination"],
            self.state["selected_destination"],
        )

    def test_paused_round_trip(self):

        self.assessment_status = (
            "potentially_infeasible"
        )

        expected = self.submit()

        restored = self.persist()

        self.assertEqual(
            trips.build_destination_response(
                self.trip_id,
                restored,
            ),
            expected,
        )

        self.assertIsNotNone(
            restored["workflow"].pending_user_input
        )

    def test_duplicate_after_restore(self):

        self.submit()

        self.state = self.persist()

        self.assert_rejected(409)

        self.agent.assert_not_called()

    def test_wrong_owner_state_rejected(self):

        self.persist()

        self.trip.user_id = uuid4()

        with self.assertRaises(HTTPException) as caught:

            trips.load_travel_state(
                self.trip
            )

        self.assertEqual(
            caught.exception.status_code,
            500,
        )

    def test_get_restores_without_agent_execution(self):

        expected = self.submit()

        self.persist()

        with (
            patch.object(
                trips,
                "get_owned_trip",
                return_value=self.trip,
            ),

            patch.object(
                trips,
                "assess_destination_feasibility",
            ) as agent,
        ):

            actual = trips.get_destinations(
                self.trip_id,
                self.db,
                self.user,
            )

        self.assertEqual(
            actual,
            expected,
        )

        agent.assert_not_called()

    def test_geoname_id_round_trip(self):

        self.submit()

        restored = self.persist()

        self.assertEqual(
            restored["travel_details"].departure_geoname_id,
            1259229,
        )

        self.assertEqual(
            restored["travel_details"].departure_city,
            "Pune",
        )

        self.assertEqual(
            restored["travel_details"].departure_country_code,
            "IN",
        )

    def test_legacy_state_without_geoname_id(self):

        self.persist()

        self.trip.planning_state["travel_details"].pop(
            "departure_geoname_id",
            None,
        )

        restored = trips.load_travel_state(
            self.trip
        )

        self.assertIsNone(
            restored["travel_details"].departure_geoname_id
        )


if __name__ == "__main__":
    unittest.main()