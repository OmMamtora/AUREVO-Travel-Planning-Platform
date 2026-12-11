import unittest

from unittest.mock import patch

from langchain_core.runnables import RunnableLambda

from app.core.llm import get_llm


def successful_provider(provider: str):
    """Simulate a successful LLM response."""

    def invoke(prompt):
        return f"Response from {provider}"

    return RunnableLambda(invoke)


def failed_provider(error_type=TimeoutError):
    """Simulate an LLM provider failure."""

    def invoke(prompt):
        raise error_type("Simulated provider failure")

    return RunnableLambda(invoke)


class TestLLMFallback(unittest.TestCase):

    def setUp(self):
        self.prompt = "Suggest a destination for a 5-day trip."

        self.primary = patch(
            "app.core.llm.settings.LLM_PROVIDER",
            "groq",
        )

        self.fallback = patch(
            "app.core.llm.settings.LLM_FALLBACK_ENABLED",
            True,
        )

        self.primary.start()
        self.fallback.start()

        self.addCleanup(self.primary.stop)
        self.addCleanup(self.fallback.stop)

    def run_with_providers(self, providers):

        with patch(
            "app.core.llm.get_provider_llm",
            side_effect=lambda provider, temperature=None: providers[provider],
        ):
            return get_llm().invoke(self.prompt)

    def test_primary_provider_success(self):

        providers = {
            "groq": successful_provider("Groq"),
            "gemini": successful_provider("Gemini"),
            "ollama": successful_provider("Ollama"),
        }

        result = self.run_with_providers(providers)

        self.assertEqual(result, "Response from Groq")

    def test_first_fallback(self):

        providers = {
            "groq": failed_provider(),
            "gemini": successful_provider("Gemini"),
            "ollama": successful_provider("Ollama"),
        }

        result = self.run_with_providers(providers)

        self.assertEqual(result, "Response from Gemini")

    def test_second_fallback(self):

        providers = {
            "groq": failed_provider(),
            "gemini": failed_provider(),
            "ollama": successful_provider("Ollama"),
        }

        result = self.run_with_providers(providers)

        self.assertEqual(result, "Response from Ollama")

    def test_all_providers_fail(self):

        providers = {
            "groq": failed_provider(),
            "gemini": failed_provider(),
            "ollama": failed_provider(),
        }

        with self.assertRaises(TimeoutError):
            self.run_with_providers(providers)

    def test_non_recoverable_error(self):

        providers = {
            "groq": failed_provider(ValueError),
            "gemini": successful_provider("Gemini"),
            "ollama": successful_provider("Ollama"),
        }

        with self.assertRaises(ValueError):
            self.run_with_providers(providers)

    def test_fallback_disabled(self):

        providers = {
            "groq": failed_provider(),
            "gemini": successful_provider("Gemini"),
            "ollama": successful_provider("Ollama"),
        }

        with patch(
            "app.core.llm.settings.LLM_FALLBACK_ENABLED",
            False,
        ):
            with self.assertRaises(TimeoutError):
                self.run_with_providers(providers)


if __name__ == "__main__":
    unittest.main(verbosity=2)