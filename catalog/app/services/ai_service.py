import logging

import httpx

from app.core.breaker import CircuitBreaker

logger = logging.getLogger(__name__)

MODEL = "openai/gpt-oss-20b"
SYSTEM_PROMPT = "You are a marketing copywriter for ShopNest. You write short push notifications."
PROMPT = (
    "Write ONE push notification for this product.\n"
    "Rules: maximum 25 words, mention the price, at most one emoji, no hashtags, "
    "reply with only the notification text.\n\n"
    "Product: {title}\nCategory: {category}\nPrice: ${price}\nDetails: {description}"
)


def prompt_for(product: dict) -> str:
    """The text we send to Groq. A missing value must not turn into the word None."""
    return PROMPT.format(**{
        **product,
        "category": product["category"] or "no category",
        "description": product["description"] or "no details",
    })


class AiService:
    """The one place that talks to Groq."""

    def __init__(self, client: httpx.AsyncClient, api_key: str, url: str):
        self.client = client
        self.api_key = api_key
        self.url = url
        self.breaker = CircuitBreaker()

    async def make_pitch(self, product: dict) -> str | None:
        if not self.breaker.allow():  # Groq keeps failing: do not even try
            return None
        try:
            response = await self.client.post(
                self.url,
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": MODEL,
                    "reasoning_effort": "low",
                    "max_completion_tokens": 300,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": prompt_for(product)},
                    ],
                },
            )
            response.raise_for_status()
            pitch = response.json()["choices"][0]["message"]["content"]
            if pitch.strip():
                self.breaker.success()
                return pitch.strip()
        except Exception as exc:
            self.breaker.failure()
            logger.warning("Groq call failed for product %s: %r", product["id"], exc)
        return None


def fallback_pitch(product: dict) -> str:
    return f"New arrival: {product['title']} for just ${product['price']}. Check it out!"
