import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.schemas.orders import AIChatOrderExtraction, OrderItemCreate
import database


class ChatOrderApiTests(unittest.TestCase):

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

  @patch("app.main.extract_order_from_message")
  def test_chat_order_creates_persisted_order_from_ai_extraction(
      self, mock_extract
  ):
    mock_extract.return_value = AIChatOrderExtraction(
        items=[
            OrderItemCreate(menu_item_id=3, quantity=2),
            OrderItemCreate(menu_item_id=4, quantity=1),
        ],
        notes="Less spicy",
        clarification_needed=False,
        assistant_reply=(
            "Got it! Placing your order for 2 Chicken Biryani and 1 Paneer"
            " Butter Masala."
        ),
    )

    resp = self.client.post(
        "/businesses/202/chat-order",
        json={
            "customer_name": "Ram",
            "customer_phone": "9876543210",
            "message": (
                "Send 2 chicken biryani and 1 paneer butter masala, less spicy"
            ),
        },
    )
    self.assertEqual(resp.status_code, 200)
    data = resp.json()
    self.assertFalse(data["clarification_needed"])
    self.assertIsNotNone(data["order"])
    # 2 * 250 + 1 * 220 = 720
    self.assertEqual(data["order"]["total_amount"], 720.0)
    self.assertEqual(data["order"]["notes"], "Less spicy")

  @patch("app.main.extract_order_from_message")
  def test_chat_order_returns_clarification_without_creating_order(
      self, mock_extract
  ):
    mock_extract.return_value = AIChatOrderExtraction(
        items=[],
        notes=None,
        clarification_needed=True,
        assistant_reply=(
            "We only serve Chocolate Cake and Black Forest Cake at this"
            " bakery."
        ),
    )

    resp = self.client.post(
        "/businesses/101/chat-order",
        json={
            "customer_name": "Ram",
            "customer_phone": "9876543210",
            "message": "Do you have Chicken Biryani?",
        },
    )
    self.assertEqual(resp.status_code, 200)
    data = resp.json()
    self.assertTrue(data["clarification_needed"])
    self.assertIsNone(data["order"])

  def test_chat_order_missing_business_returns_404(self):
    resp = self.client.post(
        "/businesses/9999/chat-order",
        json={
            "customer_name": "Ram",
            "customer_phone": "9876543210",
            "message": "1 chocolate cake",
        },
    )
    self.assertEqual(resp.status_code, 404)


if __name__ == "__main__":
  unittest.main()
