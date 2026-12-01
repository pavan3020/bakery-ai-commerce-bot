# 🎂 AI-Powered Bakery Order & Advance-Booking Backend

A mobile-first conversational commerce backend built with **Python**, **Google Gemini API**, **Pydantic**, **PostgreSQL (Supabase)**, and **Telegram Bot API**, deployed on **Render**.

## 🏗️ Architecture & Features

- **Bilingual order extraction:** Gemini and Pydantic parse English and Telugu-English cake orders.
- **Deterministic pricing:** Python calculates menu prices and advance rules; the model does not set prices.
- **Telegram ordering:** Customers create orders conversationally; the owner receives kitchen notifications and can use `/orders`.
- **Supabase PostgreSQL:** Persists orders and customer trust status.
- **Render health endpoint:** The existing HTTP server responds on Render's assigned `PORT` and also receives Razorpay webhooks.
- **Razorpay Payment Links:** Advance-required orders remain pending until a signed `payment_link.paid` webhook confirms the exact INR amount and matching payment-link reference. Repeated webhooks do not confirm or notify twice.

## 💳 Step 4A — Razorpay Test Mode setup

### 1. Install dependencies

Render installs packages from `requirements.txt`. It now includes the `razorpay` Python SDK.

### 2. Add Render environment variables

Keep the existing variables and add these in **Render → your service → Environment**:

- `RAZORPAY_KEY_ID` — Test Mode Key ID from Razorpay.
- `RAZORPAY_KEY_SECRET` — matching Test Mode Key Secret.
- `RAZORPAY_WEBHOOK_SECRET` — a webhook secret you choose in the Razorpay dashboard. It is separate from the API Key Secret.

Do not commit secrets to GitHub or put them in source files.

### 3. Configure the Razorpay webhook

In the Razorpay Test Mode dashboard, create a webhook with this URL:

```text
https://YOUR-RENDER-SERVICE.onrender.com/razorpay/webhook
```

Set the webhook secret to the exact value stored in `RAZORPAY_WEBHOOK_SECRET`, and subscribe to:

```text
payment_link.paid
```

The webhook endpoint verifies the HMAC-SHA256 signature using the unmodified request body. It then checks the paid link, captured payment, INR currency, payment-link association, database order reference, and exact advance amount before changing the order to `CONFIRMED`.

### 4. Payment behaviour

- Orders with ₹0 advance are saved as confirmed using the existing flow.
- Orders requiring an advance are saved as `PENDING_PAYMENT` and are not added to the confirmed kitchen queue.
- The bot sends the hosted Razorpay Payment Link to the customer.
- Only a verified successful payment changes the order to `CONFIRMED` and marks the customer trusted.
- Duplicate webhook deliveries are handled idempotently.

**Test Mode note:** This implementation creates a standard Razorpay Payment Link, whose checkout can offer UPI along with other enabled payment methods. It intentionally does not force the dedicated UPI-link mode. UPI availability depends on the payment methods enabled for the Razorpay account and test configuration. Razorpay currently documents a limit of 30 Payment Links per business in Test Mode. Test transactions do not move real money.

### 5. Test checklist

1. Keep Razorpay in Test Mode and deploy this feature branch to a staging Render service if possible.
2. Place a first-time order that triggers the ₹150 advance.
3. Confirm that the bot sends a Razorpay test payment link and the database row is `PENDING_PAYMENT`.
4. Complete the test payment using the test checkout options shown by Razorpay.
5. Confirm that the webhook logs a successful event, the order becomes `CONFIRMED`, and both customer and owner receive notifications.
6. Replay a webhook or send it again from Razorpay: the order and trust count must not be incremented again.
7. Confirm that a ₹0-advance order still follows the original flow.

## 🗃️ Database migration

On startup, `database.init_db()` safely adds these columns to an existing `orders` table:

- `payment_link_id`
- `payment_status`
- `payment_id`

Existing order records are retained.

## 🚀 Deployment notes

The existing Render start command can remain:

```bash
python telegram_bot.py
```

The process starts the Telegram long-polling bot and a threaded HTTP server on Render's `PORT`. Configure the webhook URL against that same Render service; no second web service is required.

## Roadmap

- [x] Step 4A: Razorpay Test Mode Payment Links and signed webhook confirmation (implementation branch).
- [ ] Step 4C: Meta WhatsApp Cloud API adapter.
- [ ] Pilot: Run a 2-week bakery trial and record conversion metrics.
