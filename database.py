import os
import sqlite3
from datetime import datetime
import psycopg
from dotenv import load_dotenv

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")  # Cloud PostgreSQL URL


def get_connection():
    if DATABASE_URL:
        return psycopg.connect(DATABASE_URL)
    return sqlite3.connect("bakery_orders.db")


def _ensure_payment_columns(conn, cursor):
    """Add payment fields to existing Supabase/SQLite databases without losing orders."""
    if DATABASE_URL:
        cursor.execute("ALTER TABLE orders ADD COLUMN IF NOT EXISTS payment_link_id TEXT")
        cursor.execute("ALTER TABLE orders ADD COLUMN IF NOT EXISTS payment_status TEXT DEFAULT 'NOT_REQUIRED'")
        cursor.execute("ALTER TABLE orders ADD COLUMN IF NOT EXISTS payment_id TEXT")
    else:
        cursor.execute("PRAGMA table_info(orders)")
        existing = {row[1] for row in cursor.fetchall()}
        if "payment_link_id" not in existing:
            cursor.execute("ALTER TABLE orders ADD COLUMN payment_link_id TEXT")
        if "payment_status" not in existing:
            cursor.execute("ALTER TABLE orders ADD COLUMN payment_status TEXT DEFAULT 'NOT_REQUIRED'")
        if "payment_id" not in existing:
            cursor.execute("ALTER TABLE orders ADD COLUMN payment_id TEXT")


def init_db():
    conn = get_connection()
    cursor = conn.cursor()

    if DATABASE_URL:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id SERIAL PRIMARY KEY,
                order_code TEXT UNIQUE,
                customer_chat_id BIGINT,
                customer_name TEXT,
                flavor TEXT,
                weight_kg REAL,
                is_eggless INTEGER,
                is_custom_design INTEGER,
                message_on_cake TEXT,
                pickup_time TEXT,
                total_price INTEGER,
                advance_amount INTEGER,
                status TEXT DEFAULT 'CONFIRMED',
                created_at TEXT
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS customer_trust (
                customer_chat_id BIGINT PRIMARY KEY,
                completed_orders INTEGER DEFAULT 0,
                is_trusted INTEGER DEFAULT 0
            )
        """)
    else:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_code TEXT UNIQUE,
                customer_chat_id INTEGER,
                customer_name TEXT,
                flavor TEXT,
                weight_kg REAL,
                is_eggless INTEGER,
                is_custom_design INTEGER,
                message_on_cake TEXT,
                pickup_time TEXT,
                total_price INTEGER,
                advance_amount INTEGER,
                status TEXT DEFAULT 'CONFIRMED',
                created_at TEXT
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS customer_trust (
                customer_chat_id INTEGER PRIMARY KEY,
                completed_orders INTEGER DEFAULT 0,
                is_trusted INTEGER DEFAULT 0
            )
        """)

    _ensure_payment_columns(conn, cursor)
    conn.commit()
    conn.close()


def is_trusted_customer(chat_id: int) -> bool:
    conn = get_connection()
    cursor = conn.cursor()
    ph = "%s" if DATABASE_URL else "?"
    cursor.execute(f"SELECT is_trusted FROM customer_trust WHERE customer_chat_id = {ph}", (chat_id,))
    row = cursor.fetchone()
    conn.close()
    return bool(row and row[0] == 1)


def _insert_order(chat_id: int, customer_name: str, order_data: dict, status: str, payment_status: str):
    """Insert an order and assign its public order code."""
    conn = get_connection()
    cursor = conn.cursor()
    ph = "%s" if DATABASE_URL else "?"

    values = (
        chat_id, customer_name, order_data["flavor"], order_data["weight_kg"],
        int(order_data["is_eggless"]), int(order_data["is_custom_design"]),
        order_data["message_on_cake"], order_data["pickup_time"],
        order_data["total_price"], order_data["advance_amount"],
        datetime.now().strftime("%Y-%m-%d %H:%M"),
    )
    cursor.execute(f"""
        INSERT INTO orders (
            customer_chat_id, customer_name, flavor, weight_kg, is_eggless,
            is_custom_design, message_on_cake, pickup_time, total_price,
            advance_amount, status, created_at, payment_status
        ) VALUES ({ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph})
    """, values + (status, datetime.now().strftime("%Y-%m-%d %H:%M"), payment_status))

    if DATABASE_URL:
        # PostgreSQL's sequence-backed id is available through RETURNING.
        # The INSERT above intentionally remains portable; read the id using the unique
        # customer/time/order attributes in this transaction instead.
        cursor.execute("SELECT id FROM orders WHERE customer_chat_id = %s ORDER BY id DESC LIMIT 1", (chat_id,))
        row_id = cursor.fetchone()[0]
    else:
        row_id = cursor.lastrowid

    order_code = f"ORD-{100 + row_id}"
    cursor.execute(f"UPDATE orders SET order_code = {ph} WHERE id = {ph}", (order_code, row_id))
    conn.commit()
    conn.close()
    return order_code


