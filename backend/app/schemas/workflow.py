from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator


WorkflowStatus = Literal[
    "pending",
    "running",
    "waiting_for_user",
    "completed",
    "failed",
    "cancelled",
]

WorkflowStage = Literal[
    "initialization",
    "destination_recommendation",
    "destination_selection",
    "travel_details",
    "destination_feasibility",
    "transport_search",
    "accommodation_search",
    "research",
    "budget_optimization",
    "itinerary_generation",
    "plan_consolidation",
    "human_approval",
    "hotel_booking",
    "booking_confirmation",
    "completed",
]

AgentName = Literal[
    "supervisor",
    "destination",
    "transport",
    "hotel",
    "budget",
    "itinerary",
    "research",
]

AgentStatus = Literal[
    "pending",
    "running",
    "completed",
    "failed",
    "skipped",
]

ErrorCategory = Literal[
    "validation",
    "llm",
    "external_api",
    "network",
    "timeout",
    "rate_limit",
    "authentication",
    "authorization",
    "budget",
    "booking",
    "internal",
]

UserInputField = Literal[
    "selected_destination",
    "departure_city",
    "departure_country_code",
    "start_date",
    "end_date",
    "travellers",
    "nationality_country_code",
    "passport_country_code",
    "travel_purpose",
    "selected_transport",
    "selected_accommodation",
    "approval_decision",
    "modification_feedback",
    "destination_action",
    "destination_feasibility",
]


def validate_aware_datetime(timestamp: datetime | None) -> None:
    """Ensure that workflow timestamps contain timezone information."""

    if timestamp is not None and timestamp.utcoffset() is None:
        raise ValueError("Workflow timestamps must include a timezone.")


class WorkflowError(BaseModel):
    """Represent a sanitized error encountered during workflow execution."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    error_id: UUID

    error_code: str = Field(min_length=1)
    category: ErrorCategory

    message: str = Field(min_length=1)

    stage: WorkflowStage
    agent: AgentName | None = None

    retryable: bool = False

    occurred_at: datetime

    @model_validator(mode="after")
    def validate_error(self) -> "WorkflowError":
        """Validate the error timestamp."""

        validate_aware_datetime(self.occurred_at)

        return self


class RetryInformation(BaseModel):
    """Represent controlled retry information for an operation."""

    model_config = ConfigDict(extra="forbid")

    attempts: int = Field(default=0, ge=0)
    max_retries: int = Field(default=2, ge=0)

    last_attempt_at: datetime | None = None
    next_retry_at: datetime | None = None

    @model_validator(mode="after")
    def validate_retry_information(self) -> "RetryInformation":
        """Validate retry limits and scheduling information."""

        validate_aware_datetime(self.last_attempt_at)
        validate_aware_datetime(self.next_retry_at)

        if self.attempts > self.max_retries + 1:
            raise ValueError("Execution attempts exceed the allowed limit.")

        if self.attempts == 0 and self.last_attempt_at is not None:
            raise ValueError("Unattempted operations cannot have an attempt timestamp.")

        if self.attempts > 0 and self.last_attempt_at is None:
            raise ValueError("Attempted operations require an attempt timestamp.")

        if self.next_retry_at is not None:
            if self.attempts == 0:
                raise ValueError("Retries require a previous execution attempt.")

            if not self.can_retry:
                raise ValueError("Retry limit has been reached.")

            if self.next_retry_at <= self.last_attempt_at:
                raise ValueError("Next retry must follow the previous attempt.")

        return self

    @computed_field
    @property
    def remaining_retries(self) -> int:
        """Calculate the number of retries still available."""

        used_retries = max(0, self.attempts - 1)

        return max(0, self.max_retries - used_retries)

    @computed_field
    @property
    def can_retry(self) -> bool:
        """Determine whether another retry is available."""

        return self.attempts > 0 and self.remaining_retries > 0


class AgentExecution(BaseModel):
    """Represent the execution state of an individual AI agent."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    execution_id: UUID

    agent: AgentName
    stage: WorkflowStage

    status: AgentStatus = "pending"

    started_at: datetime | None = None
    completed_at: datetime | None = None

    retry: RetryInformation = Field(default_factory=RetryInformation)

    error: WorkflowError | None = None

    message: str | None = None

    @model_validator(mode="after")
    def validate_execution(self) -> "AgentExecution":
        """Validate agent status, timestamps and error consistency."""

        validate_aware_datetime(self.started_at)
        validate_aware_datetime(self.completed_at)

        if self.status == "pending":
            if self.started_at is not None or self.completed_at is not None:
                raise ValueError("Pending agents cannot contain execution timestamps.")

        if self.status == "running":
            if self.started_at is None:
                raise ValueError("Running agents require a start timestamp.")

            if self.completed_at is not None:
                raise ValueError("Running agents cannot have a completion timestamp.")

        if self.status in ("completed", "failed"):
            if self.started_at is None or self.completed_at is None:
                raise ValueError("Finished agents require execution timestamps.")

        if self.status == "skipped":
            if not self.message:
                raise ValueError("Skipped agents require a reason.")

            if self.started_at is not None:
                raise ValueError("Skipped agents cannot have a start timestamp.")

        if self.started_at and self.completed_at:
            if self.completed_at < self.started_at:
                raise ValueError("Agent completion cannot precede execution.")

        if self.status == "failed" and self.error is None:
            raise ValueError("Failed agents require error information.")

        if self.status != "failed" and self.error is not None:
            raise ValueError("Only failed agents can contain an active error.")

        if self.error is not None:
            if self.error.agent != self.agent:
                raise ValueError("Error agent does not match the execution agent.")

            if self.error.stage != self.stage:
                raise ValueError("Error stage does not match the execution stage.")

        return self

    @computed_field
    @property
    def execution_time_seconds(self) -> float | None:
        """Calculate the recorded execution duration."""

        if self.started_at is None or self.completed_at is None:
            return None

        return (self.completed_at - self.started_at).total_seconds()


