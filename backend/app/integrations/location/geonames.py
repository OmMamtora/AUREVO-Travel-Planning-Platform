import json
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import URLError

from pydantic import BaseModel

from app.core.config import settings


class LocationServiceError(Exception):
    """Raised when the geographical provider is unavailable."""


class InvalidLocationError(ValueError):
    """Raised when a geographical location is invalid."""


class CityLocation(BaseModel):
    geoname_id: int
    city: str
    state: str | None = None
    country: str
    country_code: str


def search_cities(query: str) -> list[CityLocation]:
    """Search populated places using GeoNames."""

    query = query.strip()

    if len(query) < 2:
        return []

    if not settings.GEONAMES_USERNAME:
        raise LocationServiceError(
            "GeoNames username is not configured."
        )

    params = urlencode({
        "name": query,
        "name_startsWith": query,
        "featureClass": "P",
        "maxRows": settings.GEONAMES_SEARCH_LIMIT,
        "orderby": "population",
        "lang": "en",
        "username": settings.GEONAMES_USERNAME,
    })

    url = (
        f"{settings.GEONAMES_BASE_URL.rstrip('/')}"
        f"/searchJSON?{params}"
    )

    try:
        with urlopen(
            url,
            timeout=settings.GEONAMES_TIMEOUT,
        ) as response:
            data = json.load(response)

    except (URLError, TimeoutError, ValueError) as exc:
        raise LocationServiceError(
            "Unable to retrieve geographical locations."
        ) from exc

    if "status" in data:
        raise LocationServiceError(
            "GeoNames returned a service error."
        )

    locations = []

    for item in data.get("geonames", []):
        if not all(
            item.get(field)
            for field in (
                "geonameId",
                "name",
                "countryName",
                "countryCode",
            )
        ):
            continue

        locations.append(
            CityLocation(
                geoname_id=item["geonameId"],
                city=item["name"],
                state=item.get("adminName1") or None,
                country=item["countryName"],
                country_code=item["countryCode"],
            )
        )

    return locations


def get_city_by_id(geoname_id: int) -> CityLocation:
    """Retrieve a populated place using its unique GeoNames ID."""

    if geoname_id <= 0:
        raise InvalidLocationError("Invalid geographical ID.")

    if not settings.GEONAMES_USERNAME:
        raise LocationServiceError(
            "GeoNames username is not configured."
        )

    params = urlencode({
        "geonameId": geoname_id,
        "lang": "en",
        "username": settings.GEONAMES_USERNAME,
    })

    url = (
        f"{settings.GEONAMES_BASE_URL.rstrip('/')}"
        f"/getJSON?{params}"
    )

    try:
        with urlopen(
            url,
            timeout=settings.GEONAMES_TIMEOUT,
        ) as response:
            data = json.load(response)

    except (URLError, TimeoutError, ValueError) as exc:
        raise LocationServiceError(
            "Unable to verify geographical location."
        ) from exc

    if not isinstance(data, dict):
        raise LocationServiceError(
            "Invalid geographical provider response."
        )

    if "status" in data:
        provider_status = data["status"]

        if (
            isinstance(provider_status, dict)
            and provider_status.get("value") == 15
        ):
            raise InvalidLocationError(
                "Geographical location was not found."
            )

        raise LocationServiceError(
            "GeoNames returned a service error."
        )

    if data.get("fcl") != "P":
        raise InvalidLocationError(
            "Selected location is not a populated place."
        )

    if data.get("geonameId") != geoname_id:
        raise LocationServiceError(
            "Geographical ID verification failed."
        )

    required_fields = (
        "geonameId",
        "name",
        "countryName",
        "countryCode",
    )

    if not all(data.get(field) for field in required_fields):
        raise LocationServiceError(
            "Incomplete geographical provider response."
        )

    return CityLocation(
        geoname_id=data["geonameId"],
        city=data["name"],
        state=data.get("adminName1") or None,
        country=data["countryName"],
        country_code=data["countryCode"],
    )


def validate_city_country(
    geoname_id: int,
    city: str,
    country_code: str,
) -> CityLocation:
    """Validate a submitted city and country against GeoNames."""

    location = get_city_by_id(geoname_id)

    if location.city.strip().casefold() != city.strip().casefold():
        raise InvalidLocationError(
            "Departure city does not match the selected location."
        )

    if location.country_code != country_code.strip().upper():
        raise InvalidLocationError(
            "Departure country does not match the selected city."
        )

    return location