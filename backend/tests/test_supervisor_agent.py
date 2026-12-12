import unittest

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import Mock, patch
from uuid import uuid4

from app.schemas.planning import TravelDetails
from app.schemas.destination import CustomDestinationInput, DestinationRecommendationBatch, DestinationExplorationState, DestinationRecommendation, DestinationRecommendations, DestinationIdentity, DestinationFeasibilityResult
from app.schemas.transport import TransportRecommendations
from app.schemas.accommodation import AccommodationRecommendations
from app.schemas.research import TravelResearch
from app.schemas.booking import HumanApproval
from app.schemas.supervisor import SupervisorDecision

from app.schemas.common import DataSource, TravelPrice
from app.schemas.transport import TransportOption, TransportSegment
from app.schemas.accommodation import AccommodationOption
from app.schemas.budget import BudgetAllocation, BudgetBreakdown
from app.schemas.itinerary import TravelItinerary, DailyItinerary, ItineraryActivity

from app.agents.supervisor import (
    validate_optimized_plan,
    validate_itinerary_consistency,
)
from app.workflows.state import initialize_travel_state

from app.agents.supervisor import (
    SupervisorExplanation,
    analyze_travel_state,
    get_available_agents,
    get_missing_state_fields,
    get_missing_user_information,
    get_missing_travel_details,
    normalize_travel_details,
    has_agent_output,
    is_agent_ready,
    is_current_approval,
    select_next_action,
    validate_destination_selection,
    validate_supervisor_decision,
    generate_supervisor_explanation,
    update_workflow_metadata,
    supervisor_agent,
)


def record_history(state, recommendations):
    now = datetime.now(timezone.utc)
    state["destination_exploration"] = DestinationExplorationState(
        recommendation_history=[DestinationRecommendationBatch(
            batch_id=uuid4(), input_revision=1, batch_number=1,
            planning_input=state["planning_input"], recommendations=recommendations,
            generated_at=now)], generation_count=1, generation_attempts=1,
        total_generation_attempts=1, last_generation_at=now)


def record_feasibility(state, status="preliminarily_feasible"):
    details = normalize_travel_details(state)
    state["destination_feasibility"] = DestinationFeasibilityResult(
        destination=DestinationIdentity.from_recommendation(state["selected_destination"]),
        input_revision=state["destination_exploration"].input_revision,
        planning_input=state["planning_input"], departure_city=details.departure_city,
        departure_country_code=details.departure_country_code, travellers=details.travellers,
        start_date=details.start_date, end_date=details.end_date, status=status,
        estimated_budget_inr=Decimal("40000"), reason="Test assessment",
        assessed_at=datetime.now(timezone.utc))


