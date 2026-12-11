
import logging
from functools import lru_cache
from typing import Literal

import httpx

from google.genai.errors import ClientError, ServerError
from groq import (
    APIConnectionError,
    APITimeoutError,
    InternalServerError,
    RateLimitError,
)
from pydantic import BaseModel

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.runnables import Runnable, RunnableLambda
from langchain_core.tools import BaseTool
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langchain_ollama import ChatOllama

from app.core.config import settings


logger = logging.getLogger(__name__)

Provider = Literal["gemini", "groq", "ollama"]

PROVIDER_ORDER: tuple[Provider, ...] = ("groq", "gemini", "ollama")


class LLMProviderConfigurationError(ValueError):
    """Represent a provider that cannot be initialized."""


class LLMProviderTemporaryError(RuntimeError):
    """Represent a recoverable provider execution failure."""


RECOVERABLE_ERRORS = (
    TimeoutError,
    ConnectionError,
    httpx.TransportError,
    APIConnectionError,
    APITimeoutError,
    InternalServerError,
    RateLimitError,
    ServerError,
    LLMProviderConfigurationError,
    LLMProviderTemporaryError,
)


def resolve_temperature(temperature: float | None = None) -> float:
    """Resolve an agent-specific or default LLM temperature."""
    resolved = settings.LLM_TEMPERATURE if temperature is None else temperature

    if not 0 <= resolved <= 1:
        raise ValueError("LLM temperature must be between 0 and 1.")

    return resolved


def validate_provider_environment(provider: Provider) -> None:
    """Prevent Ollama initialization and execution in production."""
    if provider not in PROVIDER_ORDER:
        raise ValueError(f"Unsupported LLM provider: {provider}")

    if provider == "ollama" and not settings.ollama_enabled:
        raise LLMProviderConfigurationError(
            "Ollama is disabled in production."
        )


def create_gemini_llm(temperature: float | None = None) -> BaseChatModel:
    """Initialize Gemini using the requested temperature and timeout."""
    if settings.GOOGLE_API_KEY is None or not settings.GOOGLE_API_KEY.get_secret_value().strip():
        raise LLMProviderConfigurationError(
            "Google Gemini API key is not configured."
        )

    return ChatGoogleGenerativeAI(
        model=settings.GEMINI_MODEL,
        google_api_key=settings.GOOGLE_API_KEY,
        temperature=resolve_temperature(temperature),
        timeout=settings.LLM_TIMEOUT,
        max_retries=settings.LLM_MAX_RETRIES,
    )


def create_groq_llm(temperature: float | None = None) -> BaseChatModel:
    """Initialize Groq using the requested temperature and timeout."""
    if settings.GROQ_API_KEY is None or not settings.GROQ_API_KEY.get_secret_value().strip():
        raise LLMProviderConfigurationError(
            "Groq API key is not configured."
        )

    return ChatGroq(
        model=settings.GROQ_MODEL,
        api_key=settings.GROQ_API_KEY,
        temperature=resolve_temperature(temperature),
        timeout=settings.LLM_TIMEOUT,
        max_retries=settings.LLM_MAX_RETRIES,
    )


def create_ollama_llm(temperature: float | None = None) -> BaseChatModel:
    """Initialize Ollama exclusively in the local environment."""
    validate_provider_environment("ollama")

    return ChatOllama(
        model=settings.OLLAMA_MODEL,
        base_url=settings.OLLAMA_BASE_URL,
        temperature=resolve_temperature(temperature),
        client_kwargs={"timeout": settings.LLM_TIMEOUT},
    )


@lru_cache(maxsize=32)
def get_provider_llm(provider: Provider, temperature: float | None = None) -> BaseChatModel:
    """Return a cached provider model with the requested temperature."""
    validate_provider_environment(provider)

    resolved = resolve_temperature(temperature)

    if provider == "gemini":
        return create_gemini_llm(resolved)

    if provider == "groq":
        return create_groq_llm(resolved)

    if provider == "ollama":
        return create_ollama_llm(resolved)

    raise ValueError(f"Unsupported LLM provider: {provider}")


