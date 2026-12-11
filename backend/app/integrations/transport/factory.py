
from app.integrations.transport.base import BaseTransportProvider
from app.integrations.transport.registry import TransportProviderRegistry
from app.integrations.transport.mock_flight import MockFlightProvider
from app.integrations.transport.mock_train import MockTrainProvider

from app.integrations.transport.exceptions import TransportProviderConfigurationError

from app.schemas.transport_search import TransportProviderMode


def create_transport_registry(provider_mode: TransportProviderMode = "live", providers: list[BaseTransportProvider] | None = None) -> TransportProviderRegistry:
    """Create a registry containing explicitly selected transport providers."""

    if provider_mode not in ("live", "mock"):
        raise TransportProviderConfigurationError(
            "Unsupported transportation provider mode."
        )

    registry = TransportProviderRegistry()

    if providers is not None:
        for provider in providers:
            if not isinstance(provider, BaseTransportProvider):
                raise TypeError("A BaseTransportProvider instance is required.")

            if provider.provider_mode != provider_mode:
                raise TransportProviderConfigurationError(
                    "Provider data mode does not match the requested registry mode."
                )

            registry.register(provider)

        return registry

    if provider_mode == "mock":
        registry.register(MockFlightProvider())
        registry.register(MockTrainProvider())

    return registry
