"""Razorpay Payment Link helper for bakery advance payments."""
import os

import razorpay


def create_upi_payment_link(order_code: str, customer_name: str, amount_rupees: int) -> dict:
    """
    Create a standard Razorpay Payment Link and return its id and hosted URL.

    Test Mode does not support forcing a dedicated UPI-only link with
    upi_link=True. UPI appears as a payment option when enabled for the
    Razorpay account and available in the test checkout.
    """
    key_id = os.getenv("RAZORPAY_KEY_ID")
    key_secret = os.getenv("RAZORPAY_KEY_SECRET")
    if not key_id or not key_secret:
        raise RuntimeError("RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET must be configured")
    if not order_code or int(amount_rupees) <= 0:
        raise ValueError("A valid order reference and positive amount are required")

    client = razorpay.Client(auth=(key_id, key_secret))
    payload = {
        "amount": int(amount_rupees) * 100,
        "currency": "INR",
        "accept_partial": False,
        "reference_id": order_code,
        "description": f"Bakery advance for order {order_code}",
        "customer": {"name": (customer_name or "Bakery Customer")[:100]},
        "notify": {"sms": False, "email": False},
        "reminder_enable": False,
        "notes": {"order_code": order_code, "purpose": "bakery_advance"},
    }
    link = client.payment_link.create(payload)
    link_id = link.get("id")
    short_url = link.get("short_url")
    if not link_id or not short_url:
        raise RuntimeError("Razorpay did not return a payment link ID and short URL")
    return {"id": link_id, "short_url": short_url}
