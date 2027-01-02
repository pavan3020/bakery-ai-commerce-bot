import os
from dotenv import load_dotenv
from google import genai
from google.genai import types
from app.schemas.orders import AIChatOrderExtraction

load_dotenv()

MODELS_TO_TRY = [
    "gemini-2.5-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.0-flash",
]


def _get_genai_client() -> genai.Client:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured")
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=60000),
    )


def extract_order_from_message(
    message: str,
    menu_items: list[dict],
) -> AIChatOrderExtraction:
    """Use Gemini structured output to map a natural-language customer message
    onto concrete menu_item_id + quantity pairs from the business's live menu.
    """
    if not menu_items:
        return AIChatOrderExtraction(
            items=[],
            notes=None,
            clarification_needed=True,
            assistant_reply="Sorry, this business currently has no available items on its menu.",
        )

    menu_lines = "\n".join(
        f"- ID {item['id']}: {item['name']} (Category: {item['category']}, Price: ₹{item['price']})"
        for item in menu_items
    )

    prompt = (
        "You are a helpful food-ordering assistant supporting English and Telugu-English.\n"
        "Map the customer's message strictly to the available menu items below.\n"
        "Rules:\n"
        "1. Only use menu_item_id values from the list below. Never invent IDs.\n"
        "2. If the customer asks a question, is unclear, or requests an item NOT on the menu, "
        "set clarification_needed=true, leave items empty, and politely explain what is available in assistant_reply.\n"
        "3. If one or more valid menu items can be ordered, set clarification_needed=false, "
        "populate items and any notes, and write a brief summary in assistant_reply.\n\n"
        f"Available Menu:\n{menu_lines}\n\n"
        f"Customer Message:\n{message}"
    )

    client = _get_genai_client()
    last_error: Exception | None = None

    for model_name in MODELS_TO_TRY:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=AIChatOrderExtraction,
                    temperature=0.1,
                ),
            )
            if response.parsed is not None:
                return response.parsed
            if response.text:
                return AIChatOrderExtraction.model_validate_json(response.text)
        except Exception as exc:
            last_error = exc
            continue

    raise RuntimeError(f"All Gemini models failed: {last_error}")
