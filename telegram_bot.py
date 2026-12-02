import os
import json
import hmac
import hashlib
import threading
import urllib.request
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

import database
from razorpay_payments import create_payment_link

# --- 1. LOAD ENVIRONMENT VARIABLES ---
load_dotenv()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
OWNER_CHAT_ID = int(os.getenv("OWNER_CHAT_ID", "0"))
RAZORPAY_WEBHOOK_SECRET = os.getenv("RAZORPAY_WEBHOOK_SECRET")
PAYMENT_PROVIDER = os.getenv("PAYMENT_PROVIDER", "mock").strip().lower()

# Initialize Cloud PostgreSQL (Supabase) or local SQLite, including safe payment-column migrations.
database.init_db()

client = genai.Client(
    api_key=GEMINI_API_KEY,
    http_options=types.HttpOptions(timeout=60000),
)

PENDING_CARTS = {}


# --- 2. STRUCTURED AI SCHEMA ---
class CakeOrderExtraction(BaseModel):
    flavor: str = Field(description="Cake flavor, e.g., Black Forest, Chocolate Truffle, Butterscotch")
    weight_kg: float = Field(description="Weight in kg, e.g., 0.5, 1.0, 2.0")
    is_eggless: bool = Field(description="True if customer asked for eggless, False otherwise")
    is_custom_design: bool = Field(description="True if photo cake, fondant, or special theme design")
    message_on_cake: str = Field(description="Text to write on the cake, or 'None' if not specified")
    pickup_time: str = Field(description="Requested pickup day and time")


MENU_PRICES_PER_KG = {
    "black forest": 600,
    "pineapple": 550,
    "butterscotch": 650,
    "chocolate truffle": 800,
}

MODELS_TO_TRY = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]


def analyze_cake_order(message: str, is_trusted: bool) -> dict | None:
    response = None
    for model_name in MODELS_TO_TRY:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=(
                    "You are a friendly bakery assistant in Andhra Pradesh. Extract cake details from this "
                    f"English or Telugu-English message accurately:\n\n{message}"
                ),
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=CakeOrderExtraction,
                ),
            )
            break
        except Exception as e:
            print(f"{model_name} busy ({e}), trying fallback...")

    if response is None:
        return None

    order = CakeOrderExtraction.model_validate_json(response.text)
    base_rate = MENU_PRICES_PER_KG.get(order.flavor.lower(), 700)
    total_price = int(base_rate * order.weight_kg) + (50 if order.is_eggless else 0)

    needs_token = (
        not is_trusted
        and (order.is_custom_design or order.weight_kg >= 2.0 or total_price >= 1000)
    )
    advance_amount = 150 if needs_token else 0

    return {
        **order.model_dump(),
        "total_price": total_price,
        "advance_amount": advance_amount,
    }


# --- 3. TELEGRAM COMMANDS & HANDLERS ---
async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 *Welcome to Our Bakery AI Assistant!*\n\n"
        "Type your cake order naturally in *English or Telugu-English*.\n"
        "_Example:_ `1kg chocolate truffle eggless kavali Sunday 6pm ki, write Happy Birthday Ravi`\n\n"
        "_(Owner Mobile Command: type /orders to see today's kitchen queue)_",
        parse_mode="Markdown",
    )


async def owner_orders_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.id != OWNER_CHAT_ID:
        await update.message.reply_text("⛔ Unauthorized: Owner access only.")
        return

    orders = database.get_active_orders()
    if not orders:
        await update.message.reply_text("📋 No confirmed orders in the queue yet.")
        return

    lines = ["📋 *Active Kitchen Queue (Mobile Dashboard)*\n━━━━━━━━━━━━━━━━━━━━"]
    for o in orders:
        code, cust, flavor, wt, eggless, msg, pickup, total, adv = o
        lines.append(
            f"• *{code}* | {flavor} ({wt}kg, {'Eggless' if eggless else 'Reg'})\n"
            f"  ✍️ _{msg}_ | ⏰ {pickup}\n"
            f"  👤 {cust} | 💰 ₹{total} (Adv: ₹{adv})"
        )
    await update.message.reply_text("\n\n".join(lines), parse_mode="Markdown")


