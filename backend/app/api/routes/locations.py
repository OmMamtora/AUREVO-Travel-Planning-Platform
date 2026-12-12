from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.dependencies.auth import get_current_user
from app.models.user import User

from app.integrations.location.geonames import CityLocation, LocationServiceError, search_cities


router = APIRouter(
    prefix="/locations",
    tags=["Locations"],
)


@router.get("/search", response_model=list[CityLocation])
def search_locations( q: str = Query(min_length=2, max_length=100),current_user: User = Depends(get_current_user),):
    """Search geographical locations for authenticated users."""

    try:
        return search_cities(q)

    except LocationServiceError as exc:
        raise HTTPException(status_code=503,detail="Location search is temporarily unavailable.",) from exc