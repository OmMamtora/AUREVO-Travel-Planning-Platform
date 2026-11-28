import time
import traceback

from pydantic import BaseModel, Field
from typing import Literal

from app.core.llm import get_provider_llm, get_provider_order, get_structured_llm


class DestinationTestSchema(BaseModel):

    destination: str = Field(min_length=1,description="Name of the travel destination",)
    country: str = Field(min_length=1,description="Country name",)
    country_code: str = Field(pattern=r"^[A-Z]{2}$",description="ISO 3166-1 alpha-2 country code",)
    regions: list[str] = Field(min_length=1,description="List of states, provinces or administrative regions covered by the trip",)
    trip_type: Literal["domestic", "international"]
    duration_days: int = Field(gt=0,description="Number of travel days",)
    estimated_budget_inr: float = Field(gt=0,description="Estimated total trip cost in INR",)
    local_currency: str = Field(pattern=r"^[A-Z]{3}$",description="ISO 4217 currency code",)
    visa_required: bool | None = Field(default=None,description="Visa requirement, null if unverified",)
    passport_required: bool | None = Field(default=None,description="Passport requirement, null if unverified",)
    highlights: list[str] = Field(min_length=1,description="Major attractions and experiences",)
    reason: str = Field(min_length=1,description="Reason for recommending this destination",)


class DestinationRecommendationsTestSchema(BaseModel):

    recommendations: list[DestinationTestSchema] = Field(min_length=2,description="List of recommended destinations",)


BUDGET_INR = 150000
DURATION_DAYS = 10


# PROMPT = f"""
# You are an AI travel planning assistant.

# User requirements:
# - Total budget: INR {BUDGET_INR}
# - Trip duration: {DURATION_DAYS} days

# For this test only, assume:
# - Traveller's home country is India.
# - Departure country is India.
# - One adult traveller.

# Recommend exactly two destinations:
# 1. One domestic destination within India.
# 2. One international destination outside India.

# Requirements:
# - Each destination must fit within the total budget.
# - Each trip must match the requested duration.
# - Include estimated transportation, accommodation,
#   food, activities and local travel in the total cost.
# - Use valid ISO country and currency codes.
# - Include at least three highlights per destination.
# - Do not present estimated prices as live prices.
# - Set visa_required and passport_required to null
#   because entry requirements have not been verified.
# - Do not invent verified availability or bookings.

# Return the response using the provided schema.
# """

PROMPT = f"""
You are an AI travel planning assistant.

USER REQUIREMENTS:
- Total budget: INR {BUDGET_INR}
- Trip duration: {DURATION_DAYS} days

TRAVELLER INFORMATION:
- Home country: India
- Departure country: India
- Number of travellers: 1 adult

TASK:

Recommend exactly TWO independent travel alternatives:

1. One domestic destination within India.
2. One international destination outside India.

IMPORTANT RULES:

- These are independent alternative trips.
- The user will select ONLY ONE destination.
- Do NOT combine the destinations into a single trip.
- Do NOT divide the budget between destinations.
- Do NOT divide the duration between destinations.

STRICT REQUIREMENTS:

- EACH destination must have a duration of exactly
  {DURATION_DAYS} days.

- EACH destination has access to the full budget
  of INR {BUDGET_INR}.

- EACH destination's estimated total cost must
  be less than or equal to INR {BUDGET_INR}.

- Include transportation, accommodation, food,
  activities and local travel in the estimated cost.

- The country field must contain the full country name.

- The country_code field must contain the ISO
  3166-1 alpha-2 country code.

  Correct example:
      country: India
      country_code: IN

  Incorrect example:
      country: IN
      country_code: IN

- Use valid ISO 4217 currency codes.

- Include at least three highlights per destination.

- Set visa_required and passport_required to null
  because entry requirements have not been verified.

- Do not present estimated prices as live prices.

- Do not invent verified availability or bookings.

BEFORE RETURNING THE RESPONSE, VERIFY:

1. Exactly two recommendations exist.
2. One recommendation is domestic.
3. One recommendation is international.
4. Both recommendations have duration_days equal
   to {DURATION_DAYS}.
5. Each recommendation independently fits within
   INR {BUDGET_INR}.
6. Country names and country codes are correct.
7. Visa and passport requirements are null.

Return the response using the provided schema.
"""



