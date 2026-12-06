from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

from app.schemas.common import DataSource


ResearchCategory = Literal[
    "attractions",
    "weather",
    "visa",
    "passport",
    "currency",
    "safety",
    "local_transportation",
    "food",
    "travel_regulations",
    "culture",
    "health",
    "events",
    "other",
]

VerificationStatus = Literal[
    "verified",
    "unverified",
    "outdated",
    "conflicting",
]

SourceAuthority = Literal[
    "official",
    "commercial",
    "community",
    "unknown",
]

ResearchPriority = Literal["low", "medium", "high", "critical"]

ResearchStatus = Literal["pending", "partial", "completed", "failed"]


class ResearchSource(BaseModel):
    """Represent a source used to collect travel research information."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    source_id: str = Field(min_length=1)
    title: str = Field(min_length=1)

    data_source: DataSource

    authority: SourceAuthority = "unknown"
    published_at: datetime | None = None

    @model_validator(mode="after")
    def validate_source(self) -> "ResearchSource":
        """Validate research source timestamps and authority."""

        for timestamp in (self.published_at, self.data_source.retrieved_at):
            if timestamp is not None and timestamp.utcoffset() is None:
                raise ValueError("Research timestamps must include a timezone.")

        if self.published_at and self.data_source.retrieved_at:
            if self.published_at > self.data_source.retrieved_at:
                raise ValueError("Publication time cannot be after retrieval time.")

        if self.authority == "official":
            if self.data_source.source_type not in ("api", "web"):
                raise ValueError("Official sources must originate from an external source.")

        return self


class ResearchFinding(BaseModel):
    """Represent an individual research finding about a destination."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    finding_id: str = Field(min_length=1)

    category: ResearchCategory
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)

    priority: ResearchPriority = "medium"

    verification_status: VerificationStatus = "unverified"

    sources: list[ResearchSource] = Field(default_factory=list)

    verified_at: datetime | None = None
    valid_until: datetime | None = None

    recommendations: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_verification(self) -> "ResearchFinding":
        """Validate evidence and timestamps for verified findings."""

        for timestamp in (self.verified_at, self.valid_until):
            if timestamp is not None and timestamp.utcoffset() is None:
                raise ValueError("Verification timestamps must include a timezone.")

        source_ids = [source.source_id for source in self.sources]

        if len(source_ids) != len(set(source_ids)):
            raise ValueError("Research source identifiers must be unique.")

        if self.verification_status == "verified":
            if not self.sources:
                raise ValueError("Verified findings require supporting sources.")

            if self.verified_at is None:
                raise ValueError("Verified findings require a verification timestamp.")

            valid_sources = [
                source for source in self.sources
                if source.data_source.source_type in ("api", "web")
                and source.data_source.source_url is not None
                and source.data_source.retrieved_at is not None
                and source.data_source.retrieved_at <= self.verified_at
            ]

            if not valid_sources:
                raise ValueError("Verified findings require external source evidence.")

            if self.category in ("visa", "passport", "travel_regulations", "health", "safety"):
                if not any(source.authority == "official" for source in valid_sources):
                    raise ValueError("This research category requires an official source.")

        if self.verified_at and self.valid_until:
            if self.valid_until < self.verified_at:
                raise ValueError("Validity cannot end before verification.")

        return self


class ExchangeRateInformation(BaseModel):
    """Represent currency exchange information used in travel planning."""

    model_config = ConfigDict(extra="forbid")

    base_currency: str = Field(pattern=r"^[A-Z]{3}$")
    target_currency: str = Field(pattern=r"^[A-Z]{3}$")

    exchange_rate: Decimal = Field(gt=0, max_digits=24, decimal_places=12)

    verification_status: VerificationStatus = "unverified"

    checked_at: datetime | None = None

    source: ResearchSource | None = None

    @model_validator(mode="after")
    def validate_exchange_rate(self) -> "ExchangeRateInformation":
        """Validate exchange rate consistency and source evidence."""

        if self.base_currency == self.target_currency:
            if self.exchange_rate != Decimal("1"):
                raise ValueError("Identical currencies must have an exchange rate of 1.")

        if self.checked_at is not None:
            if self.checked_at.utcoffset() is None:
                raise ValueError("Exchange rate timestamps must include a timezone.")

        if self.verification_status == "verified":
            if self.checked_at is None or self.source is None:
                raise ValueError("Verified exchange rates require a source and timestamp.")

            data_source = self.source.data_source

            if data_source.source_type not in ("api", "web"):
                raise ValueError("Verified exchange rates require an external source.")

            if data_source.source_url is None or data_source.retrieved_at is None:
                raise ValueError("Verified exchange rates require source evidence.")

            if data_source.retrieved_at > self.checked_at:
                raise ValueError("Exchange rate verification cannot precede retrieval.")

        return self


