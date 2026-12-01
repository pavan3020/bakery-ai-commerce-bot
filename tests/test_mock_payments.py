import os
import tempfile
import unittest
from unittest.mock import patch

import database


class MockPaymentTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.previous_cwd = os.getcwd()
        os.chdir(self.temp_dir.name)
        self.database_url_patch = patch.object(database, "DATABASE_URL", None)
        self.database_url_patch.start()
        database.init_db()
        self.chat_id = 987654
        self.order = {
            "flavor": "Chocolate Truffle",
            "weight_kg": 2.0,
            "is_eggless": False,
            "is_custom_design": False,
            "message_on_cake": "Happy Birthday",
            "pickup_time": "Sunday 6 PM",
            "total_price": 1600,
            "advance_amount": 150,
        }
        self.order_code = database.create_pending_payment_order(
            self.chat_id, "Demo Customer", self.order
        )
        database.attach_payment_link(self.order_code, f"MOCK-{self.order_code}")

    def tearDown(self):
        self.database_url_patch.stop()
        os.chdir(self.previous_cwd)
        self.temp_dir.cleanup()

    def test_payment_confirms_only_the_owning_customer_order(self):
        result = database.confirm_mock_payment(self.order_code, self.chat_id)
        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(result["advance_amount"], 150)
        self.assertTrue(database.is_trusted_customer(self.chat_id))

    def test_another_customer_cannot_confirm_order(self):
        result = database.confirm_mock_payment(self.order_code, self.chat_id + 1)
        self.assertEqual(result["status"], "not_found")
        self.assertFalse(database.is_trusted_customer(self.chat_id))

    def test_repeated_mock_payment_is_idempotent(self):
        first = database.confirm_mock_payment(self.order_code, self.chat_id)
        second = database.confirm_mock_payment(self.order_code, self.chat_id)
        self.assertEqual(first["status"], "confirmed")
        self.assertEqual(second["status"], "already_paid")

        conn = database.get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT completed_orders FROM customer_trust WHERE customer_chat_id = ?",
                (self.chat_id,),
            )
            self.assertEqual(cursor.fetchone()[0], 1)
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
