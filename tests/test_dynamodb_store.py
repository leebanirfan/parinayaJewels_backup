"""
tests/test_dynamodb_store.py - Mocked unit tests for STORAGE_MODE="dynamodb".

Uses unittest.mock so it NEVER touches live AWS resources or requires credentials.
Run with:
    python -m unittest discover -s tests -v
"""

from decimal import Decimal
import unittest
from unittest.mock import MagicMock, patch

from botocore.exceptions import ClientError, NoCredentialsError

from app import create_app


class DynamoDbStoreTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "STORAGE_MODE": "dynamodb",
                "AWS_REGION": "ap-south-1",
                "DYNAMODB_TABLE": "SouthIndianJewellery",
                "SECRET_KEY": "unit-test-session-secret",
                "ADMIN_PASSWORD_HASH": "",
            }
        )
        self.client = self.app.test_client()

    @patch("services.store.boto3.resource")
    def test_decimal_prices_converted_and_api_search_works(self, mock_resource):
        mock_table = MagicMock()
        mock_table.key_schema = [{"AttributeName": "id", "KeyType": "HASH"}]
        mock_table.scan.return_value = {
            "Items": [
                {
                    "id": "nk-100",
                    "name": "Temple Lakshmi Haram",
                    "category": "Necklaces",
                    "price": Decimal("185000"),
                    "description": "Antique bridal haram",
                    "image": "necklace.svg",
                    "featured": True,
                }
            ]
        }
        mock_resource.return_value.Table.return_value = mock_table

        resp = self.client.get("/api/search?q=lakshmi")
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertEqual(len(payload), 1)
        self.assertEqual(payload[0]["price"], 185000)
        self.assertEqual(payload[0]["formatted_price"], "₹1,85,000")

    @patch("services.store.boto3.resource")
    def test_missing_credentials_shows_friendly_banner(self, mock_resource):
        mock_table = MagicMock()
        mock_table.key_schema = [{"AttributeName": "id", "KeyType": "HASH"}]
        mock_table.scan.side_effect = NoCredentialsError()
        mock_resource.return_value.Table.return_value = mock_table

        home_resp = self.client.get("/")
        self.assertEqual(home_resp.status_code, 200)
        self.assertIn(b"AWS credentials were not found", home_resp.data)

        api_resp = self.client.get("/api/search?q=ring")
        self.assertEqual(api_resp.status_code, 503)

    @patch("services.store.boto3.resource")
    def test_resource_not_found_shows_friendly_error(self, mock_resource):
        mock_table = MagicMock()
        mock_table.key_schema = [{"AttributeName": "id", "KeyType": "HASH"}]
        mock_table.scan.side_effect = ClientError(
            {"Error": {"Code": "ResourceNotFoundException", "Message": "Not found"}},
            "Scan",
        )
        mock_resource.return_value.Table.return_value = mock_table

        resp = self.client.get("/search?q=gold")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"was not found in the configured region", resp.data)


if __name__ == "__main__":
    unittest.main()
