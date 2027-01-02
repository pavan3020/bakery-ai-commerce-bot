import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
import database


class OrdersApiTests(unittest.TestCase):

  def setUp(self):
    self.temp_dir = tempfile.TemporaryDirectory()
    self.previous_cwd = os.getcwd()
    os.chdir(self.temp_dir.name)
    self.database_url_patch = patch.object(database, "DATABASE_URL", None)
    self.database_url_patch.start()
    database.init_db()
    database.seed_sample_businesses_and_menus()
    self.client = TestClient(app)

  def tearDown(self):
    self.database_url_patch.stop()
    os.chdir(self.previous_cwd)
    self.temp_dir.cleanup()

  def test_create_order_calculates_server_total_and_persists_items(self):
    payload = {
        "customer_name": "Ravi Kumar",
        "customer_phone": "9876543210",
        "notes": "Write Happy Birthday on top",
        "items": [
            {"menu_item_id": 1, "quantity": 2},
            {"menu_item_id": 2, "quantity": 1},
        ],
    }
    response = self.client.post("/businesses/101/orders", json=payload)
    self.assertEqual(response.status_code, 201)

    data = response.json()
    self.assertTrue(data["order_code"].startswith("ORD-"))
    self.assertEqual(data["business_id"], 101)
    self.assertEqual(data["status"], "PENDING")
    # 2 * 800 + 1 * 600 = 2200
    self.assertEqual(data["total_amount"], 2200.0)
    self.assertEqual(len(data["items"]), 2)

  def test_create_order_merges_duplicate_menu_item_ids(self):
    payload = {
        "customer_name": "Ananya",
        "customer_phone": "9123456789",
        "items": [
            {"menu_item_id": 1, "quantity": 1},
            {"menu_item_id": 1, "quantity": 2},
        ],
    }
    response = self.client.post("/businesses/101/orders", json=payload)
    self.assertEqual(response.status_code, 201)

    data = response.json()
    self.assertEqual(len(data["items"]), 1)
    self.assertEqual(data["items"][0]["quantity"], 3)
    self.assertEqual(data["total_amount"], 2400.0)

  def test_create_order_rejects_cross_tenant_menu_item_with_400(self):
    # Item 3 (Chicken Biryani) belongs to business 202, NOT bakery 101
    payload = {
        "customer_name": "Sneha",
        "customer_phone": "9988776655",
        "items": [{"menu_item_id": 3, "quantity": 1}],
    }
    response = self.client.post("/businesses/101/orders", json=payload)
    self.assertEqual(response.status_code, 400)
    self.assertIn("does not belong to business 101", response.json()["detail"])

  def test_create_order_for_missing_business_returns_404(self):
    payload = {
        "customer_name": "Karthik",
        "customer_phone": "9000011111",
        "items": [{"menu_item_id": 1, "quantity": 1}],
    }
    response = self.client.post("/businesses/9999/orders", json=payload)
    self.assertEqual(response.status_code, 404)
    self.assertEqual(response.json()["detail"], "Business not found")

  def test_create_order_with_empty_items_or_zero_quantity_returns_422(self):
    bad_payload = {
        "customer_name": "Test User",
        "customer_phone": "9000022222",
        "items": [{"menu_item_id": 1, "quantity": 0}],
    }
    response = self.client.post("/businesses/101/orders", json=bad_payload)
    self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
  unittest.main()

