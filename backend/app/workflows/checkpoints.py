"""Explicit checkpoint allowlist for AUREVO workflow models."""
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

# Only application models used by the shared travel state are trusted.
_ALLOWED = [
    ("app.schemas.planning", "TravelPlanningInput"),
    ("app.schemas.planning", "TravelDetails"),
    ("app.schemas.workflow", "WorkflowMetadata"),
    ("app.schemas.destination", "DestinationRecommendation"),
    ("app.schemas.destination", "DestinationRecommendations"),
    ("app.schemas.destination", "DestinationExplorationState"),
    ("app.schemas.destination", "DestinationUserAction"),
    ("app.schemas.destination", "DestinationFeasibilityResult"),
    ("app.schemas.destination", "CustomDestinationInput"),
    ("app.schemas.research", "TravelResearch"),
    ("app.schemas.supervisor", "SupervisorDecision"),
    ("app.schemas.transport", "TransportOption"),
    ("app.schemas.transport", "TransportRecommendations"),
    ("app.schemas.accommodation", "AccommodationOption"),
    ("app.schemas.accommodation", "AccommodationRecommendations"),
    ("app.schemas.budget", "BudgetAllocation"),
    ("app.schemas.itinerary", "TravelItinerary"),
    ("app.schemas.booking", "HumanApproval"),
    ("app.schemas.booking", "HotelBookingState"),
]


def travel_checkpoint_serializer():
    return JsonPlusSerializer(allowed_msgpack_modules=_ALLOWED)