def get_provider_order() -> list[Provider]:
    """Return the environment-aware primary and fallback order."""
    primary = settings.LLM_PROVIDER

    validate_provider_environment(primary)

    if not settings.LLM_FALLBACK_ENABLED:
        return [primary]

    providers: list[Provider] = [primary]

    for provider in PROVIDER_ORDER:
        if provider == primary:
            continue

        if provider == "ollama" and not settings.ollama_enabled:
            continue

        if provider == "gemini" and not settings.LLM_GEMINI_FALLBACK_ENABLED:
            continue

        providers.append(provider)

    return providers


def create_lazy_provider(provider: Provider, temperature: float | None = None, schema: type[BaseModel] | None = None, tools: list[BaseTool] | None = None) -> Runnable:
    """Create a runnable that initializes its provider only when invoked."""
    resolved = resolve_temperature(temperature)

    def load_provider() -> Runnable:
        """Initialize and configure the requested provider."""
        validate_provider_environment(provider)

        model = get_provider_llm(provider, resolved)

        if schema is not None:
            return model.with_structured_output(schema)

        if tools is not None:
            return model.bind_tools(tools)

        return model

    def invoke_provider(inputs, config=None, **kwargs):
        """Execute a provider synchronously."""
        try:
            logger.debug("Invoking LLM provider: %s", provider)

            runnable = load_provider()

            return runnable.invoke(inputs, config=config, **kwargs)

        except ClientError as error:
            if error.code in (408, 429):
                logger.warning("Temporary Gemini failure: HTTP %s", error.code)
                raise LLMProviderTemporaryError(
                    "Gemini temporarily unavailable."
                ) from error

            raise

        except RECOVERABLE_ERRORS as error:
            logger.warning(
                "LLM provider %s failed: %s",
                provider,
                type(error).__name__,
            )
            raise

    async def ainvoke_provider(inputs, config=None, **kwargs):
        """Execute a provider asynchronously."""
        try:
            logger.debug("Invoking LLM provider asynchronously: %s", provider)

            runnable = load_provider()

            return await runnable.ainvoke(inputs, config=config, **kwargs)

        except ClientError as error:
            if error.code in (408, 429):
                logger.warning("Temporary Gemini failure: HTTP %s", error.code)
                raise LLMProviderTemporaryError(
                    "Gemini temporarily unavailable."
                ) from error

            raise

        except RECOVERABLE_ERRORS as error:
            logger.warning(
                "LLM provider %s failed: %s",
                provider,
                type(error).__name__,
            )
            raise

    return RunnableLambda(
        invoke_provider,
        afunc=ainvoke_provider,
        name=f"llm_{provider}",
    )


def build_llm_chain(temperature: float | None = None, schema: type[BaseModel] | None = None, tools: list[BaseTool] | None = None) -> Runnable:
    """Build a lazy LLM chain with environment-aware fallbacks."""
    resolved = resolve_temperature(temperature)
    providers = get_provider_order()

    runnables = [
        create_lazy_provider(
            provider=provider,
            temperature=resolved,
            schema=schema,
            tools=tools,
        )
        for provider in providers
    ]

    primary_llm = runnables[0]

    if len(runnables) == 1:
        return primary_llm

    return primary_llm.with_fallbacks(
        runnables[1:],
        exceptions_to_handle=RECOVERABLE_ERRORS,
    )


def get_llm(temperature: float | None = None) -> Runnable:
    """Return the primary LLM with configured lazy fallbacks."""
    return build_llm_chain(temperature=temperature)


def get_structured_llm(schema: type[BaseModel], *, temperature: float | None = None) -> Runnable:
    """Return a structured-output LLM with configured lazy fallbacks."""
    return build_llm_chain(
        temperature=temperature,
        schema=schema,
    )


def get_tool_llm(tools: list[BaseTool], *, temperature: float | None = None) -> Runnable:
    """Return a tool-enabled LLM with configured lazy fallbacks."""
    if not tools:
        raise ValueError("At least one tool must be provided.")

    return build_llm_chain(
        temperature=temperature,
        tools=tools,
    )
