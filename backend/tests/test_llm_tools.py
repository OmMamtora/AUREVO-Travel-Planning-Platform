import time

from langchain_core.tools import tool
from langchain_core.messages import HumanMessage, ToolMessage

from app.core.llm import  get_provider_llm, get_provider_order, get_tool_llm


@tool
def calculate_daily_budget(total_budget: float, duration_days: int) -> float:
    """Calculate the daily travel budget in INR."""

    if total_budget <= 0:
        raise ValueError("Total budget must be greater than zero.")

    if duration_days <= 0:
        raise ValueError("Duration must be greater than zero.")

    return round(total_budget / duration_days, 2)


TOOLS = [calculate_daily_budget]

TOTAL_BUDGET = 50000
DURATION_DAYS = 5
EXPECTED_RESULT = 10000.0

PROMPT = f"""
The user has a total travel budget of INR {TOTAL_BUDGET}
and wants to travel for {DURATION_DAYS} days.

Use the calculate_daily_budget tool to calculate
the daily travel budget.

Do not calculate the result yourself.
You must call the provided tool.
"""


def execute_tool_call(llm) -> None:
    """Verify tool selection, execution and final LLM response."""

    messages = [HumanMessage(content=PROMPT)]

    response = llm.invoke(messages)

    if not response.tool_calls:
        raise ValueError("The LLM did not generate a tool call.")

    if len(response.tool_calls) != 1:
        raise ValueError("Expected exactly one tool call.")

    tool_call = response.tool_calls[0]

    print(f"Tool Name: {tool_call['name']}")
    print(f"Tool Arguments: {tool_call['args']}")

    if tool_call["name"] != "calculate_daily_budget":
        raise ValueError("The LLM selected an unexpected tool.")

    if tool_call["args"].get("total_budget") != TOTAL_BUDGET:
        raise ValueError("Incorrect total budget argument.")

    if tool_call["args"].get("duration_days") != DURATION_DAYS:
        raise ValueError("Incorrect duration argument.")

    result = calculate_daily_budget.invoke(tool_call["args"])

    print(f"Tool Result: {result}")

    if result != EXPECTED_RESULT:
        raise ValueError("Incorrect tool calculation result.")

    messages.append(response)

    messages.append(
        ToolMessage(
            content=str(result),
            tool_call_id=tool_call["id"],
            name=tool_call["name"],
        )
    )

    final_response = llm.invoke(messages)

    if not final_response.content or final_response.tool_calls:
        raise ValueError("The LLM did not generate a final answer.")

    print(f"Final Response: {final_response.text}")


def check_provider(provider: str) -> bool:
    """Test tool calling for an individual LLM provider."""

    print("\n" + "=" * 60)
    print(f"Testing Provider: {provider.upper()}")
    print("=" * 60)

    start_time = time.perf_counter()

    try:
        llm = get_provider_llm(provider).bind_tools(TOOLS)

        execute_tool_call(llm)

        elapsed_time = time.perf_counter() - start_time

        print("Status: SUCCESS")
        print(f"Response Time: {elapsed_time:.2f} seconds")

        return True

    except Exception as error:
        print("Status: FAILED")
        print(f"Error Type: {type(error).__name__}")

        return False


def check_tool_factory() -> bool:
    """Test the centralized tool-enabled LLM factory."""

    print("\n" + "=" * 60)
    print("Testing Centralized Tool LLM Factory")
    print("=" * 60)

    start_time = time.perf_counter()

    try:
        llm = get_tool_llm(TOOLS)

        execute_tool_call(llm)

        elapsed_time = time.perf_counter() - start_time

        print("Status: SUCCESS")
        print(f"Factory Type: {type(llm).__name__}")
        print(f"Response Time: {elapsed_time:.2f} seconds")

        return True

    except Exception as error:
        print("Status: FAILED")
        print(f"Error Type: {type(error).__name__}")

        return False


def main() -> None:
    """Execute all LLM tool calling connectivity tests."""

    results = {}

    for provider in get_provider_order():
        results[provider] = check_provider(provider)

    results["tool_factory"] = check_tool_factory()

    print("\n" + "=" * 60)
    print("FINAL TEST SUMMARY")
    print("=" * 60)

    for name, success in results.items():
        status = "PASSED" if success else "FAILED"

        print(f"{name.upper()}: {status}")

    print(f"\nTotal Passed: {sum(results.values())}/{len(results)}")

    if not all(results.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()