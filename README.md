# AI-Powered Bakery Ordering Bot

A Telegram bot that turns a customer's cake request into a structured order — from understanding the message to calculating the price, saving the order, and tracking its confirmation.

I built this as a hands-on portfolio project to explore how an AI model can fit into a practical application. The demo uses a fictional bakery scenario; it is not a live bakery or commercial ordering service.

**Built with:** Python · Google Gemini · Pydantic · Telegram Bot API · PostgreSQL (Supabase) · Render

## Try the live bot

[**Open @BookfromBakerybot on Telegram**](https://t.me/BookfromBakerybot) and tap **Start** to try the ordering conversation.

## Demo video

[**Watch the 10-second bot demo**](screenshots/bakery-bot-demo.mp4)

The video shows the bot in action. You can also open the live Telegram demo above and try your own cake request.

## See it in action

The screenshots below are from the running Telegram demo.

| Starting a conversation | Reviewing an order |
| --- | --- |
| ![Telegram bot conversation](https://raw.githubusercontent.com/pavan3020/bakery-ai-commerce-bot/main/screenshots/sstart.png) | ![Order confirmation](https://raw.githubusercontent.com/pavan3020/bakery-ai-commerce-bot/main/screenshots/confirming.png) |

**Owner order queue**

![Owner order queue in Telegram](https://raw.githubusercontent.com/pavan3020/bakery-ai-commerce-bot/main/screenshots/owner_q.png)

## What it does

- **Understands natural-language cake requests.** Customers can describe what they want in English or Telugu-English. Gemini helps extract details, and Pydantic validates the structured result.
- **Keeps pricing predictable.** The application calculates prices and advance-payment requirements using Python rules rather than asking the AI model to invent a price.
- **Tracks the order lifecycle.** Orders are saved in Supabase PostgreSQL and move through pending-payment and confirmed states.
- **Provides an owner view.** An authorized Telegram account can use `/orders` to see confirmed orders.
- **Demonstrates a safe payment flow.** In mock mode, a customer confirms a pending order with its order-specific `PAY ORD-...` command. This records a simulated payment only — no money is collected.

## A few implementation decisions

I wanted the AI to help with language understanding without giving it control over important business rules. That is why the model extracts order details, while Python handles pricing and order-state changes.

The mock payment flow is also deliberate. It makes the project straightforward to run and demonstrate without connecting a real payment account. The command is tied to the Telegram chat that created the pending order, and repeating a completed payment command does not create another payment confirmation.

## Try the demo

The deployed portfolio version uses mock payments by default.

1. Open the Telegram bot and send `/start`.
2. Send a cake request, for example: `2kg chocolate truffle cake, Sunday 6pm, write Happy Birthday Ravi`.
3. Review the extracted details and reply `CONFIRM`.
4. If an advance is required, the bot creates a pending order and shows its order reference.
5. Reply with `PAY ` followed by the exact reference shown by the bot (for example, `PAY ORD-123`).
6. The bot records the simulated payment and confirms the order.
7. From the configured owner Telegram account, send `/orders` to view confirmed orders.

The order reference in this example is illustrative; use the reference returned by your own bot session.

## Run it yourself

### Requirements

- Python
- A Telegram bot token
- A Google Gemini API key
- A database connection (Supabase PostgreSQL for deployment; local SQLite is supported by the project)

### Configure environment variables

Set the following in your local environment or deployment dashboard:

- `GEMINI_API_KEY`
- `TELEGRAM_BOT_TOKEN`
- `OWNER_CHAT_ID`
- `DATABASE_URL` (use your Supabase PostgreSQL connection string; optional when using local SQLite)

For the portfolio demo, set:

```env
PAYMENT_PROVIDER=mock
```

Install dependencies and start the bot:

```bash
pip install -r requirements.txt
python telegram_bot.py
```

Never commit API keys, Telegram tokens, database passwords, or webhook secrets to the repository.

## Payment integration

Mock payments are the default and are all that is needed to try the project.

The repository also contains an optional Razorpay integration with a webhook that checks the HMAC-SHA256 signature and validates payment details against the saved order. It is retained as an additional implementation example, not as a requirement for running the demo. Only use it with authorized Razorpay Test Mode credentials and an account permitted to use Test Mode for this purpose. Do not use live payments for this portfolio project or provide inaccurate business details.

## Deployment

The bot has been deployed on Render. The start command is:

```bash
python telegram_bot.py
```

The deployment uses environment variables for its Telegram token, Gemini key, owner chat ID, database connection, and payment provider. Keep staging credentials and data separate from any unrelated production services.

## What I learned

This project gave me practical experience connecting an LLM to a real application workflow: validating model output, keeping business logic deterministic, persisting state in a database, handling Telegram interactions, and deploying a Python service. It also helped me think about safe demo design — especially keeping simulated payments clearly separate from real transactions.

## Tech stack

| Area | Technology |
| --- | --- |
| Application | Python |
| AI-assisted extraction | Google Gemini |
| Data validation | Pydantic |
| Chat interface | Telegram Bot API |
| Database | PostgreSQL / Supabase |
| Deployment | Render |
| Optional payment example | Razorpay Test Mode integration |

## Next improvements

- Add automated integration tests using a disposable test database.
- Expand validation and error-handling coverage for unusual or incomplete order requests.
- Explore a WhatsApp adapter as a separate interface to the same ordering workflow.