class UserInputRequest(BaseModel):
    """Represent additional information required from the user."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    request_id: UUID

    stage: WorkflowStage

    required_fields: list[UserInputField] = Field(min_length=1)

    message: str = Field(min_length=1)
    reason: str = Field(min_length=1)

    requested_at: datetime

    @model_validator(mode="after")
    def validate_input_request(self) -> "UserInputRequest":
        """Validate requested fields and timestamps."""

        validate_aware_datetime(self.requested_at)

        if len(self.required_fields) != len(set(self.required_fields)):
            raise ValueError("Requested user input fields must be unique.")

        return self


class WorkflowMetadata(BaseModel):
    """Represent the overall execution state of a travel planning workflow."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    workflow_id: UUID
    trip_id: UUID
    user_id: UUID

    status: WorkflowStatus = "pending"
    current_stage: WorkflowStage = "initialization"

    planned_stages: list[WorkflowStage] = Field(default_factory=list)
    completed_stages: list[WorkflowStage] = Field(default_factory=list)

    agent_executions: list[AgentExecution] = Field(default_factory=list)

    errors: list[WorkflowError] = Field(default_factory=list)

    active_error: WorkflowError | None = None
    pending_user_input: UserInputRequest | None = None

    created_at: datetime
    updated_at: datetime

    started_at: datetime | None = None
    completed_at: datetime | None = None

    message: str | None = None

    @model_validator(mode="after")
    def validate_workflow(self) -> "WorkflowMetadata":
        """Validate workflow status, progress and execution metadata."""

        for timestamp in (self.created_at, self.updated_at, self.started_at, self.completed_at):
            validate_aware_datetime(timestamp)

        if self.updated_at < self.created_at:
            raise ValueError("Workflow update cannot precede creation.")

        if self.started_at is not None:
            if not self.created_at <= self.started_at <= self.updated_at:
                raise ValueError("Invalid workflow start timestamp.")

        if self.completed_at is not None:
            if self.started_at is None:
                raise ValueError("Workflow completion requires a start timestamp.")

            if not self.started_at <= self.completed_at <= self.updated_at:
                raise ValueError("Invalid workflow completion timestamp.")

        if self.status == "pending" and self.started_at is not None:
            raise ValueError("Pending workflows cannot have a start timestamp.")

        if self.status in ("running", "waiting_for_user", "completed", "failed"):
            if self.started_at is None:
                raise ValueError("Active or finished workflows require a start timestamp.")

        if self.status in ("completed", "failed"):
            if self.completed_at is None:
                raise ValueError("Finished workflows require a completion timestamp.")

        if self.status in ("pending", "running", "waiting_for_user"):
            if self.completed_at is not None:
                raise ValueError("Unfinished workflows cannot have a completion timestamp.")

        if self.status == "waiting_for_user":
            if self.pending_user_input is None:
                raise ValueError("Waiting workflows require a user input request.")

            if self.pending_user_input.stage != self.current_stage:
                raise ValueError("User input request must match the current stage.")

        elif self.pending_user_input is not None:
            raise ValueError("Only waiting workflows can contain pending user input.")

        if self.status == "failed" and self.active_error is None:
            raise ValueError("Failed workflows require an active error.")

        if self.status != "failed" and self.active_error is not None:
            raise ValueError("Only failed workflows can contain an active error.")

        if len(self.planned_stages) != len(set(self.planned_stages)):
            raise ValueError("Planned workflow stages must be unique.")

        if len(self.completed_stages) != len(set(self.completed_stages)):
            raise ValueError("Completed workflow stages must be unique.")

        if "completed" in self.planned_stages:
            raise ValueError("The terminal stage cannot be a planned operation.")

        if not set(self.completed_stages).issubset(self.planned_stages):
            raise ValueError("Completed stages must belong to the planned workflow.")

        execution_ids = [execution.execution_id for execution in self.agent_executions]

        if len(execution_ids) != len(set(execution_ids)):
            raise ValueError("Agent execution identifiers must be unique.")

        error_ids = [error.error_id for error in self.errors]

        if len(error_ids) != len(set(error_ids)):
            raise ValueError("Workflow error identifiers must be unique.")

        if self.status == "completed":
            if self.current_stage != "completed":
                raise ValueError("Completed workflows require the terminal stage.")

            if not self.planned_stages:
                raise ValueError("Completed workflows require planned stages.")

            if set(self.completed_stages) != set(self.planned_stages):
                raise ValueError("All planned stages must be completed.")

        elif self.current_stage == "completed":
            raise ValueError("Only completed workflows can use the terminal stage.")

        return self

    @computed_field
    @property
    def progress_percentage(self) -> float:
        """Calculate progress from the completed planned stages."""

        if self.status == "completed":
            return 100.0

        if not self.planned_stages:
            return 0.0

        progress = len(self.completed_stages) / len(self.planned_stages) * 100

        return min(round(progress, 2), 99.99)

    @computed_field
    @property
    def completed_agents(self) -> int:
        """Count successfully completed agent executions."""

        return sum(execution.status == "completed" for execution in self.agent_executions)

    @computed_field
    @property
    def failed_agents(self) -> int:
        """Count failed agent executions."""

        return sum(execution.status == "failed" for execution in self.agent_executions)

    @computed_field
    @property
    def execution_time_seconds(self) -> float | None:
        """Calculate the elapsed workflow duration, including waiting time."""

        if self.started_at is None or self.completed_at is None:
            return None

        return (self.completed_at - self.started_at).total_seconds()