class EntryRequirements(BaseModel):
    """Represent passport and visa requirements for international travel."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    destination_country_code: str = Field(pattern=r"^[A-Z]{2}$")

    nationality_country_code: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    passport_country_code: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")

    travel_purpose: str | None = None

    visa_required: bool | None = None
    passport_required: bool | None = None

    visa_type: str | None = None

    passport_validity_months: int | None = Field(default=None, ge=0)
    maximum_stay_days: int | None = Field(default=None, gt=0)

    estimated_visa_cost_inr: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)

    verification_status: VerificationStatus = "unverified"

    sources: list[ResearchSource] = Field(default_factory=list)

    verified_at: datetime | None = None

    notes: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_entry_requirements(self) -> "EntryRequirements":
        """Prevent unsupported passport and visa requirement claims."""

        if self.verified_at is not None:
            if self.verified_at.utcoffset() is None:
                raise ValueError("Entry verification timestamps must include a timezone.")

        if self.verification_status != "verified":
            if self.visa_required is not None or self.passport_required is not None:
                raise ValueError("Unverified entry requirements must remain unknown.")

            return self

        if self.nationality_country_code is None or self.passport_country_code is None:
            raise ValueError("Verified entry requirements require traveller document information.")

        if not self.travel_purpose:
            raise ValueError("Verified entry requirements require a travel purpose.")

        if self.verified_at is None:
            raise ValueError("Verified entry requirements require a timestamp.")

        if self.visa_required is None or self.passport_required is None:
            raise ValueError("Verified entry requirements must specify visa and passport rules.")

        official_sources = [
            source for source in self.sources
            if source.authority == "official"
            and source.data_source.source_type in ("api", "web")
            and source.data_source.source_url is not None
            and source.data_source.retrieved_at is not None
            and source.data_source.retrieved_at <= self.verified_at
        ]

        if not official_sources:
            raise ValueError("Verified entry requirements require official source evidence.")

        return self


class TravelResearch(BaseModel):
    """Represent the complete research report for a travel destination."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    destination: str = Field(min_length=1)
    country: str = Field(min_length=1)
    country_code: str = Field(pattern=r"^[A-Z]{2}$")

    travel_start_date: date | None = None
    travel_end_date: date | None = None

    status: ResearchStatus = "pending"

    findings: list[ResearchFinding] = Field(default_factory=list)

    exchange_rates: list[ExchangeRateInformation] = Field(default_factory=list)

    entry_requirements: EntryRequirements | None = None

    missing_information: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_research(self) -> "TravelResearch":
        """Validate research dates, identifiers and destination consistency."""

        if self.travel_start_date and self.travel_end_date:
            if self.travel_end_date < self.travel_start_date:
                raise ValueError("Research travel dates are invalid.")

        finding_ids = [finding.finding_id for finding in self.findings]

        if len(finding_ids) != len(set(finding_ids)):
            raise ValueError("Research finding identifiers must be unique.")

        if self.entry_requirements is not None:
            if self.entry_requirements.destination_country_code != self.country_code:
                raise ValueError("Entry requirements must match the destination country.")

        if self.status == "completed" and self.missing_information:
            raise ValueError("Completed research cannot contain unresolved information.")

        return self

    @computed_field
    @property
    def total_findings(self) -> int:
        """Return the total number of research findings."""

        return len(self.findings)

    @computed_field
    @property
    def verified_findings(self) -> int:
        """Return the number of findings marked as verified."""

        return sum(finding.verification_status == "verified" for finding in self.findings)

    @computed_field
    @property
    def unverified_findings(self) -> int:
        """Return the number of findings not marked as verified."""

        return self.total_findings - self.verified_findings

    @computed_field
    @property
    def has_critical_unverified_findings(self) -> bool:
        """Determine whether critical research findings remain unresolved."""

        return any(
            finding.priority == "critical"
            and finding.verification_status != "verified"
            for finding in self.findings
        )

    @computed_field
    @property
    def has_conflicting_information(self) -> bool:
        """Determine whether research findings contain conflicting information."""

        return any(finding.verification_status == "conflicting" for finding in self.findings)