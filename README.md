# 🎂 AI-Powered Bakery Order & Advance-Booking Bot

A portfolio demonstration of conversational commerce built with **Python**, **Google Gemini**, **Pydantic**, **PostgreSQL (Supabase)**, and the **Telegram Bot API**, deployable on **Render**.

> **Demo safety:** This repository defaults to a simulated payment provider. No payment gateway account, bank account, customer payment, or real money is required to demonstrate the payment workflow. The bakery is a fictional/demo scenario.

## Demo screenshots

These screenshots show the Telegram bot's customer interaction and owner order-management flow.

| Customer interaction | Order confirmation |
| --- | --- |
| ![Bot conversation](https://raw.githubusercontent.com/pavan3020/bakery-ai-commerce-bot/main/screenshots/sstart.png) | ![Order confirmation](https://raw.githubusercontent.com/pavan3020/bakery-ai-commerce-bot/main/screenshots/confirming.png) |

**Owner order queue**

![Owner orders](https://raw.githubusercontent.com/pavan3020/bakery-ai-commerce-bot/main/screenshots/owner_q.png)

## Features

- **Bilingual order extraction:** Gemini and Pydantic extract cake details from English and Telugu-English messages.
- **Deterministic pricing:** Python calculates menu prices and advance rules; the model does not set prices.
- **Telegram ordering:** Customers submit natural-language cake requests and confirm an order.
- **Supabase PostgreSQL:** Persists orders, payment state, and customer trust status.
- **Owner queue:** The configured owner can use `/orders` in Telegram to view confirmed orders.
- **Simulated advance payments:** A pending order becomes confirmed only after the customer enters the order-specific `PAY ORD-...` demo command.
- **Optional Razorpay integration:** The separate Razorpay path remains available for a developer who is authorized to use Razorpay Test Mode.

## Run the portfolio demo

### Environment variables

Configure your existing variables:

- `GEMINI_API_KEY`
- `TELEGRAM_BOT_TOKEN`
- `OWNER_CHAT_ID`
- `DATABASE_URL` (Supabase PostgreSQL connection string; optional for local SQLite)

Set:

```env
PAYMENT_PROVIDER=mock
```

Do not add Razorpay credentials for the mock demonstration. Never commit API keys, bot tokens, database passwords, or webhook secrets to GitHub.

### Try the bot

1. Open the Telegram bot and send `/start`.
2. Send a cake order that triggers the advance rule, for example: `2kg chocolate truffle cake, Sunday 6pm, write Happy Birthday Ravi`.
3. Review the extracted order and reply `CONFIRM`.
4. The bot creates a `PENDING_PAYMENT` order and displays a demo order reference, for example `ORD-123`.
5. Reply `PAY ORD-123` using the exact reference shown by the bot.
6. The bot records a **simulated** payment, changes the order to `CONFIRMED`, and sends a demo confirmation. No money is charged.
7. Try the same `PAY` command again; it should report that the demo payment was already recorded.
8. Use `/orders` from the configured owner Telegram account to see confirmed orders.

The mock payment command is bound to the Telegram chat that created the pending order. It cannot confirm another customer's order.

## Optional Razorpay Test Mode (not required for this portfolio demo)

The existing Razorpay integration is retained for future testing only. Use it only if Razorpay permits your account to use Test Mode for this purpose. Do not submit inaccurate business details or activate live payments for this demo.

To switch providers after obtaining authorized Test Mode access:

1. Set `PAYMENT_PROVIDER=razorpay` in the deployment environment.
2. Add `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET` using Test Mode credentials.
3. Add `RAZORPAY_WEBHOOK_SECRET`, a separate secret configured on the webhook.
4. Configure the webhook URL as `https://YOUR-RENDER-SERVICE.onrender.com/razorpay/webhook`.
5. Subscribe to `payment_link.paid` in Test Mode.

The webhook checks the HMAC-SHA256 signature and validates payment details against the saved order before confirmation. The webhook endpoint is disabled while `PAYMENT_PROVIDER=mock`.

## Database

On startup, `database.init_db()` creates the required tables and safely adds payment columns to an existing orders table:

- `payment_link_id`
- `payment_status`
- `payment_id`

Existing orders are retained.

## Deployment

The existing Render start command can remain:

```bash
python telegram_bot.py
```

The process runs the Telegram polling bot and a small HTTP health endpoint on Render's assigned `PORT`.

## Suggested resume description

**AI-Powered Bakery Ordering Bot | Python, Gemini API, Telegram, Supabase, Render**

Built a conversational ordering bot that extracts structured cake orders from English and Telugu-English messages using Gemini and Pydantic, applies deterministic pricing rules, stores orders in PostgreSQL, and manages pending/confirmed order states. Implemented an order-bound simulated payment workflow with idempotent confirmation and owner notifications, plus an optional Razorpay Test Mode webhook integration with HMAC signature verification.

## Roadmap

- [x] Conversational order extraction and pricing
- [x] Telegram ordering and owner queue
- [x] Supabase persistence and order states
- [x] Safe simulated payment flow for portfolio demos
- [x] Optional Razorpay Test Mode implementation (separate provider)
- [ ] Automated integration tests against a disposable test database
- [ ] Optional WhatsApp Cloud API adapter
