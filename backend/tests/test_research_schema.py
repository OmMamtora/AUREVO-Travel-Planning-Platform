import unittest

from copy import deepcopy
from datetime import date, datetime, timezone
from decimal import Decimal

from pydantic import ValidationError

from app.schemas.research import (
    ResearchSource,
    ResearchFinding,
    ExchangeRateInformation,
    EntryRequirements,
    TravelResearch,
)


class TestResearchSchema(unittest.TestCase):

    def setUp(self) -> None:
        """Prepare artificial research information for schema testing."""

        self.checked_at = datetime(2027, 1, 10, 10, tzinfo=timezone.utc)

        self.source_data = {
            "source_id": "source-001",
            "title": "Example Official Source",
            "authority": "official",
            "data_source": {
                "source_type": "web",
                "provider": "Example Test Provider",
                "source_url": "https://example.com/travel",
                "retrieved_at": self.checked_at,
            },
        }

        self.finding_data = {
            "finding_id": "finding-001",
            "category": "attractions",
            "title": "Example attraction",
            "description": "Artificial attraction information for testing.",
            "priority": "medium",
            "verification_status": "unverified",
        }

        self.exchange_data = {
            "base_currency": "USD",
            "target_currency": "INR",
            "exchange_rate": "85.00",
        }

        self.entry_data = {
            "destination_country_code": "ID",
            "nationality_country_code": "IN",
            "passport_country_code": "IN",
            "travel_purpose": "tourism",
            "verification_status": "unverified",
        }

        self.research_data = {
            "destination": "Bali",
            "country": "Indonesia",
            "country_code": "ID",
            "status": "partial",
            "findings": [self.finding_data],
            "exchange_rates": [self.exchange_data],
            "entry_requirements": self.entry_data,
        }

    def test_valid_source(self) -> None:
        """Verify that valid research sources are accepted."""

        source = ResearchSource(**self.source_data)

        self.assertEqual(source.authority, "official")

    def test_invalid_source_authority(self) -> None:
        """Verify that unsupported source authorities are rejected."""

        self.source_data["authority"] = "invalid"

        with self.assertRaises(ValidationError):
            ResearchSource(**self.source_data)

    def test_llm_cannot_be_official_source(self) -> None:
        """Verify that LLM sources cannot claim official authority."""

        self.source_data["data_source"]["source_type"] = "llm"

        with self.assertRaises(ValidationError):
            ResearchSource(**self.source_data)

    def test_source_timestamp_without_timezone(self) -> None:
        """Verify that source timestamps require timezone information."""

        self.source_data["data_source"]["retrieved_at"] = datetime(2027, 1, 10)

        with self.assertRaises(ValidationError):
            ResearchSource(**self.source_data)

    def test_valid_finding(self) -> None:
        """Verify that valid research findings are accepted."""

        finding = ResearchFinding(**self.finding_data)

        self.assertEqual(finding.category, "attractions")

    def test_invalid_category(self) -> None:
        """Verify that unsupported research categories are rejected."""

        self.finding_data["category"] = "invalid"

        with self.assertRaises(ValidationError):
            ResearchFinding(**self.finding_data)

    def test_verified_finding_without_source(self) -> None:
        """Verify that verified findings require sources."""

        self.finding_data["verification_status"] = "verified"
        self.finding_data["verified_at"] = self.checked_at

        with self.assertRaises(ValidationError):
            ResearchFinding(**self.finding_data)

    def test_verified_finding_without_timestamp(self) -> None:
        """Verify that verified findings require timestamps."""

        self.finding_data["verification_status"] = "verified"
        self.finding_data["sources"] = [self.source_data]

        with self.assertRaises(ValidationError):
            ResearchFinding(**self.finding_data)

    def test_verified_finding(self) -> None:
        """Verify the structure of a finding with external evidence."""

        self.finding_data["verification_status"] = "verified"
        self.finding_data["sources"] = [self.source_data]
        self.finding_data["verified_at"] = self.checked_at

        finding = ResearchFinding(**self.finding_data)

        self.assertEqual(finding.verification_status, "verified")

    def test_visa_finding_requires_official_source(self) -> None:
        """Verify that visa findings require official evidence."""

        self.source_data["authority"] = "commercial"

        self.finding_data["category"] = "visa"
        self.finding_data["verification_status"] = "verified"
        self.finding_data["sources"] = [self.source_data]
        self.finding_data["verified_at"] = self.checked_at

        with self.assertRaises(ValidationError):
            ResearchFinding(**self.finding_data)

    def test_duplicate_source_ids(self) -> None:
        """Verify that duplicate source identifiers are rejected."""

        self.finding_data["sources"] = [self.source_data, self.source_data]

        with self.assertRaises(ValidationError):
            ResearchFinding(**self.finding_data)

    def test_invalid_validity_period(self) -> None:
        """Verify that validity cannot end before verification."""

        self.finding_data["verified_at"] = self.checked_at
        self.finding_data["valid_until"] = datetime(2027, 1, 9, tzinfo=timezone.utc)

        with self.assertRaises(ValidationError):
            ResearchFinding(**self.finding_data)

    def test_valid_exchange_rate(self) -> None:
        """Verify that valid exchange rates are accepted."""

        exchange = ExchangeRateInformation(**self.exchange_data)

        self.assertEqual(exchange.exchange_rate, Decimal("85.00"))

    def test_negative_exchange_rate(self) -> None:
        """Verify that negative exchange rates are rejected."""

        self.exchange_data["exchange_rate"] = -85

        with self.assertRaises(ValidationError):
            ExchangeRateInformation(**self.exchange_data)

    def test_zero_exchange_rate(self) -> None:
        """Verify that zero exchange rates are rejected."""

        self.exchange_data["exchange_rate"] = 0

        with self.assertRaises(ValidationError):
            ExchangeRateInformation(**self.exchange_data)

    def test_invalid_identical_currency_rate(self) -> None:
        """Verify that identical currencies require a rate of one."""

        self.exchange_data["base_currency"] = "INR"

        with self.assertRaises(ValidationError):
            ExchangeRateInformation(**self.exchange_data)

    def test_verified_exchange_rate_without_source(self) -> None:
        """Verify that verified exchange rates require evidence."""

        self.exchange_data["verification_status"] = "verified"

        with self.assertRaises(ValidationError):
            ExchangeRateInformation(**self.exchange_data)

    def test_verified_exchange_rate(self) -> None:
        """Verify exchange rate evidence structure."""

        self.exchange_data["verification_status"] = "verified"
        self.exchange_data["checked_at"] = self.checked_at
        self.exchange_data["source"] = self.source_data

        exchange = ExchangeRateInformation(**self.exchange_data)

        self.assertEqual(exchange.verification_status, "verified")

    def test_unknown_entry_requirements(self) -> None:
        """Verify that unknown entry requirements remain unresolved."""

        entry = EntryRequirements(**self.entry_data)

        self.assertIsNone(entry.visa_required)
        self.assertIsNone(entry.passport_required)

    def test_unverified_visa_claim(self) -> None:
        """Verify that unverified visa claims are rejected."""

        self.entry_data["visa_required"] = True

        with self.assertRaises(ValidationError):
            EntryRequirements(**self.entry_data)

    def test_unverified_passport_claim(self) -> None:
        """Verify that unverified passport claims are rejected."""

        self.entry_data["passport_required"] = False

        with self.assertRaises(ValidationError):
            EntryRequirements(**self.entry_data)

    def test_verified_entry_without_source(self) -> None:
        """Verify that verified entry requirements need official evidence."""

        self.entry_data["verification_status"] = "verified"
        self.entry_data["verified_at"] = self.checked_at
        self.entry_data["visa_required"] = True
        self.entry_data["passport_required"] = True

        with self.assertRaises(ValidationError):
            EntryRequirements(**self.entry_data)

    def test_verified_entry_requirements(self) -> None:
        """Verify the structure of artificial entry requirement data."""

        self.entry_data["verification_status"] = "verified"
        self.entry_data["verified_at"] = self.checked_at
        self.entry_data["visa_required"] = True
        self.entry_data["passport_required"] = True
        self.entry_data["sources"] = [self.source_data]

        entry = EntryRequirements(**self.entry_data)

        self.assertTrue(entry.visa_required)
        self.assertTrue(entry.passport_required)

    def test_verified_entry_without_nationality(self) -> None:
        """Verify that nationality is required for entry verification."""

        self.entry_data["verification_status"] = "verified"
        self.entry_data["nationality_country_code"] = None
        self.entry_data["verified_at"] = self.checked_at
        self.entry_data["visa_required"] = True
        self.entry_data["passport_required"] = True
        self.entry_data["sources"] = [self.source_data]

        with self.assertRaises(ValidationError):
            EntryRequirements(**self.entry_data)

    def test_valid_travel_research(self) -> None:
        """Verify that valid travel research reports are accepted."""

        research = TravelResearch(**self.research_data)

        self.assertEqual(research.destination, "Bali")
        self.assertEqual(research.total_findings, 1)

    def test_invalid_research_dates(self) -> None:
        """Verify that invalid research travel dates are rejected."""

        self.research_data["travel_start_date"] = date(2027, 1, 15)
        self.research_data["travel_end_date"] = date(2027, 1, 10)

        with self.assertRaises(ValidationError):
            TravelResearch(**self.research_data)

    def test_duplicate_finding_ids(self) -> None:
        """Verify that duplicate finding identifiers are rejected."""

        self.research_data["findings"].append(deepcopy(self.finding_data))

        with self.assertRaises(ValidationError):
            TravelResearch(**self.research_data)

    def test_mismatched_entry_country(self) -> None:
        """Verify that entry requirements match the destination country."""

        self.entry_data["destination_country_code"] = "JP"

        with self.assertRaises(ValidationError):
            TravelResearch(**self.research_data)

    def test_completed_research_with_missing_information(self) -> None:
        """Verify that completed research cannot contain missing information."""

        self.research_data["status"] = "completed"
        self.research_data["missing_information"] = ["Visa requirements"]

        with self.assertRaises(ValidationError):
            TravelResearch(**self.research_data)

    def test_unverified_finding_count(self) -> None:
        """Verify the number of unresolved research findings."""

        research = TravelResearch(**self.research_data)

        self.assertEqual(research.verified_findings, 0)
        self.assertEqual(research.unverified_findings, 1)

    def test_critical_unverified_finding(self) -> None:
        """Verify that critical unresolved findings are detected."""

        self.finding_data["priority"] = "critical"

        research = TravelResearch(**self.research_data)

        self.assertTrue(research.has_critical_unverified_findings)

    def test_conflicting_information(self) -> None:
        """Verify that conflicting research findings are detected."""

        self.finding_data["verification_status"] = "conflicting"

        research = TravelResearch(**self.research_data)

        self.assertTrue(research.has_conflicting_information)

    def test_round_trip_serialization(self) -> None:
        """Verify that research state can be serialized and reconstructed."""

        research = TravelResearch(**self.research_data)

        data = research.model_dump(mode="json", round_trip=True)

        restored = TravelResearch.model_validate(data)

        self.assertEqual(restored, research)


if __name__ == "__main__":
    unittest.main(verbosity=2)