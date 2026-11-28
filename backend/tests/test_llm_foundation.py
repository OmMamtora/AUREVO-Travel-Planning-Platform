import unittest

from unittest.mock import patch

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.runnables import Runnable
from langchain_core.tools import tool
from pydantic import BaseModel

from app.core.llm import get_llm, get_provider_llm, get_provider_order
from app.core.llm import get_structured_llm, get_tool_llm


class TestResponseSchema(BaseModel):
    message: str


@tool
def calculate_daily_budget(total_budget: float, duration_days: int) -> float:
    """Calculate the daily travel budget in INR."""

    if total_budget <= 0:
        raise ValueError("Total budget must be greater than zero.")

    if duration_days <= 0:
        raise ValueError("Duration must be greater than zero.")

    return round(total_budget / duration_days, 2)


class TestLLMFoundation(unittest.TestCase):

    def test_provider_order(self) -> None:
        """Verify the configured provider priority."""

        self.assertEqual(get_provider_order(), ["groq", "gemini", "ollama"])

    def test_provider_initialization(self) -> None:
        """Verify that all providers return valid chat models."""

        for provider in get_provider_order():
            with self.subTest(provider=provider):
                llm = get_provider_llm(provider)
                self.assertIsInstance(llm, BaseChatModel)

    def test_provider_caching(self) -> None:
        """Verify that initialized provider objects are reused."""

        for provider in get_provider_order():
            with self.subTest(provider=provider):
                first_llm = get_provider_llm(provider)
                second_llm = get_provider_llm(provider)

                self.assertIs(first_llm, second_llm)

    def test_llm_factory(self) -> None:
        """Verify normal LLM factory construction."""

        llm = get_llm()

        self.assertIsInstance(llm, Runnable)

    def test_structured_llm_factory(self) -> None:
        """Verify structured LLM factory construction."""

        llm = get_structured_llm(TestResponseSchema)

        self.assertIsInstance(llm, Runnable)

    def test_tool_llm_factory(self) -> None:
        """Verify tool-enabled LLM factory construction."""

        llm = get_tool_llm([calculate_daily_budget])

        self.assertIsInstance(llm, Runnable)

    def test_empty_tools(self) -> None:
        """Verify that empty tool lists are rejected."""

        with self.assertRaises(ValueError):
            get_tool_llm([])

    def test_fallback_disabled(self) -> None:
        """Verify that disabling fallback returns the primary model."""

        with patch("app.core.llm.settings.LLM_FALLBACK_ENABLED", False):
            llm = get_llm()

            self.assertIsInstance(llm, BaseChatModel)
            self.assertIs(llm, get_provider_llm("groq"))

    def test_budget_calculation(self) -> None:
        """Verify deterministic budget calculation."""

        result = calculate_daily_budget.invoke({
            "total_budget": 50000,
            "duration_days": 5,
        })

        self.assertEqual(result, 10000.0)

    def test_invalid_budget(self) -> None:
        """Verify that invalid budgets are rejected."""

        with self.assertRaises(ValueError):
            calculate_daily_budget.invoke({
                "total_budget": -5000,
                "duration_days": 5,
            })

    def test_invalid_duration(self) -> None:
        """Verify that invalid trip durations are rejected."""

        with self.assertRaises(ValueError):
            calculate_daily_budget.invoke({
                "total_budget": 50000,
                "duration_days": 0,
            })


if __name__ == "__main__":
    unittest.main(verbosity=2)