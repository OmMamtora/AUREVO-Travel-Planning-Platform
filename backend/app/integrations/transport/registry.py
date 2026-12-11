from app.schemas.transport import TransportMode
from app.schemas.transport_search import TransportProviderMode

from app.integrations.transport.base import BaseTransportProvider

from app.integrations.transport.exceptions import (
    TransportProviderConfigurationError,
)


class TransportProviderRegistry:
    """Manage registered transportation providers."""

    def __init__(self) -> None:
        """Initialize an empty provider registry."""

        self._providers: dict[str, BaseTransportProvider] = {}

    def register(self, provider: BaseTransportProvider) -> None:
        """Register a transportation provider."""

        if not isinstance(provider, BaseTransportProvider):
            raise TypeError("A BaseTransportProvider instance is required.")

        if not provider.name or not provider.name.strip():
            raise TransportProviderConfigurationError(
                "Provider name cannot be empty."
            )

        if provider.transport_mode not in ("flight", "train"):
            raise TransportProviderConfigurationError(
                "Unsupported transportation mode."
            )

        if provider.provider_mode not in ("live", "mock"):
            raise TransportProviderConfigurationError(
                "Unsupported provider mode."
            )

        key = provider.name.strip().casefold()

        if key in self._providers:
            raise TransportProviderConfigurationError(
                f"Provider '{provider.name}' is already registered."
            )

        self._providers[key] = provider

    def get_provider(self, name: str) -> BaseTransportProvider:
        """Retrieve a provider by its registered name."""

        key = name.strip().casefold()

        if key not in self._providers:
            raise TransportProviderConfigurationError(
                f"Provider '{name}' is not registered."
            )

        return self._providers[key]

    def get_providers(self, transport_mode: TransportMode, provider_mode: TransportProviderMode = "live") -> list[BaseTransportProvider]:
        """Retrieve providers matching the requested transportation and data modes."""

        return [
            provider
            for provider in self._providers.values()
            if provider.transport_mode == transport_mode
            and provider.provider_mode == provider_mode
        ]

    def list_providers(self) -> list[str]:
        """Return the names of all registered providers."""

        return [
            provider.name
            for provider in self._providers.values()
        ]

    def unregister(self, name: str) -> None:
        """Remove a registered transportation provider."""

        key = name.strip().casefold()

        if key not in self._providers:
            raise TransportProviderConfigurationError(
                f"Provider '{name}' is not registered."
            )

        del self._providers[key]