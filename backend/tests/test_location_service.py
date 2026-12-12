import io
import json
import unittest

from unittest.mock import patch
from urllib.error import URLError

from app.integrations.location import geonames

from app.integrations.location.geonames import (
    CityLocation,
    InvalidLocationError,
    LocationServiceError,
    get_city_by_id,
    search_cities,
    validate_city_country,
)


class TestLocationService(unittest.TestCase):

    def setUp(self):
        self.pune = CityLocation(
            geoname_id=1259229,
            city="Pune",
            state="Maharashtra",
            country="India",
            country_code="IN",
        )

        self.provider_data = {
            "geonameId": 1259229,
            "name": "Pune",
            "adminName1": "Maharashtra",
            "countryName": "India",
            "countryCode": "IN",
            "fcl": "P",
        }

        username_patch = patch.object(
            geonames.settings,
            "GEONAMES_USERNAME",
            "test-user",
        )

        username_patch.start()
        self.addCleanup(username_patch.stop)

    def response(self, data):
        return io.BytesIO(
            json.dumps(data).encode("utf-8")
        )

    def test_search_cities(self):
        with patch.object(
            geonames,
            "urlopen",
            return_value=self.response({
                "geonames": [self.provider_data]
            }),
        ):
            results = search_cities("Pune")

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0], self.pune)

    def test_short_query_skips_provider(self):
        with patch.object(geonames, "urlopen") as provider:
            self.assertEqual(search_cities("P"), [])

        provider.assert_not_called()

    def test_empty_search_results(self):
        with patch.object(
            geonames,
            "urlopen",
            return_value=self.response({
                "geonames": []
            }),
        ):
            self.assertEqual(search_cities("Unknown"), [])

    def test_get_city_by_id(self):
        with patch.object(
            geonames,
            "urlopen",
            return_value=self.response(self.provider_data),
        ):
            result = get_city_by_id(1259229)

        self.assertEqual(result, self.pune)

    def test_valid_city_country(self):
        with patch.object(
            geonames,
            "get_city_by_id",
            return_value=self.pune,
        ):
            result = validate_city_country(
                1259229,
                "Pune",
                "IN",
            )

        self.assertEqual(result, self.pune)

    def test_country_mismatch(self):
        with patch.object(
            geonames,
            "get_city_by_id",
            return_value=self.pune,
        ):
            with self.assertRaises(InvalidLocationError):
                validate_city_country(
                    1259229,
                    "Pune",
                    "GB",
                )

    def test_city_mismatch(self):
        with patch.object(
            geonames,
            "get_city_by_id",
            return_value=self.pune,
        ):
            with self.assertRaises(InvalidLocationError):
                validate_city_country(
                    1259229,
                    "Mumbai",
                    "IN",
                )

    def test_invalid_id(self):
        with patch.object(geonames, "urlopen") as provider:
            with self.assertRaises(InvalidLocationError):
                get_city_by_id(0)

        provider.assert_not_called()

    def test_location_not_found(self):
        with patch.object(
            geonames,
            "urlopen",
            return_value=self.response({
                "status": {
                    "value": 15,
                    "message": "No result found",
                }
            }),
        ):
            with self.assertRaises(InvalidLocationError):
                get_city_by_id(999999999)

    def test_non_populated_location(self):
        data = self.provider_data | {"fcl": "A"}

        with patch.object(
            geonames,
            "urlopen",
            return_value=self.response(data),
        ):
            with self.assertRaises(InvalidLocationError):
                get_city_by_id(1259229)

    def test_provider_connection_failure(self):
        with patch.object(
            geonames,
            "urlopen",
            side_effect=URLError("Connection failed"),
        ):
            with self.assertRaises(LocationServiceError):
                get_city_by_id(1259229)

    def test_provider_timeout(self):
        with patch.object(
            geonames,
            "urlopen",
            side_effect=TimeoutError(),
        ):
            with self.assertRaises(LocationServiceError):
                search_cities("Pune")

    def test_missing_provider_configuration(self):
        with patch.object(
            geonames.settings,
            "GEONAMES_USERNAME",
            None,
        ):
            with self.assertRaises(LocationServiceError):
                search_cities("Pune")

    def test_provider_returns_wrong_id(self):
        data = self.provider_data | {
            "geonameId": 123456
        }

        with patch.object(
            geonames,
            "urlopen",
            return_value=self.response(data),
        ):
            with self.assertRaises(LocationServiceError):
                get_city_by_id(1259229)


if __name__ == "__main__":
    unittest.main()