import os
import sqlite3
from datetime import datetime, timezone
import uuid
import psycopg
from dotenv import load_dotenv

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")  # Cloud PostgreSQL URL


def get_connection():
    if DATABASE_URL:
        return psycopg.connect(DATABASE_URL)
    return sqlite3.connect("bakery_orders.db")


def _ensure_payment_columns(cursor):
    """Add payment fields to existing databases without losing existing orders."""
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
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS businesses (
                id SERIAL PRIMARY KEY,
                name TEXT NOT NULL,
                business_type TEXT NOT NULL,
                is_active INTEGER DEFAULT 1
            )
        """)
        cursor.execute("""
                CREATE TABLE IF NOT EXISTS menu_items (
                    id SERIAL PRIMARY KEY,
                    business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
                    name TEXT NOT NULL,
                    price REAL NOT NULL,
                    category TEXT NOT NULL,
                    is_available INTEGER DEFAULT 1
                )
            """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_menu_items_business_id ON"
            " menu_items(business_id)"
        )
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS business_orders (
                id SERIAL PRIMARY KEY,
                order_code TEXT UNIQUE NOT NULL,
                business_id INTEGER NOT NULL REFERENCES businesses(id),
                customer_name TEXT NOT NULL,
                customer_phone TEXT NOT NULL,
                notes TEXT,
                total_amount REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDING',
                created_at TEXT NOT NULL
            )
        """)
        cursor.execute("""
                CREATE TABLE IF NOT EXISTS business_order_items (
                    id SERIAL PRIMARY KEY,
                    order_id INTEGER NOT NULL REFERENCES business_orders(id) ON DELETE CASCADE,
                    menu_item_id INTEGER NOT NULL REFERENCES menu_items(id),
                    item_name TEXT NOT NULL,
                    unit_price REAL NOT NULL,
                    quantity INTEGER NOT NULL,
                    line_total REAL NOT NULL
                )
            """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_business_orders_business_id ON"
            " business_orders(business_id)"
        )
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
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS businesses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                business_type TEXT NOT NULL,
                is_active INTEGER DEFAULT 1
            )
        """)
        cursor.execute("""
                CREATE TABLE IF NOT EXISTS menu_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
                    name TEXT NOT NULL,
                    price REAL NOT NULL,
                    category TEXT NOT NULL,
                    is_available INTEGER DEFAULT 1
                )
            """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_menu_items_business_id ON"
            " menu_items(business_id)"
        )
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS business_orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_code TEXT UNIQUE NOT NULL,
                business_id INTEGER NOT NULL REFERENCES businesses(id),
                customer_name TEXT NOT NULL,
                customer_phone TEXT NOT NULL,
                notes TEXT,
                total_amount REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDING',
                created_at TEXT NOT NULL
            )
        """)
        cursor.execute("""
                CREATE TABLE IF NOT EXISTS business_order_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_id INTEGER NOT NULL REFERENCES business_orders(id) ON DELETE CASCADE,
                    menu_item_id INTEGER NOT NULL REFERENCES menu_items(id),
                    item_name TEXT NOT NULL,
                    unit_price REAL NOT NULL,
                    quantity INTEGER NOT NULL,
                    line_total REAL NOT NULL
                )
            """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_business_orders_business_id ON"
            " business_orders(business_id)"
        )

    _ensure_payment_columns(cursor)
    conn.commit()
    conn.close()


def is_trusted_customer(chat_id: int) -> bool:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        ph = "%s" if DATABASE_URL else "?"
        cursor.execute(f"SELECT is_trusted FROM customer_trust WHERE customer_chat_id = {ph}", (chat_id,))
        row = cursor.fetchone()
        return bool(row and row[0] == 1)
    finally:
        conn.close()


