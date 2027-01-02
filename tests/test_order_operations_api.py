import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
import database


class OrderOperationsApiTests(unittest.TestCase):

  def setUp(self):
    self.temp_dir = tempfile.TemporaryDirectory()
    self.previous_cwd = os.getcwd()
    os.chdir(self.temp_dir.name)
    self.database_url_patch = patch.object(database, "DATABASE_URL", None)
    self.database_url_patch.start()
    database.init_db()
    database.seed_sample_businesses_and_menus()
    self.client = TestClient(app)

    create_resp = self.client.post(
        "/businesses/101/orders",
        json={
            "customer_name": "Pavan",
            "customer_phone": "9876543210",
            "items": [{"menu_item_id": 1, "quantity": 1}],
        },
    )
    self.assertEqual(create_resp.status_code, 201)
    self.order_code = create_resp.json()["order_code"]

  def tearDown(self):
    self.database_url_patch.stop()
    os.chdir(self.previous_cwd)
    self.temp_dir.cleanup()

  def test_list_orders_and_filter_by_status(self):
    all_resp = self.client.get("/businesses/101/orders")
    self.assertEqual(all_resp.status_code, 200)
    self.assertEqual(len(all_resp.json()), 1)
    self.assertEqual(all_resp.json()[0]["order_code"], self.order_code)

    confirmed_resp = self.client.get("/businesses/101/orders?status=CONFIRMED")
    self.assertEqual(confirmed_resp.status_code, 200)
    self.assertEqual(confirmed_resp.json(), [])

  def test_valid_order_lifecycle_transitions_succeed(self):
    for next_status in ["CONFIRMED", "PREPARING", "READY", "COMPLETED"]:
      resp = self.client.patch(
          f"/businesses/101/orders/{self.order_code}/status",
          json={"status": next_status},
      )
      self.assertEqual(resp.status_code, 200)
      self.assertEqual(resp.json()["status"], next_status)

  def test_invalid_status_jump_returns_400(self):
    resp = self.client.patch(
        f"/businesses/101/orders/{self.order_code}/status",
        json={"status": "COMPLETED"},
    )
    self.assertEqual(resp.status_code, 400)
    self.assertIn("Cannot transition order", resp.json()["detail"])

  def test_other_business_cannot_access_or_update_order(self):
    # Business 202 has 0 orders even though Business 101 has 1 order
    list_other = self.client.get("/businesses/202/orders")
    self.assertEqual(list_other.status_code, 200)
    self.assertEqual(list_other.json(), [])

    patch_other = self.client.patch(
        f"/businesses/202/orders/{self.order_code}/status",
        json={"status": "CONFIRMED"},
    )
    self.assertEqual(patch_other.status_code, 404)


if __name__ == "__main__":
  unittest.main()