def save_confirmed_order(chat_id: int, customer_name: str, order_data: dict) -> str:
    """Save a no-advance order as confirmed and retain the existing trust behaviour."""
    order_code = _insert_order(chat_id, customer_name, order_data, "CONFIRMED", "NOT_REQUIRED")

    conn = get_connection()
    cursor = conn.cursor()
    ph = "%s" if DATABASE_URL else "?"
    cursor.execute(f"""
        INSERT INTO customer_trust (customer_chat_id, completed_orders, is_trusted)
        VALUES ({ph}, 1, 1)
        ON CONFLICT(customer_chat_id) DO UPDATE SET
            completed_orders = customer_trust.completed_orders + 1,
            is_trusted = 1
    """, (chat_id,))
    conn.commit()
    conn.close()
    return order_code


def create_pending_payment_order(chat_id: int, customer_name: str, order_data: dict) -> str:
    """Persist an advance-required order but do not confirm it or trust the customer yet."""
    return _insert_order(chat_id, customer_name, order_data, "PENDING_PAYMENT", "CREATING")


def attach_payment_link(order_code: str, payment_link_id: str):
    conn = get_connection()
    cursor = conn.cursor()
    ph = "%s" if DATABASE_URL else "?"
    cursor.execute(
        f"UPDATE orders SET payment_link_id = {ph}, payment_status = 'LINK_CREATED' WHERE order_code = {ph}",
        (payment_link_id, order_code),
    )
    conn.commit()
    conn.close()


def mark_payment_link_failed(order_code: str):
    conn = get_connection()
    cursor = conn.cursor()
    ph = "%s" if DATABASE_URL else "?"
    cursor.execute(
        f"UPDATE orders SET status = 'PAYMENT_LINK_FAILED', payment_status = 'FAILED' WHERE order_code = {ph} AND payment_status <> 'PAID'",
        (order_code,),
    )
    conn.commit()
    conn.close()


def confirm_paid_order(order_code: str, payment_link_id: str, amount_paid_paise: int, payment_id: str | None):
    """
    Confirm a payment only when the saved link matches and the full advance amount
    was captured. The conditional update makes repeated webhooks idempotent.
    """
    conn = get_connection()
    cursor = conn.cursor()
    ph = "%s" if DATABASE_URL else "?"
    cursor.execute(
        f"""SELECT customer_chat_id, customer_name, flavor, weight_kg, is_eggless,
                   message_on_cake, pickup_time, total_price, advance_amount
            FROM orders WHERE order_code = {ph} AND payment_link_id = {ph}""",
        (order_code, payment_link_id),
    )
    row = cursor.fetchone()
    if not row:
        conn.close()
        return {"status": "not_found"}

    expected_paise = int(row[8]) * 100
    if int(amount_paid_paise) != expected_paise:
        conn.close()
        return {"status": "amount_mismatch"}

    cursor.execute(
        f"""UPDATE orders
            SET status = 'CONFIRMED', payment_status = 'PAID', payment_id = {ph}
            WHERE order_code = {ph} AND payment_link_id = {ph} AND payment_status <> 'PAID'""",
        (payment_id, order_code, payment_link_id),
    )
    if cursor.rowcount == 0:
        conn.commit()
        conn.close()
        return {"status": "already_paid"}

    customer_chat_id, customer_name, flavor, weight_kg, eggless, message, pickup, total, advance = row
    cursor.execute(f"""
        INSERT INTO customer_trust (customer_chat_id, completed_orders, is_trusted)
        VALUES ({ph}, 1, 1)
        ON CONFLICT(customer_chat_id) DO UPDATE SET
            completed_orders = customer_trust.completed_orders + 1,
            is_trusted = 1
    """, (customer_chat_id,))
    conn.commit()
    conn.close()

    return {
        "status": "confirmed",
        "order_code": order_code,
        "customer_chat_id": customer_chat_id,
        "customer_name": customer_name,
        "flavor": flavor,
        "weight_kg": weight_kg,
        "is_eggless": bool(eggless),
        "message_on_cake": message,
        "pickup_time": pickup,
        "total_price": total,
        "advance_amount": advance,
    }


def get_active_orders() -> list:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT order_code, customer_name, flavor, weight_kg, is_eggless,
               message_on_cake, pickup_time, total_price, advance_amount
        FROM orders
        WHERE status = 'CONFIRMED'
        ORDER BY id DESC LIMIT 10
    """)
    rows = cursor.fetchall()
    conn.close()
    return rows
