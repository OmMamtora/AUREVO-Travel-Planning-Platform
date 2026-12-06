from functools import lru_cache
from typing import Literal
from pydantic import BaseModel


import httpx

from google.genai.errors import ServerError
from groq import APIConnectionError, APITimeoutError, InternalServerError, RateLimitError

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.runnables import Runnable
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langchain_ollama import ChatOllama
from langchain_core.tools import BaseTool


from app.core.config import settings


Provider = Literal["gemini","groq","ollama"]

PROVIDER_ORDER: tuple[Provider, ...] =("gemini","groq","ollama")

# Recoverable provider errors.
# Provider-specific rate-limit handling will be
# refined after connectivity testing.
RECOVERABLE_ERRORS = (TimeoutError,
                      ConnectionError,
                      httpx.TransportError,
                      APIConnectionError,
                      APITimeoutError,
                      InternalServerError,
                      RateLimitError,
                      ServerError)


def resolve_temperature( temperature: float | None = None,) -> float:
    """Resolve an agent-specific or default LLM temperature."""

    resolved = ( settings.LLM_TEMPERATURE if temperature is None else temperature)

    if not 0 <= resolved <= 1:
        raise ValueError("LLM temperature must be between 0 and 1.")
    return resolved

def create_gemini_llm(temperature: float | None = None,) -> BaseChatModel:
    """Initialize the Google Gemini Model."""
    if (settings.GOOGLE_API_KEY is None or not settings.GOOGLE_API_KEY.get_secret_value()):
        raise ValueError("Google Gemini API key is not found")
    
    return ChatGoogleGenerativeAI(
        model = settings.GEMINI_MODEL,
        google_api_key = settings.GOOGLE_API_KEY,
        temperature = settings.LLM_TEMPERATURE,
        max_retries = settings.LLM_MAX_RETRIES
    )

def create_groq_llm(temperature: float | None = None,) -> BaseChatModel:
    """Initialize the Groq Model."""
    if (settings.GROQ_API_KEY is None or not settings.GROQ_API_KEY.get_secret_value()):
        raise ValueError("Groq API key is not configured.")
    
    return ChatGroq(
        model = settings.GROQ_MODEL,
        api_key = settings.GROQ_API_KEY,
        temperature=settings.LLM_TEMPERATURE,
        timeout=settings.LLM_TIMEOUT,
        max_retries=settings.LLM_MAX_RETRIES
    )

def create_ollama_llm(temperature: float | None = None,) -> BaseChatModel:
    """Initialize the ollama model."""
    return ChatOllama(
        model=settings.OLLAMA_MODEL,
        base_url=settings.OLLAMA_BASE_URL,
        temperature=settings.LLM_TEMPERATURE,
        client_kwargs={
            "timeout" : settings.LLM_TIMEOUT
        }
    )


@lru_cache(maxsize=3)
def get_provider_llm(provider : Provider, temperature: float | None = None,) -> BaseChatModel:
    """Return an individual provider model."""

    if provider == "gemini":
        return create_gemini_llm()
    if provider == "groq":
        return create_groq_llm()
    if provider == "ollama":
        return create_ollama_llm()

    raise ValueError(f"Unsupported LLM provider: {provider}")

# def get_provider_order() -> BaseChatModel:
def get_provider_order() -> list[Provider]:
    """Return the configured primary and fallback order."""
    primary = settings.LLM_PROVIDER
    if not settings.LLM_FALLBACK_ENABLED:
        return [primary]

    return [primary,
            *[
                provider for provider in PROVIDER_ORDER
                if provider != primary
            ],
        ]


def get_llm() -> Runnable:
    """Return the primary LLM with configured fallbacks."""
    providers = get_provider_order()

    primary_llm = get_provider_llm(providers[0])

    if len(providers) == 1:
        return primary_llm

    fallback_llms = [
        get_provider_llm(provider)
        for provider in providers[1:]
    ]

    return primary_llm.with_fallbacks(fallback_llms, exceptions_to_handle=RECOVERABLE_ERRORS)


def get_structured_llm(schema: type[BaseModel],*,temperature: float | None = None,) -> Runnable:
    """Return an LLM with structured output support
    and configure provider fallbacks."""

    providers = get_provider_order()

    structured_models = [
        get_provider_llm(provider).with_structured_output(schema)
        for provider in providers
    ]

    primary_llm = structured_models[0]

    if len(structured_models) == 1:
        return primary_llm

    return primary_llm.with_fallbacks(structured_models[1:], 
                                      exceptions_to_handle=RECOVERABLE_ERRORS)


def get_tool_llm(tools: list[BaseTool]) -> Runnable:
    """Return a tool-enabled LLM with configured provider fallbacks."""

    if not tools:
        raise ValueError("At least one tool must be provided.")

    providers = get_provider_order()

    tool_models = [
        get_provider_llm(provider).bind_tools(tools)
        for provider in providers
    ]

    primary_llm = tool_models[0]

    if len(tool_models) == 1:
        return primary_llm

    return primary_llm.with_fallbacks(
        tool_models[1:],
        exceptions_to_handle=RECOVERABLE_ERRORS,
    )