def validate_response(response):

    if not isinstance(response, DestinationRecommendationsTestSchema,):
        raise TypeError("Response is not a valid Pydantic object.")

    recommendations = response.recommendations

    if len(recommendations) != 2:
        raise ValueError("Expected exactly two recommendations.")

    trip_types = {
        destination.trip_type
        for destination in recommendations
    }

    if trip_types != {"domestic", "international"}:
        raise ValueError( "Both domestic and international trips are required.")

    for destination in recommendations:

        if destination.duration_days != DURATION_DAYS:
            raise ValueError(
                f"Invalid duration for {destination.destination}. "
                f"Expected {DURATION_DAYS} days, "
                f"received {destination.duration_days} days."
            )
        
        if destination.estimated_budget_inr > BUDGET_INR:
            raise ValueError(
                "Destination exceeds the user budget."
            )

        if (
            destination.trip_type == "domestic"
            and destination.country_code != "IN"
        ):
            raise ValueError(
                "Domestic destination must be within India."
            )

        if (
            destination.trip_type == "international"
            and destination.country_code == "IN"
        ):
            raise ValueError(
                "International destination must be outside India."
            )

        if len(destination.highlights) < 3:
            raise ValueError(
                "At least three highlights are required."
            )

        if (
            destination.visa_required is not None
            or destination.passport_required is not None
        ):
            raise ValueError(
                "Unverified entry requirements must be null."
            )


# def check_provider(provider):

#     print("\n" + "=" * 60)
#     print(f"Testing Provider: {provider.upper()}")
#     print("=" * 60)

#     start_time = time.perf_counter()

#     try:

#         llm = get_provider_llm(provider)

#         structured_llm = llm.with_structured_output(
#             DestinationRecommendationsTestSchema
#         )

#         response = structured_llm.invoke(PROMPT)

#         validate_response(response)

#         elapsed = time.perf_counter() - start_time

#         print("Status: SUCCESS")
#         print(f"Response Type: {type(response).__name__}")
#         print(response.model_dump_json(indent=4))
#         print(f"Response Time: {elapsed:.2f} seconds")

#         return True

#     except Exception as error:

#         print("Status: FAILED")
#         print(f"Error Type: {type(error).__name__}")

#         return False


def check_provider(provider):

    print("\n" + "=" * 60)
    print(f"Testing Provider: {provider.upper()}")
    print("=" * 60)

    start_time = time.perf_counter()
    response = None

    try:

        llm = get_provider_llm(provider)

        structured_llm = llm.with_structured_output(
            DestinationRecommendationsTestSchema
        )

        response = structured_llm.invoke(PROMPT)

        validate_response(response)

        elapsed = time.perf_counter() - start_time

        print("Status: SUCCESS")
        print(f"Response Type: {type(response).__name__}")
        print(response.model_dump_json(indent=4))
        print(f"Response Time: {elapsed:.2f} seconds")

        return True

    except Exception as error:

        elapsed = time.perf_counter() - start_time

        print("Status: FAILED")
        print(f"Error Type: {type(error).__name__}")
        print(f"Error Message: {error}")
        print(f"Response Time: {elapsed:.2f} seconds")

        if response is not None:
            print("\nGenerated Response:")

            if isinstance(response, BaseModel):
                print(response.model_dump_json(indent=4))
            else:
                print(response)

        print("\nComplete Traceback:")
        traceback.print_exc()

        return False
    

def check_structured_factory():

    print("\n" + "=" * 60)
    print("Testing Centralized Structured LLM Factory")
    print("=" * 60)

    start_time = time.perf_counter()

    try:

        llm = get_structured_llm(
            DestinationRecommendationsTestSchema
        )

        response = llm.invoke(PROMPT)

        validate_response(response)

        elapsed = time.perf_counter() - start_time

        print("Status: SUCCESS")
        print(f"Factory Type: {type(llm).__name__}")
        print(response.model_dump_json(indent=4))
        print(f"Response Time: {elapsed:.2f} seconds")

        return True

    except Exception as error:

        print("Status: FAILED")
        print(f"Error Type: {type(error).__name__}")
        print(f"Error Message: {error}")
        traceback.print_exc()

        return False


def main():

    results = {}

    for provider in get_provider_order():

        results[provider] = check_provider(provider)

    results["structured_factory"] = (
        check_structured_factory()
    )

    print("\n" + "=" * 60)
    print("FINAL TEST SUMMARY")
    print("=" * 60)

    for name, success in results.items():

        status = "PASSED" if success else "FAILED"

        print(f"{name.upper()}: {status}")

    print(
        f"\nTotal Passed: "
        f"{sum(results.values())}/{len(results)}"
    )

    if not all(results.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()