def _insert_order(cursor, chat_id: int, customer_name: str, order_data: dict, status: str, payment_status: str):
    """Insert an order and assign its public code using the caller's transaction."""
    ph = "%s" if DATABASE_URL else "?"
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    values = (
        chat_id, customer_name, order_data["flavor"], order_data["weight_kg"],
        int(order_data["is_eggless"]), int(order_data["is_custom_design"]),
        order_data["message_on_cake"], order_data["pickup_time"],
        order_data["total_price"], order_data["advance_amount"],
        status, created_at, payment_status,
    )
    if DATABASE_URL:
        cursor.execute("""
            INSERT INTO orders (
                customer_chat_id, customer_name, flavor, weight_kg, is_eggless,
                is_custom_design, message_on_cake, pickup_time, total_price,
                advance_amount, status, created_at, payment_status
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
        """, values)
        row_id = cursor.fetchone()[0]
    else:
        cursor.execute("""
            INSERT INTO orders (
                customer_chat_id, customer_name, flavor, weight_kg, is_eggless,
                is_custom_design, message_on_cake, pickup_time, total_price,
                advance_amount, status, created_at, payment_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, values)
        row_id = cursor.lastrowid

    order_code = f"ORD-{100 + row_id}"
    cursor.execute(
        f"UPDATE orders SET order_code = {ph} WHERE id = {ph}",
        (order_code, row_id),
    )
    return order_code


def save_confirmed_order(chat_id: int, customer_name: str, order_data: dict) -> str:
    """Save a no-advance order in one transaction."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        order_code = _insert_order(
            cursor, chat_id, customer_name, order_data, "CONFIRMED", "NOT_REQUIRED"
        )
        conn.commit()
        return order_code
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def create_pending_payment_order(chat_id: int, customer_name: str, order_data: dict) -> str:
    """Persist an advance-required order in one transaction."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        order_code = _insert_order(
            cursor, chat_id, customer_name, order_data, "PENDING_PAYMENT", "CREATING"
        )
        conn.commit()
        return order_code
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def attach_payment_link(order_code: str, payment_link_id: str):
    conn = get_connection()
    try:
        cursor = conn.cursor()
        ph = "%s" if DATABASE_URL else "?"
        cursor.execute(
            f"UPDATE orders SET payment_link_id = {ph}, payment_status = 'LINK_CREATED' WHERE order_code = {ph} AND status = 'PENDING_PAYMENT'",
            (payment_link_id, order_code),
        )
        if cursor.rowcount != 1:
            raise ValueError("Could not attach Razorpay link to pending order")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def mark_payment_link_failed(order_code: str):
    conn = get_connection()
    try:
        cursor = conn.cursor()
        ph = "%s" if DATABASE_URL else "?"
        cursor.execute(
            f"UPDATE orders SET status = 'PAYMENT_LINK_FAILED', payment_status = 'FAILED' WHERE order_code = {ph} AND payment_status <> 'PAID'",
            (order_code,),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def confirm_paid_order(order_code: str, payment_link_id: str, amount_paid_paise: int, payment_id: str):
    """Confirm only the matching saved link and exact advance amount; safe for duplicate webhooks."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        ph = "%s" if DATABASE_URL else "?"
        cursor.execute(
            f"""SELECT customer_chat_id, customer_name, flavor, weight_kg, is_eggless,
                       message_on_cake, pickup_time, total_price, advance_amount, status, payment_status
                FROM orders WHERE order_code = {ph} AND payment_link_id = {ph}""",
            (order_code, payment_link_id),
        )
        row = cursor.fetchone()
        if not row:
            return {"status": "not_found"}
        if row[10] == "PAID":
            return {"status": "already_paid"}

        expected_paise = int(row[8]) * 100
        if int(amount_paid_paise) != expected_paise:
            return {"status": "amount_mismatch"}
        if row[9] != "PENDING_PAYMENT":
            return {"status": "order_not_pending"}

        cursor.execute(
            f"""UPDATE orders
                SET status = 'CONFIRMED', payment_status = 'PAID', payment_id = {ph}
                WHERE order_code = {ph} AND payment_link_id = {ph}
                  AND status = 'PENDING_PAYMENT' AND payment_status <> 'PAID'""",
            (payment_id, order_code, payment_link_id),
        )
        if cursor.rowcount != 1:
            conn.commit()
            return {"status": "already_paid"}

        customer_chat_id, customer_name, flavor, weight_kg, eggless, message, pickup, total, advance = row[:9]
        conn.commit()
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
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()