async def _send_new_order_alert(context: ContextTypes.DEFAULT_TYPE, order_code: str, customer_name: str, cart: dict):
    owner_alert = (
        f"🔔 *NEW CAKE ORDER ({order_code})*\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"👤 *Customer:* {customer_name}\n"
        f"🎂 *Cake:* {cart['flavor']} ({cart['weight_kg']} kg, {'Eggless 🟢' if cart['is_eggless'] else 'Regular'})\n"
        f"✍️ *Write:* {cart['message_on_cake']}\n"
        f"⏰ *Pickup:* {cart['pickup_time']}\n"
        f"💰 *Bill:* ₹{cart['total_price']} | *Advance:* ₹{cart['advance_amount']}"
    )
    await context.bot.send_message(chat_id=OWNER_CHAT_ID, text=owner_alert, parse_mode="Markdown")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    customer_name = update.effective_user.first_name or "Customer"
    user_text = update.message.text.strip()

    if user_text.upper().startswith("PAY "):
        if PAYMENT_PROVIDER != "mock":
            await update.message.reply_text("Demo payments are disabled because the configured provider is not mock.")
            return
        order_code = user_text.split(maxsplit=1)[1].strip().upper()
        result = database.confirm_mock_payment(order_code, chat_id)
        if result["status"] == "already_paid":
            await update.message.reply_text(f"ℹ️ Demo payment for {order_code} was already recorded.")
            return
        if result["status"] != "confirmed":
            await update.message.reply_text("I couldn't find a pending demo order for you. Check the order reference and try again.")
            return
        await update.message.reply_text(
            f"🧪 Demo payment successful (simulation only; no money was charged).\n"
            f"🎉 Order {order_code} is now confirmed.\n"
            f"Advance recorded: ₹{result['advance_amount']}\n"
            f"Pickup: {result['pickup_time']}."
        )
        if OWNER_CHAT_ID:
            _send_telegram_message(
                OWNER_CHAT_ID,
                f"DEMO PAYMENT CONFIRMED (SIMULATED): {order_code}\n"
                f"Customer: {result['customer_name']}\n"
                f"Cake: {result['flavor']} ({result['weight_kg']} kg)\n"
                f"Advance (simulated): ₹{result['advance_amount']}\n"
                f"Pickup: {result['pickup_time']}"
            )
        return

    if user_text.upper() == "CONFIRM":
        cart = PENDING_CARTS.get(chat_id)
        if not cart:
            await update.message.reply_text("You don't have a pending order. Type your cake request first!")
            return

        if int(cart.get("advance_amount", 0)) > 0:
            if PAYMENT_PROVIDER not in ("mock", "razorpay"):
                await update.message.reply_text("⚠️ PAYMENT_PROVIDER must be set to 'mock' or 'razorpay'.")
                return

            order_code = None
            try:
                order_code = database.create_pending_payment_order(chat_id, customer_name, cart)
                if PAYMENT_PROVIDER == "mock":
                    database.attach_payment_link(order_code, f"MOCK-{order_code}")
                else:
                    payment_link = create_payment_link(
                        order_code=order_code,
                        customer_name=customer_name,
                        amount_rupees=int(cart["advance_amount"]),
                    )
                    database.attach_payment_link(order_code, payment_link["id"])
            except Exception as exc:
                if order_code:
                    database.mark_payment_link_failed(order_code)
                print(f"Payment setup failed for {order_code or 'new order'}: {exc}")
                await update.message.reply_text(
                    "⚠️ I couldn't set up the payment step. Your order is not confirmed. "
                    "Please try sending CONFIRM again in a minute."
                )
                return

            PENDING_CARTS.pop(chat_id, None)
            if PAYMENT_PROVIDER == "mock":
                await update.message.reply_text(
                    f"🧪 DEMO PAYMENT — no real money will be charged.\n"
                    f"Order reference: {order_code}\n"
                    f"Simulated advance: ₹{cart['advance_amount']}\n\n"
                    f"To simulate a successful payment, reply exactly: PAY {order_code}\n"
                    "The order will remain pending until you do this."
                )
            else:
                await update.message.reply_text(
                    f"💳 Your ₹{cart['advance_amount']} advance is required for this order.\n"
                    f"Order reference: {order_code}\n\n"
                    f"Pay securely using this Razorpay payment link:\n{payment_link['short_url']}\n\n"
                    "Your booking will be confirmed automatically after Razorpay verifies the payment.",
                    disable_web_page_preview=True,
                )
            return

        PENDING_CARTS.pop(chat_id, None)
        order_code = database.save_confirmed_order(chat_id, customer_name, cart)
        await update.message.reply_text(
            f"🎉 *Booking Confirmed! Order ID: {order_code}*\n"
            f"We'll send a reminder 2 hours before *{cart['pickup_time']}*.\n"
            f"_(Your order is confirmed with no advance payment.)_",
            parse_mode="Markdown",
        )
        if OWNER_CHAT_ID:
            await _send_new_order_alert(context, order_code, customer_name, cart)
        return

    await update.message.reply_text("⏳ _Checking menu & calculating price..._", parse_mode="Markdown")
    trusted = database.is_trusted_customer(chat_id)
    order_data = analyze_cake_order(user_text, trusted)

    if not order_data:
        await update.message.reply_text("⚠️ AI is momentarily busy—please try again in 15 seconds!")
        return

    PENDING_CARTS[chat_id] = order_data

    if trusted:
        payment_note = "🌟 *Trusted Regular Perk: Pay at Pickup (₹0 Advance)*"
    elif order_data["advance_amount"] > 0:
        payment_note = f"💳 *₹{order_data['advance_amount']} UPI advance required* (custom / high-value cake)"
    else:
        payment_note = "✅ *Pay at Pickup (₹0 Advance)*"

    summary = (
        f"🎂 *Cake Order Summary*\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"• *Flavor:* {order_data['flavor']} ({'Eggless 🟢' if order_data['is_eggless'] else 'Regular'})\n"
        f"• *Weight:* {order_data['weight_kg']} kg\n"
        f"• *Message:* {order_data['message_on_cake']}\n"
        f"• *Pickup:* {order_data['pickup_time']}\n"
        f"• *Total:* ₹{order_data['total_price']}\n"
        f"• *Payment:* {payment_note}\n\n"
        "Reply *CONFIRM* to continue."
    )
    await update.message.reply_text(summary, parse_mode="Markdown")