class TestSupervisorAgent(unittest.TestCase):

    def setUp(self) -> None:
        """Prepare an independent travel planning state."""

        self.state = initialize_travel_state(
            budget=150000,
            duration_days=10,
            trip_id=uuid4(),
            user_id=uuid4(),
        )

        self.destination = DestinationRecommendation(
            destination="Goa",
            country="India",
            country_code="IN",
            state="Goa",
            trip_type="domestic",
            duration_days=10,
            estimated_budget_inr=80000,
            local_currency="INR",
            visa_required=None,
            passport_required=None,
            highlights=["Beaches", "Local cuisine"],
            reason="Artificial destination for Supervisor testing.",
        )

    def add_recommendations(self) -> None:
        """Populate artificial destination recommendations."""

        self.state["destination_recommendations"] = DestinationRecommendations(
            recommendations=[self.destination],
        )
        record_history(self.state, [self.destination])

    def select_destination(self) -> None:
        """Simulate a valid user destination selection."""

        self.add_recommendations()
        self.state["selected_destination"] = self.destination

    def add_travel_details(self) -> None:
        """Populate artificial travel details."""

        self.select_destination()

        self.state["travel_details"] = TravelDetails(
            departure_city="Pune",
            departure_country_code="IN",
            start_date=date(2027, 1, 10),
            end_date=date(2027, 1, 19),
            travellers=2,
        )

    def add_approval(self, **changes) -> None:
        """Populate an artificial approval record for validation tests."""

        now = datetime.now(timezone.utc)

        self.state["plan_hash"] = "a" * 64
        self.state["plan_version"] = 1

        data = {
            "approval_id": uuid4(),
            "trip_id": self.state["workflow"].trip_id,
            "user_id": self.state["workflow"].user_id,
            "plan_version": 1,
            "plan_hash": "a" * 64,
            "status": "approved",
            "requested_at": now - timedelta(minutes=5),
            "decided_at": now - timedelta(minutes=1),
            "expires_at": now + timedelta(hours=1),
        }

        data.update(changes)

        self.state["approval"] = HumanApproval(**data)

    # State analysis tests

    def test_initial_state_analysis(self) -> None:
        analysis = analyze_travel_state(self.state)

        self.assertEqual(analysis.workflow_status, "pending")
        self.assertFalse(analysis.has_selected_destination)
        self.assertFalse(analysis.has_budget_allocation)

    def test_initial_available_agents(self) -> None:
        self.assertEqual(get_available_agents(self.state), ("destination",))

    def test_destination_agent_ready(self) -> None:
        self.assertTrue(is_agent_ready(self.state, "destination"))

    def test_transport_agent_not_ready(self) -> None:
        self.assertFalse(is_agent_ready(self.state, "transport"))

    def test_missing_transport_dependency(self) -> None:
        missing = get_missing_state_fields(self.state, "transport")

        self.assertIn("selected_destination", missing)

    def test_missing_agent_output(self) -> None:
        self.assertFalse(has_agent_output(self.state, "destination"))

    def test_available_agent_output(self) -> None:
        self.add_recommendations()

        self.assertTrue(has_agent_output(self.state, "destination"))

    def test_generated_agent_not_available(self) -> None:
        self.add_recommendations()

        self.assertNotIn("destination", get_available_agents(self.state))

    # Missing information tests

    def test_no_premature_information_request(self) -> None:
        self.assertEqual(get_missing_user_information(self.state), ())

    def test_destination_selection_required(self) -> None:
        self.add_recommendations()

        self.assertEqual(
            get_missing_user_information(self.state),
            ("destination_action",),
        )

    def test_missing_travel_details(self) -> None:
        self.select_destination()

        self.assertEqual(
            get_missing_travel_details(self.state),
            (
                "departure_city",
                "departure_country_code",
                "start_date",
                "travellers",
            ),
        )

    def test_complete_travel_details(self) -> None:
        self.add_travel_details()

        self.assertEqual(get_missing_travel_details(self.state), ())

    def test_end_date_calculation(self) -> None:
        self.state["travel_details"] = TravelDetails(
            start_date=date(2027, 1, 10),
        )

        details = normalize_travel_details(self.state)

        self.assertEqual(details.end_date, date(2027, 1, 19))

    def test_start_date_calculation(self) -> None:
        self.state["travel_details"] = TravelDetails(
            end_date=date(2027, 1, 19),
        )

        details = normalize_travel_details(self.state)

        self.assertEqual(details.start_date, date(2027, 1, 10))

    def test_inconsistent_travel_duration(self) -> None:
        self.state["travel_details"] = TravelDetails(
            start_date=date(2027, 1, 10),
            end_date=date(2027, 1, 12),
        )

        with self.assertRaises(ValueError):
            normalize_travel_details(self.state)

    def test_normalization_does_not_mutate_state(self) -> None:
        self.state["travel_details"] = TravelDetails(
            start_date=date(2027, 1, 10),
        )

        normalize_travel_details(self.state)

        self.assertIsNone(self.state["travel_details"].end_date)

    # Routing tests

    def test_initial_destination_decision(self) -> None:
        decision = select_next_action(self.state)

        self.assertEqual(decision.action, "execute_agent")
        self.assertEqual(decision.next_agent, "destination")

    def test_destination_selection_decision(self) -> None:
        self.add_recommendations()

        decision = select_next_action(self.state)

        self.assertEqual(decision.action, "request_user_input")
        self.assertEqual(decision.next_stage, "destination_selection")

    def test_travel_details_decision(self) -> None:
        self.select_destination()

        decision = select_next_action(self.state)

        self.assertEqual(decision.next_stage, "travel_details")

    def test_transport_agent_decision(self) -> None:
        self.add_travel_details()
        record_feasibility(self.state)

        decision = select_next_action(self.state)

        self.assertEqual(decision.next_agent, "transport")

    def test_empty_destination_recommendations(self) -> None:
        self.state["destination_recommendations"] = DestinationRecommendations(
            recommendations=[],
        )

        decision = select_next_action(self.state)

        # self.assertEqual(decision.action, "fail")
        self.assertEqual(decision.action,"request_user_input",)

        self.assertEqual( decision.next_stage, "destination_selection",)

        self.assertEqual(decision.required_fields,["destination_action"],)

    def test_empty_transport_recommendations(self) -> None:
        self.add_travel_details()
        record_feasibility(self.state)

        self.state["transport_recommendations"] = TransportRecommendations()

        decision = select_next_action(self.state)

        self.assertEqual(decision.action, "fail")
        self.assertEqual(decision.next_stage, "transport_search")

    def test_invalid_dates_request_correction(self) -> None:
        self.add_travel_details()

        self.state["travel_details"] = TravelDetails(
            departure_city="Pune",
            departure_country_code="IN",
            start_date=date(2027, 1, 10),
            end_date=date(2027, 1, 12),
            travellers=2,
        )

        decision = select_next_action(self.state)

        self.assertEqual(decision.action, "request_user_input")
        self.assertEqual(decision.required_fields, ["start_date", "end_date"])

    def test_missing_feasibility_routes_to_assessment(self):
        self.add_travel_details()
        update = supervisor_agent(self.state)
        self.assertEqual(update["supervisor_decision"].action, "assess_destination_feasibility")
        self.assertEqual(update["workflow"].status, "running")

    def test_non_feasible_assessment_pauses(self):
        self.add_travel_details()
        for status in ("potentially_infeasible", "uncertain"):
            record_feasibility(self.state, status)
            update = supervisor_agent(self.state)
            self.assertEqual(update["workflow"].status, "waiting_for_user")
            self.assertEqual(update["supervisor_decision"].required_fields, ["destination_feasibility"])

    def test_stale_assessment_clears_downstream(self):
        self.add_travel_details()
        record_feasibility(self.state)
        self.state["travel_details"] = self.state["travel_details"].model_copy(update={"travellers": 3})
        self.state["plan_hash"] = "a" * 64
        update = supervisor_agent(self.state)
        self.assertEqual(update["supervisor_decision"].action, "assess_destination_feasibility")
        self.assertIsNone(update["plan_hash"])
        self.assertEqual(self.state["plan_hash"], "a" * 64)
        self.assertNotIn("destination_feasibility", update["workflow"].completed_stages)

    def test_custom_destination_before_resolution(self):
        self.add_travel_details()
        self.state["selected_destination"] = None
        self.state["custom_destination"] = CustomDestinationInput(destination="Goa", country_code="IN")
        self.assertEqual(select_next_action(self.state).action, "assess_destination_feasibility")

    def test_custom_destination_resolved(self):
        self.add_travel_details()
        self.state["custom_destination"] = CustomDestinationInput(destination=" GOA ", country_code="IN")
        self.state["selected_destination"] = self.destination.model_copy(update={"estimated_budget_inr": 40000})
        record_feasibility(self.state)
        self.assertEqual(select_next_action(self.state).next_agent, "transport")

    def test_earlier_active_batch_selection(self):
        self.select_destination()
        self.state["destination_recommendations"] = DestinationRecommendations(recommendations=[])
        validate_destination_selection(self.state)

    def test_invalid_dates_pause_without_failure(self):
        self.add_travel_details()
        self.state["travel_details"] = self.state["travel_details"].model_copy(update={"end_date": date(2027, 1, 12)})
        update = supervisor_agent(self.state)
        self.assertEqual(update["workflow"].status, "waiting_for_user")
        self.assertNotIn("travel_details", update["workflow"].completed_stages)

    # Destination and routing safety tests

    def test_valid_destination_selection(self) -> None:
        self.select_destination()

        validate_destination_selection(self.state)

    def test_destination_not_in_recommendations(self) -> None:
        self.select_destination()

        self.state["selected_destination"] = self.destination.model_copy(
            update={"destination": "Unknown destination"},
        )

        with self.assertRaises(ValueError):
            validate_destination_selection(self.state)

    def test_destination_over_budget(self) -> None:
        expensive_destination = self.destination.model_copy(
            update={"estimated_budget_inr": 200000},
        )

        self.state["destination_recommendations"] = DestinationRecommendations(
            recommendations=[expensive_destination],
        )

        self.state["selected_destination"] = expensive_destination

        with self.assertRaises(ValueError):
            validate_destination_selection(self.state)

    def test_destination_duration_mismatch(self) -> None:
        wrong_duration = self.destination.model_copy(
            update={"duration_days": 20},
        )

        self.state["destination_recommendations"] = DestinationRecommendations(
            recommendations=[wrong_duration],
        )

        self.state["selected_destination"] = wrong_duration

        with self.assertRaises(ValueError):
            validate_destination_selection(self.state)

    def test_valid_supervisor_decision(self) -> None:
        decision = select_next_action(self.state)

        validate_supervisor_decision(self.state, decision)

    def test_premature_hotel_execution(self) -> None:
        decision = SupervisorDecision(
            action="execute_agent",
            next_agent="hotel",
            next_stage="accommodation_search",
            reason="Execute hotel search prematurely.",
        )

        with self.assertRaises(ValueError):
            validate_supervisor_decision(self.state, decision)

    def test_incorrect_agent_stage(self) -> None:
        decision = SupervisorDecision(
            action="execute_agent",
            next_agent="destination",
            next_stage="transport_search",
            reason="Invalid agent stage.",
        )

        with self.assertRaises(ValueError):
            validate_supervisor_decision(self.state, decision)

    def test_premature_workflow_completion(self) -> None:
        decision = SupervisorDecision(
            action="complete",
            next_stage="completed",
            reason="Complete without approval.",
        )

        with self.assertRaises(ValueError):
            validate_supervisor_decision(self.state, decision)

    # Approval validation tests

    def test_missing_approval(self) -> None:
        self.assertFalse(is_current_approval(self.state))

    def test_valid_current_approval(self) -> None:
        self.add_approval()

        self.assertTrue(is_current_approval(self.state))

    def test_approval_wrong_user(self) -> None:
        self.add_approval(user_id=uuid4())

        self.assertFalse(is_current_approval(self.state))

    def test_approval_wrong_trip(self) -> None:
        self.add_approval(trip_id=uuid4())

        self.assertFalse(is_current_approval(self.state))

    def test_approval_wrong_plan_version(self) -> None:
        self.add_approval(plan_version=2)

        self.assertFalse(is_current_approval(self.state))

    def test_approval_wrong_plan_hash(self) -> None:
        self.add_approval(plan_hash="b" * 64)

        self.assertFalse(is_current_approval(self.state))

    def test_expired_approval(self) -> None:
        self.add_approval()

        future = datetime.now(timezone.utc) + timedelta(hours=2)

        self.assertFalse(is_current_approval(self.state, now=future))

    def test_revoked_approval(self) -> None:
        self.add_approval(status="revoked")

        self.assertFalse(is_current_approval(self.state))

    # Supervisor execution tests

    def test_supervisor_initial_execution(self) -> None:
        update = supervisor_agent(self.state)

        self.assertEqual(update["workflow"].status, "running")
        self.assertEqual(
            update["supervisor_decision"].next_agent,
            "destination",
        )

    def test_supervisor_progress(self) -> None:
        update = supervisor_agent(self.state)

        self.assertEqual(update["workflow"].progress_percentage, 8.33)

    def test_supervisor_preserves_identifiers(self) -> None:
        update = supervisor_agent(self.state)

        self.assertEqual(
            update["workflow"].workflow_id,
            self.state["workflow"].workflow_id,
        )

        self.assertEqual(
            update["workflow"].user_id,
            self.state["workflow"].user_id,
        )

    def test_supervisor_does_not_mutate_workflow(self) -> None:
        supervisor_agent(self.state)

        self.assertEqual(self.state["workflow"].status, "pending")

    def test_supervisor_waiting_for_destination(self) -> None:
        self.add_recommendations()

        update = supervisor_agent(self.state)

        self.assertEqual(update["workflow"].status, "waiting_for_user")
        self.assertEqual(
            update["workflow"].pending_user_input.required_fields,
            ["destination_action"],
        )

    def test_supervisor_preserves_waiting_request(self) -> None:
        self.add_recommendations()

        first_update = supervisor_agent(self.state)
        self.state.update(first_update)

        second_update = supervisor_agent(self.state)

        self.assertEqual(second_update["supervisor_decision"].action, "wait")

        self.assertEqual(
            first_update["workflow"].pending_user_input.request_id,
            second_update["workflow"].pending_user_input.request_id,
        )

    def test_supervisor_failure_update(self) -> None:
        """Verify that a genuine validation failure is recorded."""

        with patch(
            "app.agents.supervisor.validate_supervisor_decision",
            side_effect=ValueError("Artificial validation failure."),
        ):
            update = supervisor_agent(self.state)

        self.assertEqual(update["workflow"].status, "failed")
        self.assertIsNotNone(update["workflow"].active_error)


    def test_supervisor_no_automatic_booking(self) -> None:
        update = supervisor_agent(self.state)

        self.assertNotIn("hotel_bookings", update)
        self.assertEqual(self.state["hotel_bookings"], [])

    def test_supervisor_no_automatic_approval(self) -> None:
        update = supervisor_agent(self.state)

        self.assertNotIn("approval", update)
        self.assertIsNone(self.state["approval"])

    def test_cancelled_workflow(self) -> None:
        self.state["workflow"] = update_workflow_metadata(
            self.state["workflow"],
            status="cancelled",
        )

        update = supervisor_agent(self.state)

        self.assertEqual(update["supervisor_decision"].action, "cancel")

    def test_supervisor_preserves_budget(self) -> None:
        supervisor_agent(self.state)

        self.assertEqual(
            self.state["planning_input"].budget,
            Decimal("150000"),
        )

    # Optional LLM explanation tests

    @patch("app.core.llm.get_structured_llm")
    def test_llm_explanation_success(self, mock_factory) -> None:
        decision = select_next_action(self.state)

        mock_llm = Mock()

        mock_llm.invoke.return_value = SupervisorExplanation(
            explanation="We will first find suitable destinations.",
        )

        mock_factory.return_value = mock_llm

        result = generate_supervisor_explanation(decision)

        self.assertEqual(
            result,
            "We will first find suitable destinations.",
        )

    @patch("app.core.llm.get_structured_llm")
    def test_llm_explanation_failure(self, mock_factory) -> None:
        decision = select_next_action(self.state)

        mock_factory.side_effect = TimeoutError("Artificial timeout")

        result = generate_supervisor_explanation(decision)

        self.assertEqual(result, decision.reason)

    @patch("app.core.llm.get_structured_llm")
    def test_invalid_llm_explanation(self, mock_factory) -> None:
        decision = select_next_action(self.state)

        mock_llm = Mock()

        mock_llm.invoke.return_value = {
            "explanation": "",
            "action": "complete",
        }

        mock_factory.return_value = mock_llm

        result = generate_supervisor_explanation(decision)

        self.assertEqual(result, decision.reason)

    @patch("app.core.llm.get_structured_llm")
    def test_deterministic_supervisor_does_not_call_llm(self, mock_factory) -> None:
        supervisor_agent(self.state)

        mock_factory.assert_not_called()


