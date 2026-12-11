
from abc import abstractmethod

from app.schemas.transport import TransportMode

from app.schemas.transport_search import (
    JourneySearchRequest,
    TransportProviderResponse,
)

from app.integrations.transport.base import BaseTransportProvider


class BaseFlightProvider(BaseTransportProvider):
    """Define the common interface for flight search providers."""

    @property
    def transport_mode(self) -> TransportMode:
        """Return the transportation mode supported by flight providers."""

        return "flight"

    @abstractmethod
    def search_flights(self, request: JourneySearchRequest) -> TransportProviderResponse:
        """Execute a provider-specific flight search."""

        raise NotImplementedError

    def search(self, request: JourneySearchRequest) -> TransportProviderResponse:
        """Execute a flight search using the provider implementation."""

        self.validate_request(request)

        return self.search_flights(request)
