import os
import sqlite3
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

    def _trust_row(self):
        conn = database.get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT completed_orders, is_trusted FROM customer_trust WHERE customer_chat_id = ?",
                (self.chat_id,),
            )
            return cursor.fetchone()
        finally:
            conn.close()

    def test_payment_confirms_order_without_marking_customer_trusted(self):
        result = database.confirm_mock_payment(self.order_code, self.chat_id)
        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(result["advance_amount"], 150)
        self.assertIsNone(self._trust_row())

    def test_another_customer_cannot_confirm_order(self):
        result = database.confirm_mock_payment(self.order_code, self.chat_id + 1)
        self.assertEqual(result["status"], "not_found")
        self.assertIsNone(self._trust_row())

    def test_repeated_mock_payment_is_idempotent_and_does_not_change_trust(self):
        first = database.confirm_mock_payment(self.order_code, self.chat_id)
        second = database.confirm_mock_payment(self.order_code, self.chat_id)
        self.assertEqual(first["status"], "confirmed")
        self.assertEqual(second["status"], "already_paid")
        self.assertIsNone(self._trust_row())

    def test_no_advance_order_is_saved_without_marking_customer_trusted(self):
        order = {**self.order, "advance_amount": 0}
        order_code = database.save_confirmed_order(
            self.chat_id, "Demo Customer", order
        )
        self.assertTrue(order_code.startswith("ORD-"))
        self.assertIsNone(self._trust_row())

    def test_order_insert_is_rolled_back_if_order_code_update_fails(self):
        conn = database.get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM orders")
            orders_before = cursor.fetchone()[0]
            cursor.execute("""
                CREATE TRIGGER fail_order_code_update
                BEFORE UPDATE OF order_code ON orders
                BEGIN
                    SELECT RAISE(ABORT, 'simulated order code update failure');
                END
            """)
            conn.commit()
        finally:
            conn.close()

        with self.assertRaises(sqlite3.IntegrityError):
            database.save_confirmed_order(
                self.chat_id, "Demo Customer", {**self.order, "advance_amount": 0}
            )

        conn = database.get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM orders")
            orders_after = cursor.fetchone()[0]
        finally:
            conn.close()

        self.assertEqual(orders_after, orders_before)


if __name__ == "__main__":
    unittest.main()
