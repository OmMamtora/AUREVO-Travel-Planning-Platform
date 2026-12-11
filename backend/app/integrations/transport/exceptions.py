class TransportProviderError(RuntimeError):
    """Represent a transportation provider execution error."""


class TransportProviderConfigurationError(TransportProviderError):
    """Represent an invalid provider configuration."""


class TransportProviderTimeoutError(TransportProviderError):
    """Represent a provider request timeout."""


class TransportProviderAuthenticationError(TransportProviderError):
    """Represent a provider authentication failure."""


class TransportProviderRateLimitError(TransportProviderError):
    """Represent a provider request rate limit."""


class TransportProviderResponseError(TransportProviderError):
    """Represent an invalid provider response."""


class TransportProviderUnavailableError(TransportProviderError):
    """Represent a temporarily unavailable provider."""