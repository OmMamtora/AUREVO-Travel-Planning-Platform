
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.api.dependencies.auth import get_current_user
from app.models.user import User
from app.models.trip import Trip
from app.schemas.trip import TripCreate, TripResponse


router = APIRouter(
    prefix="/trips",
    tags=["Trips"]
)


@router.post(
    "/",
    response_model=TripResponse,
    status_code=status.HTTP_201_CREATED
)
def create_trip(
    trip_data: TripCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    trip = Trip(
        user_id=current_user.id,
        title=None,
        destination=None,
        budget=trip_data.budget,
        duration_days=trip_data.duration_days,
        status="pending"
    )

    db.add(trip)
    db.commit()
    db.refresh(trip)

    return trip


@router.get(
    "/",
    response_model=list[TripResponse]
)
def get_trips(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    trips = (
        db.query(Trip)
        .filter(Trip.user_id == current_user.id)
        .all()
    )

    return trips
