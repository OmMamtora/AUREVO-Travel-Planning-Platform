
import unittest

from datetime import date, datetime, timezone
from unittest.mock import patch

from app.integrations.transport.base import BaseTransportProvider
from app.integrations.transport.registry import TransportProviderRegistry

from app.integrations.transport.exceptions import (
    TransportProviderConfigurationError,
    TransportProviderResponseError,
    TransportProviderTimeoutError,
)

from app.schemas.transport_search import (
    TransportLocation,
    JourneySearchRequest,
    TransportProviderResponse,
)


class TestFlightProvider(BaseTransportProvider):
    """Represent a synthetic flight provider for automated testing."""

    @property
    def name(self):
        return "Test Flight Provider"

    @property
    def transport_mode(self):
        return "flight"

    @property
    def provider_mode(self):
        return "mock"

    def supports_route(self, request):
        return True

    def search(self, request):
        return TransportProviderResponse(
            provider=self.name,
            provider_mode=self.provider_mode,
            request=request,
            status="no_results",
            searched_at=datetime.now(timezone.utc),
        )


class TestBaseTransportProvider(unittest.TestCase):
    """Test the common transportation provider interface."""

    def setUp(self):
        self.provider = TestFlightProvider()

        self.request = JourneySearchRequest(
            origin=TransportLocation(
                city="Pune",
                country_code="IN",
            ),
            destination=TransportLocation(
                city="Delhi",
                country_code="IN",
            ),
            journey_type="outbound",
            transport_mode="flight",
            travel_date=date(2027, 1, 10),
            travellers=2,
        )

    def test_abstract_provider_cannot_be_instantiated(self):
        with self.assertRaises(TypeError):
            BaseTransportProvider()

    def test_provider_name(self):
        self.assertEqual(
            self.provider.name,
            "Test Flight Provider",
        )

    def test_provider_transport_mode(self):
        self.assertEqual(self.provider.transport_mode, "flight")

    def test_provider_data_mode(self):
        self.assertEqual(self.provider.provider_mode, "mock")

    def test_valid_request(self):
        self.assertIsNone(
            self.provider.validate_request(self.request)
        )

    def test_invalid_request_type(self):
        with self.assertRaises(TypeError):
            self.provider.validate_request({})

    def test_mismatched_transport_mode(self):
        request = self.request.model_copy(
            update={"transport_mode": "train"}
        )

        with self.assertRaises(TransportProviderConfigurationError):
            self.provider.execute_search(request)

    def test_valid_search_execution(self):
        response = self.provider.execute_search(self.request)

        self.assertEqual(response.status, "no_results")

    def test_unsupported_route(self):
        with patch.object(
            self.provider,
            "supports_route",
            return_value=False,
        ):
            with patch.object(self.provider, "search") as search:
                response = self.provider.execute_search(self.request)

        self.assertEqual(response.status, "unsupported_route")
        search.assert_not_called()

    def test_unknown_route_support(self):
        with patch.object(
            self.provider,
            "supports_route",
            return_value=None,
        ):
            response = self.provider.execute_search(self.request)

        self.assertEqual(response.status, "no_results")

    def test_invalid_response_type(self):
        with patch.object(
            self.provider,
            "search",
            return_value={},
        ):
            with self.assertRaises(TransportProviderResponseError):
                self.provider.execute_search(self.request)

    def test_mismatched_response_provider(self):
        response = self.provider.search(self.request)

        response.provider = "Different Provider"

        with self.assertRaises(TransportProviderResponseError):
            self.provider.validate_response(
                self.request,
                response,
            )

    def test_mismatched_provider_mode(self):
        response = self.provider.search(self.request)

        response.provider_mode = "live"

        with self.assertRaises(TransportProviderResponseError):
            self.provider.validate_response(
                self.request,
                response,
            )

    def test_mismatched_response_request(self):
        response = self.provider.search(self.request)

        response.request = self.request.model_copy(
            update={"travellers": 5}
        )

        with self.assertRaises(TransportProviderResponseError):
            self.provider.validate_response(
                self.request,
                response,
            )

    def test_provider_timeout_is_not_no_results(self):
        with patch.object(
            self.provider,
            "search",
            side_effect=TransportProviderTimeoutError(
                "Provider timed out."
            ),
        ):
            with self.assertRaises(TransportProviderTimeoutError):
                self.provider.execute_search(self.request)


class TestTransportProviderRegistry(unittest.TestCase):
    """Test transportation provider registration and retrieval."""

    def setUp(self):
        self.registry = TransportProviderRegistry()
        self.provider = TestFlightProvider()

    def test_empty_registry(self):
        self.assertEqual(self.registry.list_providers(), [])

    def test_register_provider(self):
        self.registry.register(self.provider)

        self.assertEqual(
            self.registry.list_providers(),
            ["Test Flight Provider"],
        )

    def test_get_provider(self):
        self.registry.register(self.provider)

        result = self.registry.get_provider(self.provider.name)

        self.assertIs(result, self.provider)

    def test_case_insensitive_provider_lookup(self):
        self.registry.register(self.provider)

        result = self.registry.get_provider(
            "test flight provider"
        )

        self.assertIs(result, self.provider)

    def test_duplicate_provider(self):
        self.registry.register(self.provider)

        with self.assertRaises(TransportProviderConfigurationError):
            self.registry.register(self.provider)

    def test_invalid_provider_type(self):
        with self.assertRaises(TypeError):
            self.registry.register({})

    def test_unregistered_provider(self):
        with self.assertRaises(TransportProviderConfigurationError):
            self.registry.get_provider("Unknown Provider")

    def test_get_mock_flight_providers(self):
        self.registry.register(self.provider)

        providers = self.registry.get_providers(
            "flight",
            "mock",
        )

        self.assertEqual(providers, [self.provider])

    def test_live_mode_excludes_mock_providers(self):
        self.registry.register(self.provider)

        providers = self.registry.get_providers("flight")

        self.assertEqual(providers, [])

    def test_train_mode_excludes_flight_providers(self):
        self.registry.register(self.provider)

        providers = self.registry.get_providers(
            "train",
            "mock",
        )

        self.assertEqual(providers, [])

    def test_unregister_provider(self):
        self.registry.register(self.provider)

        self.registry.unregister(self.provider.name)

        self.assertEqual(self.registry.list_providers(), [])

    def test_unregister_unknown_provider(self):
        with self.assertRaises(TransportProviderConfigurationError):
            self.registry.unregister("Unknown Provider")


if __name__ == "__main__":
    unittest.main(verbosity=2)