class TestAdvancedSupervisorRouting(unittest.TestCase):

    def setUp(self) -> None:
        """Prepare a complete artificial travel search state."""

        self.state = initialize_travel_state(
            budget=50000,
            duration_days=3,
            trip_id=uuid4(),
            user_id=uuid4(),
        )

        destination = DestinationRecommendation(
            destination="Goa",
            country="India",
            country_code="IN",
            trip_type="domestic",
            duration_days=3,
            estimated_budget_inr=40000,
            local_currency="INR",
            highlights=["Beaches"],
            reason="Artificial testing destination.",
        )

        self.state["destination_recommendations"] = DestinationRecommendations(
            recommendations=[destination],
        )

        self.state["selected_destination"] = destination
        record_history(self.state, [destination])

        self.state["travel_details"] = TravelDetails(
            departure_city="Pune",
            departure_country_code="IN",
            start_date=date(2027, 1, 10),
            end_date=date(2027, 1, 12),
            travellers=2,
        )


        self.state["destination_feasibility"] = DestinationFeasibilityResult(
            destination=DestinationIdentity.from_recommendation(
                destination
            ),
            input_revision=self.state[
                "destination_exploration"
            ].input_revision,
            planning_input=self.state["planning_input"],
            departure_city="Pune",
            departure_country_code="IN",
            start_date=date(2027, 1, 10),
            end_date=date(2027, 1, 12),
            travellers=2,
            status="preliminarily_feasible",
            estimated_budget_inr=Decimal("40000"),
            reason="Artificial feasibility assessment for testing.",
            assumptions=[
                "Artificial travel costs used for automated testing."
            ],
            warnings=[],
            assessed_at=datetime.now(timezone.utc),
        )
                
        self.source = DataSource(
            source_type="mock",
            provider="Test provider",
        )

        self.transport = TransportOption(
            option_id="transport-outbound",
            transport_mode="train",
            journey_type="outbound",
            segments=[
                TransportSegment(
                    operator="Test operator",
                    departure_city="Pune",
                    arrival_city="Goa",
                ),
            ],
            travellers=2,
            total_price=TravelPrice(
                amount=2500,
                currency="INR",
                price_type="mock",
            ),
            source=self.source,
        )

        self.return_transport = TransportOption(
            option_id="transport-return",
            transport_mode="train",
            journey_type="return",
            segments=[
                TransportSegment(
                    operator="Test operator",
                    departure_city="Goa",
                    arrival_city="Pune",
                ),
            ],
            travellers=2,
            total_price=TravelPrice(
                amount=2500,
                currency="INR",
                price_type="mock",
            ),
            source=self.source,
        )

        self.hotel = AccommodationOption(
            option_id="hotel-1",
            hotel_name="Artificial test hotel",
            city="Goa",
            country_code="IN",
            check_in=date(2027, 1, 10),
            check_out=date(2027, 1, 12),
            nights=2,
            travellers=2,
            rooms=1,
            total_price=TravelPrice(
                amount=10000,
                currency="INR",
                price_type="mock",
            ),
            source=self.source,
        )

        self.state["transport_recommendations"] = TransportRecommendations(
            options=[self.transport, self.return_transport],
        )

    def add_hotel_options(self) -> None:
        self.state["accommodation_recommendations"] = AccommodationRecommendations(
            options=[self.hotel],
        )

    def add_research(self) -> None:
        self.add_hotel_options()

        self.state["research"] = TravelResearch(
            destination="Goa",
            country="India",
            country_code="IN",
            status="partial",
            assumptions=["Artificial research for automated testing."],
        )

    def add_budget(self) -> None:
        self.add_research()

        self.state["selected_transport"] = [
            self.transport,
            self.return_transport,
        ]

        self.state["selected_accommodation"] = [self.hotel]

        self.state["budget_allocation"] = BudgetAllocation(
            total_budget=50000,
            duration_days=3,
            travellers=2,
            price_type="mock",
            breakdown=BudgetBreakdown(
                transportation=5000,
                accommodation=10000,
                food=6000,
                activities=5000,
                local_transportation=4000,
                emergency_reserve=5000,
            ),
        )

    def add_itinerary(self) -> None:
        self.add_budget()

        days = []

        for day_number in range(1, 4):
            travel_date = date(2027, 1, 10) + timedelta(days=day_number - 1)

            days.append(
                DailyItinerary(
                    day_number=day_number,
                    travel_date=travel_date,
                    title=f"Day {day_number}",
                    summary="Artificial itinerary day.",
                    city="Goa",
                    country_code="IN",
                    activities=[
                        ItineraryActivity(
                            activity_id=f"activity-{day_number}",
                            title="Artificial activity",
                            description="Activity for automated testing.",
                            location="Goa",
                            activity_type="sightseeing",
                            estimated_cost_inr=0,
                            cost_status="free",
                            price_type="mock",
                        ),
                    ],
                )
            )

        self.state["itinerary"] = TravelItinerary(
            destination="Goa",
            country="India",
            country_code="IN",
            duration_days=3,
            travellers=2,
            start_date=date(2027, 1, 10),
            end_date=date(2027, 1, 12),
            days=days,
        )

    def add_plan_hash(self) -> None:
        self.add_itinerary()

        # Artificial hash for testing only.
        self.state["plan_hash"] = "a" * 64

    def add_approval(self, status="approved") -> None:
        self.add_plan_hash()

        now = datetime.now(timezone.utc)

        self.state["approval"] = HumanApproval(
            approval_id=uuid4(),
            trip_id=self.state["workflow"].trip_id,
            user_id=self.state["workflow"].user_id,
            plan_version=1,
            plan_hash="a" * 64,
            status=status,
            requested_at=now - timedelta(minutes=5),
            decided_at=now - timedelta(minutes=1),
            feedback="Change the accommodation."
            if status == "modification_requested" else None,
        )

    def test_hotel_agent_routing(self) -> None:
        decision = select_next_action(self.state)

        self.assertEqual(decision.next_agent, "hotel")

    def test_research_agent_routing(self) -> None:
        self.add_hotel_options()

        decision = select_next_action(self.state)

        self.assertEqual(decision.next_agent, "research")

    def test_budget_agent_routing(self) -> None:
        self.add_research()

        decision = select_next_action(self.state)

        self.assertEqual(decision.next_agent, "budget")

    def test_itinerary_agent_routing(self) -> None:
        self.add_budget()

        decision = select_next_action(self.state)

        self.assertEqual(decision.next_agent, "itinerary")

    def test_plan_consolidation_routing(self) -> None:
        self.add_itinerary()

        decision = select_next_action(self.state)

        self.assertEqual(decision.action, "consolidate_plan")

    def test_human_approval_routing(self) -> None:
        self.add_plan_hash()

        decision = select_next_action(self.state)

        self.assertEqual(decision.action, "request_approval")

    def test_approved_plan_routing(self) -> None:
        self.add_approval()

        decision = select_next_action(self.state)

        self.assertEqual(decision.action, "complete")

    def test_rejected_plan_routing(self) -> None:
        self.add_approval(status="rejected")

        decision = select_next_action(self.state)

        self.assertEqual(decision.action, "cancel")

    def test_modification_requested_routing(self) -> None:
        self.add_approval(status="modification_requested")

        decision = select_next_action(self.state)

        self.assertEqual(decision.action, "replan")

    def test_valid_optimized_plan(self) -> None:
        self.add_budget()

        validate_optimized_plan(self.state)

    def test_duplicate_transport_selection(self) -> None:
        self.add_budget()

        self.state["selected_transport"] = [
            self.transport,
            self.transport,
        ]

        with self.assertRaises(ValueError):
            validate_optimized_plan(self.state)

    def test_invalid_transport_selection(self) -> None:
        self.add_budget()

        self.state["selected_transport"] = [
            self.transport.model_copy(
                update={"option_id": "unknown-option"},
            ),
        ]

        with self.assertRaises(ValueError):
            validate_optimized_plan(self.state)

    def test_over_budget_allocation(self) -> None:
        self.add_budget()

        allocation = self.state["budget_allocation"]

        breakdown = allocation.breakdown.model_copy(
            update={"food": Decimal("50000")},
        )

        self.state["budget_allocation"] = allocation.model_copy(
            update={"breakdown": breakdown},
        )

        decision = select_next_action(self.state)

        self.assertEqual(decision.action, "fail")

    def test_valid_itinerary(self) -> None:
        self.add_itinerary()

        validate_itinerary_consistency(self.state)

    def test_itinerary_destination_mismatch(self) -> None:
        self.add_itinerary()

        self.state["itinerary"] = self.state["itinerary"].model_copy(
            update={"destination": "Incorrect destination"},
        )

        with self.assertRaises(ValueError):
            validate_itinerary_consistency(self.state)

    def test_complete_approved_workflow(self) -> None:
        self.add_approval()

        update = supervisor_agent(self.state)

        self.assertEqual(update["workflow"].status, "completed")
        self.assertEqual(update["workflow"].progress_percentage, 100.0)

    def test_complete_workflow_does_not_book(self) -> None:
        self.add_approval()

        update = supervisor_agent(self.state)

        self.assertEqual(
            update["workflow"].status,
            "completed",
        )

        self.assertNotIn("hotel_bookings", update)
        self.assertEqual(self.state["hotel_bookings"], [])

    def test_approval_pause(self) -> None:
        self.add_plan_hash()

        update = supervisor_agent(self.state)

        self.assertEqual(update["workflow"].status, "waiting_for_user")

        self.assertEqual(
            update["workflow"].pending_user_input.required_fields,
            ["approval_decision"],
        )



if __name__ == "__main__":
    unittest.main(verbosity=2)