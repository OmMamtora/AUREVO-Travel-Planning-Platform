import unittest

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from pydantic import ValidationError

from app.schemas.workflow import (
    WorkflowError,
    RetryInformation,
    AgentExecution,
    UserInputRequest,
    WorkflowMetadata,
)


class TestWorkflowSchema(unittest.TestCase):

    def setUp(self) -> None:
        """Prepare artificial workflow execution data."""

        self.now = datetime(2027, 1, 10, 10, tzinfo=timezone.utc)

        self.error_data = {
            "error_id": uuid4(),
            "error_code": "API_TIMEOUT",
            "category": "timeout",
            "message": "External service timed out.",
            "stage": "transport_search",
            "agent": "transport",
            "retryable": True,
            "occurred_at": self.now,
        }

        self.agent_data = {
            "execution_id": uuid4(),
            "agent": "transport",
            "stage": "transport_search",
            "status": "pending",
        }

        self.input_data = {
            "request_id": uuid4(),
            "stage": "travel_details",
            "required_fields": ["departure_city", "start_date", "travellers"],
            "message": "Please provide your travel details.",
            "reason": "Required for transport and hotel searches.",
            "requested_at": self.now,
        }

        self.workflow_data = {
            "workflow_id": uuid4(),
            "trip_id": uuid4(),
            "user_id": uuid4(),
            "status": "pending",
            "current_stage": "initialization",
            "planned_stages": [
                "destination_recommendation",
                "destination_selection",
                "travel_details",
                "transport_search",
            ],
            "created_at": self.now,
            "updated_at": self.now,
        }

    def test_valid_workflow_error(self) -> None:
        """Verify that valid workflow errors are accepted."""

        error = WorkflowError(**self.error_data)

        self.assertEqual(error.category, "timeout")
        self.assertTrue(error.retryable)

    def test_invalid_error_category(self) -> None:
        """Verify that unsupported error categories are rejected."""

        self.error_data["category"] = "invalid"

        with self.assertRaises(ValidationError):
            WorkflowError(**self.error_data)

    def test_error_timestamp_without_timezone(self) -> None:
        """Verify that error timestamps require timezone information."""

        self.error_data["occurred_at"] = datetime(2027, 1, 10)

        with self.assertRaises(ValidationError):
            WorkflowError(**self.error_data)

    def test_default_retry_information(self) -> None:
        """Verify the default retry configuration."""

        retry = RetryInformation()

        self.assertEqual(retry.attempts, 0)
        self.assertEqual(retry.remaining_retries, 2)
        self.assertFalse(retry.can_retry)

    def test_retry_after_first_attempt(self) -> None:
        """Verify that retries remain available after the initial attempt."""

        retry = RetryInformation(attempts=1, max_retries=2, last_attempt_at=self.now)

        self.assertEqual(retry.remaining_retries, 2)
        self.assertTrue(retry.can_retry)

    def test_retry_limit_reached(self) -> None:
        """Verify that exhausted retry limits are detected."""

        retry = RetryInformation(attempts=3, max_retries=2, last_attempt_at=self.now)

        self.assertEqual(retry.remaining_retries, 0)
        self.assertFalse(retry.can_retry)

    def test_excessive_attempts(self) -> None:
        """Verify that attempts cannot exceed the configured limit."""

        with self.assertRaises(ValidationError):
            RetryInformation(attempts=4, max_retries=2, last_attempt_at=self.now)

    def test_attempt_without_timestamp(self) -> None:
        """Verify that execution attempts require timestamps."""

        with self.assertRaises(ValidationError):
            RetryInformation(attempts=1)

    def test_invalid_retry_schedule(self) -> None:
        """Verify that retry times must follow previous attempts."""

        with self.assertRaises(ValidationError):
            RetryInformation(
                attempts=1,
                last_attempt_at=self.now,
                next_retry_at=self.now - timedelta(minutes=1),
            )

    def test_pending_agent(self) -> None:
        """Verify that pending agents are accepted."""

        agent = AgentExecution(**self.agent_data)

        self.assertEqual(agent.status, "pending")
        self.assertIsNone(agent.execution_time_seconds)

    def test_running_agent_without_timestamp(self) -> None:
        """Verify that running agents require a start timestamp."""

        self.agent_data["status"] = "running"

        with self.assertRaises(ValidationError):
            AgentExecution(**self.agent_data)

    def test_running_agent(self) -> None:
        """Verify that running agent executions are accepted."""

        self.agent_data.update({
            "status": "running",
            "started_at": self.now,
        })

        agent = AgentExecution(**self.agent_data)

        self.assertEqual(agent.status, "running")

    def test_completed_agent(self) -> None:
        """Verify completed agent execution duration."""

        self.agent_data.update({
            "status": "completed",
            "started_at": self.now,
            "completed_at": self.now + timedelta(seconds=15),
        })

        agent = AgentExecution(**self.agent_data)

        self.assertEqual(agent.execution_time_seconds, 15.0)

    def test_failed_agent_without_error(self) -> None:
        """Verify that failed agents require error information."""

        self.agent_data.update({
            "status": "failed",
            "started_at": self.now,
            "completed_at": self.now,
        })

        with self.assertRaises(ValidationError):
            AgentExecution(**self.agent_data)

    def test_failed_agent_with_error(self) -> None:
        """Verify that valid failed agent executions are accepted."""

        self.agent_data.update({
            "status": "failed",
            "started_at": self.now,
            "completed_at": self.now,
            "error": self.error_data,
        })

        agent = AgentExecution(**self.agent_data)

        self.assertTrue(agent.error.retryable)

    def test_mismatched_agent_error(self) -> None:
        """Verify that agent errors belong to the correct execution."""

        self.error_data["agent"] = "hotel"

        self.agent_data.update({
            "status": "failed",
            "started_at": self.now,
            "completed_at": self.now,
            "error": self.error_data,
        })

        with self.assertRaises(ValidationError):
            AgentExecution(**self.agent_data)

    def test_skipped_agent_without_reason(self) -> None:
        """Verify that skipped agents require an explanation."""

        self.agent_data["status"] = "skipped"

        with self.assertRaises(ValidationError):
            AgentExecution(**self.agent_data)

    def test_valid_user_input_request(self) -> None:
        """Verify that additional user input requests are accepted."""

        request = UserInputRequest(**self.input_data)

        self.assertEqual(len(request.required_fields), 3)

    def test_empty_user_input_fields(self) -> None:
        """Verify that input requests require at least one field."""

        self.input_data["required_fields"] = []

        with self.assertRaises(ValidationError):
            UserInputRequest(**self.input_data)

    def test_duplicate_user_input_fields(self) -> None:
        """Verify that duplicate requested fields are rejected."""

        self.input_data["required_fields"] = ["travellers", "travellers"]

        with self.assertRaises(ValidationError):
            UserInputRequest(**self.input_data)

    def test_invalid_user_input_field(self) -> None:
        """Verify that unsupported input fields are rejected."""

        self.input_data["required_fields"] = ["credit_card_number"]

        with self.assertRaises(ValidationError):
            UserInputRequest(**self.input_data)

    def test_pending_workflow(self) -> None:
        """Verify that newly created workflows have zero progress."""

        workflow = WorkflowMetadata(**self.workflow_data)

        self.assertEqual(workflow.status, "pending")
        self.assertEqual(workflow.progress_percentage, 0.0)

    def test_running_workflow_progress(self) -> None:
        """Verify progress calculation from completed stages."""

        self.workflow_data.update({
            "status": "running",
            "started_at": self.now,
            "current_stage": "travel_details",
            "completed_stages": [
                "destination_recommendation",
                "destination_selection",
            ],
        })

        workflow = WorkflowMetadata(**self.workflow_data)

        self.assertEqual(workflow.progress_percentage, 50.0)

    def test_waiting_workflow_without_input(self) -> None:
        """Verify that waiting workflows require pending user input."""

        self.workflow_data.update({
            "status": "waiting_for_user",
            "started_at": self.now,
            "current_stage": "travel_details",
        })

        with self.assertRaises(ValidationError):
            WorkflowMetadata(**self.workflow_data)

    def test_waiting_workflow_with_input(self) -> None:
        """Verify that workflows can pause for additional information."""

        self.workflow_data.update({
            "status": "waiting_for_user",
            "started_at": self.now,
            "current_stage": "travel_details",
            "pending_user_input": self.input_data,
        })

        workflow = WorkflowMetadata(**self.workflow_data)

        self.assertEqual(workflow.status, "waiting_for_user")

    def test_mismatched_input_stage(self) -> None:
        """Verify that pending user input matches the current stage."""

        self.workflow_data.update({
            "status": "waiting_for_user",
            "started_at": self.now,
            "current_stage": "transport_search",
            "pending_user_input": self.input_data,
        })

        with self.assertRaises(ValidationError):
            WorkflowMetadata(**self.workflow_data)

    def test_duplicate_completed_stages(self) -> None:
        """Verify that duplicate stages cannot inflate progress."""

        self.workflow_data["completed_stages"] = [
            "destination_recommendation",
            "destination_recommendation",
        ]

        with self.assertRaises(ValidationError):
            WorkflowMetadata(**self.workflow_data)

    def test_unplanned_completed_stage(self) -> None:
        """Verify that completed stages belong to the planned workflow."""

        self.workflow_data["completed_stages"] = ["hotel_booking"]

        with self.assertRaises(ValidationError):
            WorkflowMetadata(**self.workflow_data)

    def test_completed_workflow(self) -> None:
        """Verify that finished workflows reach 100 percent progress."""

        self.workflow_data.update({
            "status": "completed",
            "current_stage": "completed",
            "started_at": self.now,
            "completed_at": self.now,
            "completed_stages": self.workflow_data["planned_stages"].copy(),
        })

        workflow = WorkflowMetadata(**self.workflow_data)

        self.assertEqual(workflow.progress_percentage, 100.0)

    def test_incomplete_workflow_marked_completed(self) -> None:
        """Verify that unfinished workflows cannot be marked completed."""

        self.workflow_data.update({
            "status": "completed",
            "current_stage": "completed",
            "started_at": self.now,
            "completed_at": self.now,
        })

        with self.assertRaises(ValidationError):
            WorkflowMetadata(**self.workflow_data)

    def test_failed_workflow_without_error(self) -> None:
        """Verify that failed workflows require an active error."""

        self.workflow_data.update({
            "status": "failed",
            "started_at": self.now,
            "completed_at": self.now,
        })

        with self.assertRaises(ValidationError):
            WorkflowMetadata(**self.workflow_data)

    def test_failed_workflow_with_error(self) -> None:
        """Verify that workflow failures can be recorded."""

        self.workflow_data.update({
            "status": "failed",
            "current_stage": "transport_search",
            "started_at": self.now,
            "completed_at": self.now,
            "active_error": self.error_data,
            "errors": [self.error_data],
        })

        workflow = WorkflowMetadata(**self.workflow_data)

        self.assertEqual(workflow.status, "failed")

    def test_duplicate_agent_execution_ids(self) -> None:
        """Verify that agent execution identifiers must be unique."""

        self.workflow_data["agent_executions"] = [
            self.agent_data,
            deepcopy(self.agent_data),
        ]

        with self.assertRaises(ValidationError):
            WorkflowMetadata(**self.workflow_data)

    def test_invalid_workflow_update_timestamp(self) -> None:
        """Verify that workflow updates cannot precede creation."""

        self.workflow_data["updated_at"] = self.now - timedelta(minutes=1)

        with self.assertRaises(ValidationError):
            WorkflowMetadata(**self.workflow_data)

    def test_round_trip_serialization(self) -> None:
        """Verify that workflow metadata can be serialized and reconstructed."""

        self.workflow_data["agent_executions"] = [self.agent_data]

        workflow = WorkflowMetadata(**self.workflow_data)

        data = workflow.model_dump(mode="json", round_trip=True)

        restored = WorkflowMetadata.model_validate(data)

        self.assertEqual(restored, workflow)


if __name__ == "__main__":
    unittest.main(verbosity=2)