import time

from app.core.llm import get_provider_llm, get_provider_order

PROMPT = (
    "What is a capital of india?"
    "Answer in one short sentence.")

def check_provider(provider: str) -> bool:
    """Test individual LLM provider connectivity."""

    print("\n" + "=" * 60)
    print(f"Testing Provider: {provider.upper()}")
    print("=" * 60)

    start_time = time.perf_counter()

    try:
        llm = get_provider_llm(provider)

        response = llm.invoke(PROMPT)

        elapsed_time = time.perf_counter() - start_time

        if not response.content:
            raise ValueError("Model returned an empty response.")

        print("Status: SUCCESS")
        print(f"Response: {response.text}")
        print(f"Response Time: {elapsed_time:.2f} seconds")

        return True

    except Exception as error:
        elapsed_time = time.perf_counter() - start_time

        print("Status: FAILED")
        print(f"Error Type: {type(error).__name__}")
        print(f"Response Time: {elapsed_time:.2f} seconds")

        return False


def main():

    providers = get_provider_order()
    results = {}

    print("\nAUREVO LLM CONNECTIVITY TEST")
    print(f"Provider Order: {providers}")

    for provider in providers:
        results[provider] = check_provider(provider)

    print("\n" + "=" * 60)
    print("FINAL TEST SUMMARY")
    print("=" * 60)

    for provider, success in results.items():
        status = "PASSED" if success else "FAILED"

        print(f"{provider.upper()}: {status}")

    passed = sum(results.values())

    print(f"\nTotal Passed: {passed}/{len(results)}")

    if all(results.values()):
        print("All LLM providers are working successfully.")
    else:
        print("One or more LLM providers require attention.")
        raise SystemExit(1)


if __name__ == "__main__":
    main()