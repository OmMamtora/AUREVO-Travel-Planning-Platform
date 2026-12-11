
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator


ValidationSeverity = Literal["error", "warning"]


class TransportValidationPolicy(BaseModel):
    """Define configurable transportation validation rules."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    maximum_price_age_seconds: int = Field(default=300, gt=0)
    maximum_clock_skew_seconds: int = Field(default=30, ge=0)

    require_live_price: bool = True
    require_known_availability: bool = False
    require_complete_schedule: bool = True


class TransportValidationIssue(BaseModel):
    """Represent an individual transportation validation issue."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    code: str = Field(min_length=1)
    message: str = Field(min_length=1)
    severity: ValidationSeverity
    field: str | None = None


class TransportValidationResult(BaseModel):
    """Represent the result of deterministic transportation validation."""

    model_config = ConfigDict(extra="forbid")

    reference_id: str = Field(min_length=1)
    checked_at: datetime

    issues: list[TransportValidationIssue] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_timestamp(self) -> "TransportValidationResult":
        """Require a timezone-aware validation timestamp."""

        if self.checked_at.utcoffset() is None:
            raise ValueError("Validation timestamp must include timezone information.")

        return self

    @computed_field
    @property
    def is_valid(self) -> bool:
        """Determine whether the result contains blocking errors."""

        return not any(issue.severity == "error" for issue in self.issues)

    @computed_field
    @property
    def error_count(self) -> int:
        """Return the total number of blocking validation errors."""

        return sum(issue.severity == "error" for issue in self.issues)

    @computed_field
    @property
    def warning_count(self) -> int:
        """Return the total number of validation warnings."""

        return sum(issue.severity == "warning" for issue in self.issues)

    @property
    def errors(self) -> list[TransportValidationIssue]:
        """Return all blocking validation errors."""

        return [
            issue for issue in self.issues
            if issue.severity == "error"
        ]

    @property
    def warnings(self) -> list[TransportValidationIssue]:
        """Return all non-blocking validation warnings."""

        return [
            issue for issue in self.issues
            if issue.severity == "warning"
        ]
