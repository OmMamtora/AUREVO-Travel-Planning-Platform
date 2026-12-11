
import unittest
from unittest.mock import MagicMock, patch

from pydantic import BaseModel, SecretStr, ValidationError

from app.core.config import Settings
from app.core import llm


class SampleOutput(BaseModel):
    """Represent a simple structured LLM response."""
    answer: str


class TestLLMConfiguration(unittest.TestCase):

    def setUp(self):
        """Isolate configuration and clear cached provider instances."""
        self.settings = Settings(
            _env_file=None,
            APP_ENV="local",
            DATABASE_URL="postgresql+psycopg://test:test@localhost/test",
            JWT_SECRET_KEY="unit-test-secret",
            LLM_PROVIDER="groq",
            LLM_FALLBACK_ENABLED=True,
            LLM_GEMINI_FALLBACK_ENABLED=True,
            GOOGLE_API_KEY=SecretStr("test-gemini-key"),
            GROQ_API_KEY=SecretStr("test-groq-key"),
            LLM_TEMPERATURE=0.2,
            LLM_TIMEOUT=60,
            LLM_MAX_RETRIES=1,
        )

        self.environment_patch = patch.dict(
            "os.environ",
            {"RENDER": "false"},
        )
        self.environment_patch.start()
        self.addCleanup(self.environment_patch.stop)

        self.settings_patch = patch.object(
            llm,
            "settings",
            self.settings,
        )
        self.settings_patch.start()
        self.addCleanup(self.settings_patch.stop)

        llm.get_provider_llm.cache_clear()
        self.addCleanup(llm.get_provider_llm.cache_clear)

    def test_local_provider_order(self):
        self.assertEqual(
            llm.get_provider_order(),
            ["groq", "gemini", "ollama"],
        )

    def test_production_provider_order(self):
        self.settings.APP_ENV = "production"

        self.assertEqual(
            llm.get_provider_order(),
            ["groq", "gemini"],
        )

    def test_render_environment_detection(self):
        with patch.dict("os.environ", {"RENDER": "true"}):
            self.assertTrue(self.settings.is_production)

            self.assertEqual(
                llm.get_provider_order(),
                ["groq", "gemini"],
            )

    def test_fallback_disabled(self):
        self.settings.LLM_FALLBACK_ENABLED = False

        self.assertEqual(
            llm.get_provider_order(),
            ["groq"],
        )

    def test_gemini_fallback_disabled(self):
        self.settings.LLM_GEMINI_FALLBACK_ENABLED = False

        self.assertEqual(
            llm.get_provider_order(),
            ["groq", "ollama"],
        )

    def test_production_gemini_fallback_disabled(self):
        self.settings.APP_ENV = "production"
        self.settings.LLM_GEMINI_FALLBACK_ENABLED = False

        self.assertEqual(
            llm.get_provider_order(),
            ["groq"],
        )

    def test_ollama_primary_local(self):
        self.settings.LLM_PROVIDER = "ollama"
        self.settings.LLM_FALLBACK_ENABLED = False

        self.assertEqual(
            llm.get_provider_order(),
            ["ollama"],
        )

    def test_ollama_primary_production_rejected(self):
        with self.assertRaises(ValidationError):
            Settings(
                _env_file=None,
                APP_ENV="production",
                DATABASE_URL="postgresql://test:test@localhost/test",
                JWT_SECRET_KEY="test-secret",
                LLM_PROVIDER="ollama",
            )

    def test_direct_ollama_creation_blocked(self):
        self.settings.APP_ENV = "production"

        with patch.object(llm, "ChatOllama") as constructor:
            with self.assertRaises(llm.LLMProviderConfigurationError):
                llm.create_ollama_llm()

            constructor.assert_not_called()

    def test_default_temperature(self):
        self.assertEqual(llm.resolve_temperature(), 0.2)

    def test_agent_specific_temperature(self):
        self.assertEqual(llm.resolve_temperature(0.7), 0.7)

    def test_zero_temperature(self):
        self.assertEqual(llm.resolve_temperature(0.0), 0.0)

    def test_invalid_temperature(self):
        for temperature in (-0.1, 1.1, float("nan")):
            with self.subTest(temperature=temperature):
                with self.assertRaises(ValueError):
                    llm.resolve_temperature(temperature)

    def test_groq_temperature_and_timeout(self):
        with patch.object(llm, "ChatGroq") as constructor:
            llm.create_groq_llm(0.7)

            kwargs = constructor.call_args.kwargs

            self.assertEqual(kwargs["temperature"], 0.7)
            self.assertEqual(kwargs["timeout"], 60)
            self.assertEqual(kwargs["max_retries"], 1)

    def test_gemini_temperature_and_timeout(self):
        with patch.object(llm, "ChatGoogleGenerativeAI") as constructor:
            llm.create_gemini_llm(0.7)

            kwargs = constructor.call_args.kwargs

            self.assertEqual(kwargs["temperature"], 0.7)
            self.assertEqual(kwargs["timeout"], 60)
            self.assertEqual(kwargs["max_retries"], 1)

    def test_ollama_temperature_and_timeout(self):
        with patch.object(llm, "ChatOllama") as constructor:
            llm.create_ollama_llm(0.7)

            kwargs = constructor.call_args.kwargs

            self.assertEqual(kwargs["temperature"], 0.7)
            self.assertEqual(kwargs["client_kwargs"]["timeout"], 60)

    def test_provider_cache_same_temperature(self):
        with patch.object(llm, "create_groq_llm") as factory:
            first = llm.get_provider_llm("groq", 0.7)
            second = llm.get_provider_llm("groq", 0.7)

            self.assertIs(first, second)
            factory.assert_called_once_with(0.7)

    def test_provider_cache_different_temperature(self):
        with patch.object(llm, "create_groq_llm", side_effect=[MagicMock(), MagicMock()]) as factory:
            first = llm.get_provider_llm("groq", 0.2)
            second = llm.get_provider_llm("groq", 0.7)

            self.assertIsNot(first, second)
            self.assertEqual(factory.call_count, 2)

    def test_lazy_initialization(self):
        with patch.object(llm, "get_provider_llm") as factory:
            llm.get_llm()

            factory.assert_not_called()

    def test_primary_success_does_not_initialize_fallbacks(self):
        groq = MagicMock()
        groq.invoke.return_value = "Groq response"

        with patch.object(llm, "get_provider_llm", return_value=groq) as factory:
            result = llm.get_llm().invoke("Test")

            self.assertEqual(result, "Groq response")
            factory.assert_called_once_with("groq", 0.2)

    def test_groq_failure_falls_back_to_gemini(self):
        groq = MagicMock()
        groq.invoke.side_effect = TimeoutError("Groq timeout")

        gemini = MagicMock()
        gemini.invoke.return_value = "Gemini response"

        models = {"groq": groq, "gemini": gemini}

        with patch.object(llm, "get_provider_llm", side_effect=lambda provider, temperature: models[provider]) as factory:
            result = llm.get_llm().invoke("Test")

            self.assertEqual(result, "Gemini response")

            providers = [call.args[0] for call in factory.call_args_list]

            self.assertEqual(providers, ["groq", "gemini"])

    def test_local_fallback_reaches_ollama(self):
        groq = MagicMock()
        groq.invoke.side_effect = TimeoutError("Groq timeout")

        gemini = MagicMock()
        gemini.invoke.side_effect = ConnectionError("Gemini unavailable")

        ollama = MagicMock()
        ollama.invoke.return_value = "Ollama response"

        models = {
            "groq": groq,
            "gemini": gemini,
            "ollama": ollama,
        }

        with patch.object(llm, "get_provider_llm", side_effect=lambda provider, temperature: models[provider]) as factory:
            result = llm.get_llm().invoke("Test")

            self.assertEqual(result, "Ollama response")

            providers = [call.args[0] for call in factory.call_args_list]

            self.assertEqual(providers, ["groq", "gemini", "ollama"])

    def test_production_never_falls_back_to_ollama(self):
        self.settings.APP_ENV = "production"

        failing_model = MagicMock()
        failing_model.invoke.side_effect = TimeoutError("Provider timeout")

        with patch.object(llm, "get_provider_llm", return_value=failing_model) as factory:
            with self.assertRaises(TimeoutError):
                llm.get_llm().invoke("Test")

            providers = [call.args[0] for call in factory.call_args_list]

            self.assertEqual(providers, ["groq", "gemini"])
            self.assertNotIn("ollama", providers)

    def test_missing_fallback_credentials_do_not_block_primary(self):
        self.settings.GOOGLE_API_KEY = None

        groq = MagicMock()
        groq.invoke.return_value = "Groq response"

        with patch.object(llm, "create_groq_llm", return_value=groq):
            with patch.object(llm, "create_gemini_llm") as gemini_factory:
                result = llm.get_llm().invoke("Test")

                self.assertEqual(result, "Groq response")
                gemini_factory.assert_not_called()

    def test_missing_primary_credentials_trigger_fallback(self):
        self.settings.GROQ_API_KEY = None

        gemini = MagicMock()
        gemini.invoke.return_value = "Gemini response"

        with patch.object(llm, "create_gemini_llm", return_value=gemini):
            result = llm.get_llm().invoke("Test")

            self.assertEqual(result, "Gemini response")

    def test_ollama_without_cloud_credentials(self):
        self.settings.LLM_PROVIDER = "ollama"
        self.settings.LLM_FALLBACK_ENABLED = False
        self.settings.GROQ_API_KEY = None
        self.settings.GOOGLE_API_KEY = None

        ollama = MagicMock()
        ollama.invoke.return_value = "Local response"

        with patch.object(llm, "create_ollama_llm", return_value=ollama):
            result = llm.get_llm().invoke("Test")

            self.assertEqual(result, "Local response")

    def test_structured_temperature_propagation(self):
        model = MagicMock()

        structured = model.with_structured_output.return_value
        structured.invoke.return_value = SampleOutput(answer="Success")

        with patch.object(llm, "get_provider_llm", return_value=model) as factory:
            result = llm.get_structured_llm(
                SampleOutput,
                temperature=0.7,
            ).invoke("Test")

            self.assertEqual(result.answer, "Success")

            factory.assert_called_once_with("groq", 0.7)

            model.with_structured_output.assert_called_once_with(
                SampleOutput
            )

    def test_structured_output_fallback(self):
        groq = MagicMock()
        groq.with_structured_output.return_value.invoke.side_effect = TimeoutError()

        gemini = MagicMock()
        gemini.with_structured_output.return_value.invoke.return_value = SampleOutput(answer="Fallback")

        models = {"groq": groq, "gemini": gemini}

        with patch.object(llm, "get_provider_llm", side_effect=lambda provider, temperature: models[provider]):
            result = llm.get_structured_llm(
                SampleOutput,
                temperature=0.7,
            ).invoke("Test")

            self.assertEqual(result.answer, "Fallback")

            groq.with_structured_output.assert_called_once_with(SampleOutput)
            gemini.with_structured_output.assert_called_once_with(SampleOutput)

    def test_tool_temperature_propagation(self):
        model = MagicMock()
        tools = [MagicMock()]

        model.bind_tools.return_value.invoke.return_value = "Tool response"

        with patch.object(llm, "get_provider_llm", return_value=model) as factory:
            result = llm.get_tool_llm(
                tools,
                temperature=0.1,
            ).invoke("Test")

            self.assertEqual(result, "Tool response")

            factory.assert_called_once_with("groq", 0.1)
            model.bind_tools.assert_called_once_with(tools)

    def test_empty_tools_rejected(self):
        with self.assertRaises(ValueError):
            llm.get_tool_llm([])

    def test_nonrecoverable_error_not_hidden(self):
        model = MagicMock()
        model.invoke.side_effect = ValueError("Invalid application input")

        with patch.object(llm, "get_provider_llm", return_value=model) as factory:
            with self.assertRaises(ValueError):
                llm.get_llm().invoke("Test")

            factory.assert_called_once_with("groq", 0.2)


if __name__ == "__main__":
    unittest.main()
