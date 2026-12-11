
from abc import abstractmethod

from app.schemas.transport import TransportMode
from app.schemas.transport_search import JourneySearchRequest, TransportProviderResponse

from app.integrations.transport.base import BaseTransportProvider


class BaseTrainProvider(BaseTransportProvider):
    """Define the common interface for railway search providers."""

    @property
    def transport_mode(self) -> TransportMode:
        """Return the transportation mode supported by railway providers."""

        return "train"

    @abstractmethod
    def search_trains(self, request: JourneySearchRequest) -> TransportProviderResponse:
        """Execute a provider-specific railway search."""

        raise NotImplementedError

    def search(self, request: JourneySearchRequest) -> TransportProviderResponse:
        """Execute a railway search using the provider implementation."""

        self.validate_request(request)

        return self.search_trains(request)
