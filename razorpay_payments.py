"""Razorpay UPI Payment Link helpers for bakery advance payments."""
import os

import razorpay


def create_upi_payment_link(order_code: str, customer_name: str, amount_rupees: int) -> dict:
    """Create a non-partial UPI Payment Link and return its id and hosted URL."""
    key_id = os.getenv("RAZORPAY_KEY_ID")
    key_secret = os.getenv("RAZORPAY_KEY_SECRET")
    if not key_id or not key_secret:
        raise RuntimeError("RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET must be configured")

    if amount_rupees <= 0:
        raise ValueError("Payment amount must be greater than zero")

    client = razorpay.Client(auth=(key_id, key_secret))
    link = client.payment_link.create({
        "upi_link": True,
        "amount": int(amount_rupees) * 100,
        "currency": "INR",
        "accept_partial": False,
        "reference_id": order_code,
        "description": f"Bakery advance for order {order_code}",
        "customer": {"name": customer_name or "Bakery Customer"},
        "notify": {"sms": False, "email": False},
        "reminder_enable": False,
        "notes": {"order_code": order_code},
    })

    link_id = link.get("id")
    short_url = link.get("short_url")
    if not link_id or not short_url:
        raise RuntimeError("Razorpay did not return a payment link id and short URL")

    return {"id": link_id, "short_url": short_url}
