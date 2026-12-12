
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from app.schemas.planning import TravelDetails


class TripCreate(BaseModel):
    budget: int = Field(gt=0,le=2147483647)

    duration_days: int = Field(ge=1,le=365)

    model_config = ConfigDict(extra="forbid")


class TripResponse(BaseModel):
    id: UUID
    user_id: UUID

    title: str | None
    destination: str | None

    budget: int | None
    duration_days: int
    status: str
    travel_details: TravelDetails | None = None
    destination_country_code: str | None = None
    destination_country: str | None = None
    destination_state: str | None = None
    current_stage: str | None = None
    feasibility_status: str | None = None

    model_config = ConfigDict(from_attributes=True
)


class TravelDetailsSubmission(TravelDetails):
    """Confirmed details for a specific pending workflow request."""

    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True,)

    request_id: UUID
    input_revision: int = Field(gt=0, strict=True)

    departure_geoname_id: int = Field(gt=0, strict=True)
    departure_city: str = Field(min_length=1)
    departure_country_code: str = Field(pattern=r"^[A-Z]{2}$")

    travellers: int = Field(gt=0, strict=True)
