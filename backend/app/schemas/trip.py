
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class TripCreate(BaseModel):
    budget: int = Field(
        gt=0,
        le=2147483647
    )

    duration_days: int = Field(
        ge=1,
        le=365
    )

    model_config = ConfigDict(extra="forbid")


class TripResponse(BaseModel):
    id: UUID
    user_id: UUID

    title: str | None
    destination: str | None

    budget: int | None
    duration_days: int
    status: str

    model_config = ConfigDict(
        from_attributes=True
    )
