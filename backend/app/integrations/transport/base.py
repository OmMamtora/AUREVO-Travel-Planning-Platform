from abc import ABC, abstractmethod
from datetime import datetime, timezone

from app.schemas.transport import TransportMode

from app.schemas.transport_search import JourneySearchRequest,TransportProviderResponse,TransportProviderMode


from app.integrations.transport.exceptions import TransportProviderConfigurationError,TransportProviderResponseError


class BaseTransportProvider(ABC):
    """Define the common interface for transportation providers."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the unique provider name."""

        raise NotImplementedError

    @property
    @abstractmethod
    def transport_mode(self) -> TransportMode:
        """Return the transportation mode supported by the provider."""

        raise NotImplementedError

    @property
    @abstractmethod
    def provider_mode(self) -> TransportProviderMode:
        """Return whether the provider uses live or mock data."""

        raise NotImplementedError

    @abstractmethod
    def supports_route(self, request: JourneySearchRequest) -> bool | None:
        """Return known route support or None when support is unknown."""

        raise NotImplementedError

    @abstractmethod
    def search(self, request: JourneySearchRequest) -> TransportProviderResponse:
        """Execute an individual transportation search."""

        raise NotImplementedError

    def validate_request(self, request: JourneySearchRequest) -> None:
        """Validate that the search request matches the provider."""

        if not isinstance(request, JourneySearchRequest):
            raise TypeError("A validated JourneySearchRequest is required.")

        if request.transport_mode != self.transport_mode:
            raise TransportProviderConfigurationError(
                "The requested transport mode does not match the provider."
            )
    def validate_response(self, request: JourneySearchRequest, response: TransportProviderResponse) -> TransportProviderResponse:
        """Validate the response against the original provider request."""

        if not isinstance(response, TransportProviderResponse):
            raise TransportProviderResponseError(
                "The provider returned an invalid response type."
            )

        if response.provider != self.name:
            raise TransportProviderResponseError(
                "The response provider does not match the active provider."
            )

        if response.provider_mode != self.provider_mode:
            raise TransportProviderResponseError(
                "The response provider mode does not match."
            )

        if response.request != request:
            raise TransportProviderResponseError(
                "The provider response does not match the original request."
            )

        for option in response.options:
            if option.source.provider != self.name:
                raise TransportProviderResponseError(
                    "The transport option source does not match the provider."
                )

        return response
    
    def execute_search(self, request: JourneySearchRequest) -> TransportProviderResponse:
        """Execute a validated transportation provider search."""

        self.validate_request(request)

        route_support = self.supports_route(request)

        if route_support is False:
            return TransportProviderResponse(
                provider=self.name,
                provider_mode=self.provider_mode,
                request=request,
                status="unsupported_route",
                options=[],
                searched_at=datetime.now(timezone.utc),
                warnings=[
                    "This route is not supported by the selected provider."
                ],
            )

        response = self.search(request)

        return self.validate_response(request, response)