def confirm_mock_payment(order_code: str, customer_chat_id: int):
    """Simulate a successful demo payment for the customer who owns the pending order."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        ph = "%s" if DATABASE_URL else "?"
        cursor.execute(
            f"""SELECT customer_chat_id, customer_name, flavor, weight_kg, is_eggless,
                       message_on_cake, pickup_time, total_price, advance_amount, status,
                       payment_status, payment_link_id
                FROM orders WHERE order_code = {ph}""",
            (order_code,),
        )
        row = cursor.fetchone()
        if not row or int(row[0]) != int(customer_chat_id):
            return {"status": "not_found"}
        if row[10] == "MOCK_PAID":
            return {"status": "already_paid"}
        if row[9] != "PENDING_PAYMENT" or row[11] != f"MOCK-{order_code}":
            return {"status": "not_pending"}

        mock_payment_id = f"MOCK-PAY-{order_code}"
        cursor.execute(
            f"""UPDATE orders
                SET status = 'CONFIRMED', payment_status = 'MOCK_PAID', payment_id = {ph}
                WHERE order_code = {ph} AND customer_chat_id = {ph}
                  AND status = 'PENDING_PAYMENT' AND payment_link_id = {ph}
                  AND payment_status = 'LINK_CREATED'""",
            (mock_payment_id, order_code, customer_chat_id, f"MOCK-{order_code}"),
        )
        if cursor.rowcount != 1:
            conn.commit()
            return {"status": "already_paid"}

        conn.commit()
        return {
            "status": "confirmed",
            "order_code": order_code,
            "customer_chat_id": row[0],
            "customer_name": row[1],
            "flavor": row[2],
            "weight_kg": row[3],
            "total_price": row[7],
            "advance_amount": row[8],
            "pickup_time": row[6],
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_active_orders() -> list:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT order_code, customer_name, flavor, weight_kg, is_eggless,
                   message_on_cake, pickup_time, total_price, advance_amount
            FROM orders
            WHERE status = 'CONFIRMED'
            ORDER BY id DESC LIMIT 10
        """)
        return cursor.fetchall()
    finally:
        conn.close()

def seed_sample_businesses_and_menus() -> None:
  """Insert initial sample businesses & menu items only if businesses table is empty."""
  conn = get_connection()
  try:
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM businesses")
    if cursor.fetchone()[0] > 0:
      return

    ph = "%s" if DATABASE_URL else "?"
    cursor.execute(
        f"INSERT INTO businesses (id, name, business_type) VALUES ({ph}, {ph},"
        f" {ph})",
        (101, "Sweet Crumbs Bakery", "bakery"),
    )
    cursor.execute(
        f"INSERT INTO businesses (id, name, business_type) VALUES ({ph}, {ph},"
        f" {ph})",
        (202, "Spice Route Kitchen", "restaurant"),
    )
    items = [
        (101, "Chocolate Cake", 800.0, "Cakes"),
        (101, "Black Forest Cake", 600.0, "Cakes"),
        (202, "Chicken Biryani", 250.0, "Main Course"),
        (202, "Paneer Butter Masala", 220.0, "Main Course"),
    ]
    for item in items:
      cursor.execute(
          "INSERT INTO menu_items (business_id, name, price, category) VALUES"
          f" ({ph}, {ph}, {ph}, {ph})",
          item,
      )
    if DATABASE_URL:
      cursor.execute(
          "SELECT setval(pg_get_serial_sequence('businesses', 'id'), (SELECT"
          " MAX(id) FROM businesses))"
      )
    conn.commit()
  finally:
    conn.close()