# --- 4. RAZORPAY WEBHOOK + RENDER HEALTH SERVER ---
def _send_telegram_message(chat_id: int, text: str):
    """Send a Telegram message from the HTTP webhook thread without sharing event loops."""
    if not TELEGRAM_BOT_TOKEN or not chat_id:
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    body = json.dumps({"chat_id": int(chat_id), "text": text}).encode("utf-8")
    request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            response.read()
    except Exception as exc:
        print(f"Telegram notification failed for chat {chat_id}: {exc}")


def _handle_razorpay_webhook(raw_body: bytes, signature: str | None):
    if not RAZORPAY_WEBHOOK_SECRET:
        raise RuntimeError("RAZORPAY_WEBHOOK_SECRET is not configured")
    if not signature:
        raise ValueError("Missing Razorpay signature")

    expected = hmac.new(
        RAZORPAY_WEBHOOK_SECRET.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise ValueError("Invalid Razorpay webhook signature")

    event_data = json.loads(raw_body.decode("utf-8"))
    if event_data.get("event") != "payment_link.paid":
        return "ignored"

    payload = event_data.get("payload", {})
    link_entity = payload.get("payment_link", {}).get("entity", {})
    payment_entity = payload.get("payment", {}).get("entity", {})

    if link_entity.get("status") != "paid":
        raise ValueError("Payment link is not marked paid")
    if link_entity.get("currency") != "INR":
        raise ValueError("Unexpected payment-link currency")
    if not payment_entity or payment_entity.get("status") != "captured":
        raise ValueError("Razorpay payment is not captured")
    if payment_entity.get("currency") not in (None, "", "INR"):
        raise ValueError("Unexpected captured-payment currency")

    link_id = str(link_entity.get("id") or "")
    payment_id = str(payment_entity.get("id") or "")
    link_order_id = str(link_entity.get("order_id") or "")
    payment_order_id = str(payment_entity.get("order_id") or "")
    amount_paid_paise = int(link_entity.get("amount_paid") or 0)
    if not link_id or not payment_id or amount_paid_paise <= 0:
        raise ValueError("Payment link is missing its ID, payment ID, or paid amount")
    if not link_order_id or payment_order_id != link_order_id:
        raise ValueError("Captured payment does not belong to this payment link's order")
    if int(payment_entity.get("amount") or 0) != amount_paid_paise:
        raise ValueError("Payment-link paid amount does not match captured payment")

    result = database.confirm_paid_order(
        order_code=str(link_entity.get("reference_id") or ""),
        payment_link_id=link_id,
        amount_paid_paise=amount_paid_paise,
        payment_id=payment_id,
    )
    if result["status"] == "already_paid":
        return "duplicate"
    if result["status"] != "confirmed":
        raise ValueError(f"Could not confirm payment: {result['status']}")

    customer_text = (
        f"Payment received! Your bakery order {result['order_code']} is confirmed. "
        f"We received the ₹{result['advance_amount']} advance. "
        f"Pickup: {result['pickup_time']}."
    )
    owner_text = (
        f"NEW PAID CAKE ORDER: {result['order_code']}\n"
        f"Customer: {result['customer_name']}\n"
        f"Cake: {result['flavor']} ({result['weight_kg']} kg)\n"
        f"Pickup: {result['pickup_time']}\n"
        f"Total: ₹{result['total_price']} | Advance paid: ₹{result['advance_amount']}"
    )
    _send_telegram_message(result["customer_chat_id"], customer_text)
    if OWNER_CHAT_ID:
        _send_telegram_message(OWNER_CHAT_ID, owner_text)
    return "confirmed"


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Bakery AI Bot is Healthy!")

    def do_POST(self):
        if PAYMENT_PROVIDER != "razorpay":
            self.send_error(404, "Razorpay webhook is disabled in mock mode")
            return
        if self.path != "/razorpay/webhook":
            self.send_error(404, "Not Found")
            return

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(content_length)
            result = _handle_razorpay_webhook(
                raw_body,
                self.headers.get("X-Razorpay-Signature"),
            )
            self.send_response(200)
            self.end_headers()
            self.wfile.write(result.encode("utf-8"))
        except ValueError as exc:
            print(f"Rejected Razorpay webhook: {exc}")
            self.send_error(400, "Invalid webhook")
        except Exception as exc:
            print(f"Razorpay webhook processing error: {exc}")
            self.send_error(500, "Webhook processing failed")


def start_health_server():
    port = int(os.getenv("PORT", 10000))
    server = ThreadingHTTPServer(("0.0.0.0", port), HealthHandler)
    server.serve_forever()


if __name__ == "__main__":
    print("🤖 Bakery Bot (Cloud PostgreSQL + Render Ready) is LIVE!")
    threading.Thread(target=start_health_server, daemon=True).start()
    app = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("orders", owner_orders_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.run_polling()