def fetch_business_menu(conn, business_id: int) -> list[dict] | None:
  """Return list of menu item dicts for an active business, or None if business doesn't exist."""
  cursor = conn.cursor()
  ph = "%s" if DATABASE_URL else "?"

  cursor.execute(
      f"SELECT id FROM businesses WHERE id = {ph} AND is_active = 1",
      (business_id,),
  )
  if cursor.fetchone() is None:
    return None

  cursor.execute(
      f"""
        SELECT id, name, price, category
        FROM menu_items
        WHERE business_id = {ph} AND is_available = 1
        ORDER BY id ASC
        """,
      (business_id,),
  )
  rows = cursor.fetchall()
  return [
      {"id": row[0], "name": row[1], "price": float(row[2]), "category": row[3]}
      for row in rows
  ]

def create_business_order(
    conn,
    business_id: int,
    customer_name: str,
    customer_phone: str,
    notes: str | None,
    items: list[dict],
) -> dict | None:
  """Atomically validate business + menu items, calculate total server-side,

  and insert order + line items. Returns None if business not found,
  or raises ValueError if any menu item is invalid/unavailable for this
  business.
  """
  cursor = conn.cursor()
  ph = "%s" if DATABASE_URL else "?"

  try:
    cursor.execute(
        f"SELECT id FROM businesses WHERE id = {ph} AND is_active = 1",
        (business_id,),
    )
    if cursor.fetchone() is None:
      return None

    # Combine duplicate menu_item_ids in the same payload cleanly
    merged_quantities: dict[int, int] = {}
    for entry in items:
      mid = entry["menu_item_id"]
      merged_quantities[mid] = merged_quantities.get(mid, 0) + entry["quantity"]

    resolved_items: list[dict] = []
    total_amount = 0.0

    for menu_item_id, quantity in merged_quantities.items():
      cursor.execute(
          f"""
                SELECT id, name, price
                FROM menu_items
                WHERE id = {ph} AND business_id = {ph} AND is_available = 1
                """,
          (menu_item_id, business_id),
      )
      row = cursor.fetchone()
      if row is None:
        raise ValueError(
            f"Menu item {menu_item_id} is unavailable or does not belong to"
            f" business {business_id}"
        )

      unit_price = float(row[2])
      line_total = round(unit_price * quantity, 2)
      total_amount = round(total_amount + line_total, 2)
      resolved_items.append({
          "menu_item_id": row[0],
          "item_name": row[1],
          "unit_price": unit_price,
          "quantity": quantity,
          "line_total": line_total,
      })

    order_code = f"ORD-{uuid.uuid4().hex[:8].upper()}"
    created_at = datetime.now(timezone.utc).isoformat()

    if DATABASE_URL:
      cursor.execute(
          """
                INSERT INTO business_orders
                    (order_code, business_id, customer_name, customer_phone, notes, total_amount, status, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
          (
              order_code,
              business_id,
              customer_name,
              customer_phone,
              notes,
              total_amount,
              "PENDING",
              created_at,
          ),
      )
      order_id = cursor.fetchone()[0]
    else:
      cursor.execute(
          """
                INSERT INTO business_orders
                    (order_code, business_id, customer_name, customer_phone, notes, total_amount, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
          (
              order_code,
              business_id,
              customer_name,
              customer_phone,
              notes,
              total_amount,
              "PENDING",
              created_at,
          ),
      )
      order_id = cursor.lastrowid

    for item in resolved_items:
      cursor.execute(
          f"""
                INSERT INTO business_order_items
                    (order_id, menu_item_id, item_name, unit_price, quantity, line_total)
                VALUES ({ph}, {ph}, {ph}, {ph}, {ph}, {ph})
                """,
          (
              order_id,
              item["menu_item_id"],
              item["item_name"],
              item["unit_price"],
              item["quantity"],
              item["line_total"],
          ),
      )

    conn.commit()
    return {
        "id": order_id,
        "order_code": order_code,
        "business_id": business_id,
        "customer_name": customer_name,
        "customer_phone": customer_phone,
        "notes": notes,
        "total_amount": total_amount,
        "status": "PENDING",
        "items": resolved_items,
    }
  except Exception:
    conn.rollback()
    raise

VALID_ORDER_TRANSITIONS: dict[str, set[str]] = {
    "PENDING": {"CONFIRMED", "CANCELLED"},
    "CONFIRMED": {"PREPARING", "CANCELLED"},
    "PREPARING": {"READY", "CANCELLED"},
    "READY": {"COMPLETED"},
    "COMPLETED": set(),
    "CANCELLED": set(),
}


def fetch_business_orders(
    conn,
    business_id: int,
    status: str | None = None,
) -> list[dict] | None:
  """Return all orders (with line items) for an active business, optionally filtered by status.

  Returns None if business does not exist.
  """
  cursor = conn.cursor()
  ph = "%s" if DATABASE_URL else "?"

  cursor.execute(
      f"SELECT id FROM businesses WHERE id = {ph} AND is_active = 1",
      (business_id,),
  )
  if cursor.fetchone() is None:
    return None

  if status:
    cursor.execute(
        f"""
            SELECT id, order_code, business_id, customer_name, customer_phone, notes, total_amount, status
            FROM business_orders
            WHERE business_id = {ph} AND status = {ph}
            ORDER BY id DESC
            """,
        (business_id, status),
    )
  else:
    cursor.execute(
        f"""
            SELECT id, order_code, business_id, customer_name, customer_phone, notes, total_amount, status
            FROM business_orders
            WHERE business_id = {ph}
            ORDER BY id DESC
            """,
        (business_id,),
    )

  order_rows = cursor.fetchall()
  orders: list[dict] = []

  for row in order_rows:
    order_id = row[0]
    cursor.execute(
        f"""
            SELECT menu_item_id, item_name, unit_price, quantity, line_total
            FROM business_order_items
            WHERE order_id = {ph}
            ORDER BY id ASC
            """,
        (order_id,),
    )
    item_rows = cursor.fetchall()
    orders.append({
        "id": order_id,
        "order_code": row[1],
        "business_id": row[2],
        "customer_name": row[3],
        "customer_phone": row[4],
        "notes": row[5],
        "total_amount": float(row[6]),
        "status": row[7],
        "items": [
            {
                "menu_item_id": ir[0],
                "item_name": ir[1],
                "unit_price": float(ir[2]),
                "quantity": ir[3],
                "line_total": float(ir[4]),
            }
            for ir in item_rows
        ],
    })

  return orders


def update_business_order_status(
    conn,
    business_id: int,
    order_code: str,
    new_status: str,
) -> dict | None:
  """Transition an order's status for a specific business.

  Returns None if business or order is not found, or raises ValueError on
  invalid transition.
  """
  cursor = conn.cursor()
  ph = "%s" if DATABASE_URL else "?"

  cursor.execute(
      f"""
        SELECT id, order_code, business_id, customer_name, customer_phone, notes, total_amount, status
        FROM business_orders
        WHERE business_id = {ph} AND order_code = {ph}
        """,
      (business_id, order_code),
  )
  row = cursor.fetchone()
  if row is None:
    return None

  current_status = row[7]
  allowed_next = VALID_ORDER_TRANSITIONS.get(current_status, set())
  if new_status not in allowed_next:
    raise ValueError(
        f"Cannot transition order from {current_status} to {new_status}"
    )

  cursor.execute(
      f"""
        UPDATE business_orders
        SET status = {ph}
        WHERE id = {ph} AND business_id = {ph}
        """,
      (new_status, row[0], business_id),
  )
  conn.commit()

  cursor.execute(
      f"""
        SELECT menu_item_id, item_name, unit_price, quantity, line_total
        FROM business_order_items
        WHERE order_id = {ph}
        ORDER BY id ASC
        """,
      (row[0],),
  )
  item_rows = cursor.fetchall()

  return {
      "id": row[0],
      "order_code": row[1],
      "business_id": row[2],
      "customer_name": row[3],
      "customer_phone": row[4],
      "notes": row[5],
      "total_amount": float(row[6]),
      "status": new_status,
      "items": [
          {
              "menu_item_id": ir[0],
              "item_name": ir[1],
              "unit_price": float(ir[2]),
              "quantity": ir[3],
              "line_total": float(ir[4]),
          }
          for ir in item_rows
      ],
  }

