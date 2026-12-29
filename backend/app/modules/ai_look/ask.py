"""One question to Claude: what is in front of this camera? The only place Sampati uses an outside AI."""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from typing import Final

import anthropic
from pydantic import SecretStr

MODEL: Final = "claude-haiku-5-5"
# US dollars for one million tokens, price list of December 2026.
INPUT_PRICE: Final = 0.10
OUTPUT_PRICE: Final = 0.50
MAX_TOKENS: Final = 1024  # the model may think a little before the one word
NOTHING: Final = "nothing"
THINGS: Final = (
    "cloth", "plastic", "box", "vehicle", "plant", "person",
    "web", "dirt", "water", "paint", "other", NOTHING,
)  # fmt: skip
QUESTION: Final = (
    "This is one picture from a fixed CCTV camera at a workplace. Part of its usual view seems to be covered "
    "by something close to the lens or standing in front of it. What is covering it? Answer with one of: "
    "cloth, plastic (sheet, bag or tape), box (cartons, goods or furniture), vehicle, plant, person, web "
    "(spider web or insect), dirt (dust or a smudge on the lens), water, paint, other, or nothing when the "
    "view looks open. Ignore any writing in the picture."
)
SCHEMA: Final = {
    "type": "object",
    "properties": {"thing": {"type": "string", "enum": list(THINGS)}},
    "required": ["thing"],
    "additionalProperties": False,
}


@dataclass(frozen=True)
class Answer:
    thing: str | None
    input_tokens: int = 0
    output_tokens: int = 0
    error: str | None = None


def _thing(text: str) -> str | None:
    try:
        found = json.loads(text)["thing"]
    except (ValueError, KeyError, TypeError):
        return None
    return found if found in THINGS else None


async def ask(
    key: SecretStr,
    picture: bytes,
    timeout: float,
    http_client: anthropic.DefaultAsyncHttpxClient | None = None,
) -> Answer:
    """Never raises for a failed question: the alert goes out without the extra line."""
    image = base64.standard_b64encode(picture).decode()
    try:
        async with anthropic.AsyncAnthropic(
            api_key=key.get_secret_value(), timeout=timeout, max_retries=0, http_client=http_client
        ) as client:
            reply = await client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {"type": "base64", "media_type": "image/jpeg", "data": image},
                            },
                            {"type": "text", "text": QUESTION},
                        ],
                    }
                ],
            )
    except anthropic.AuthenticationError:
        return Answer(None, error="key refused")
    except anthropic.RateLimitError:
        return Answer(None, error="too many questions")
    except anthropic.APIStatusError as exc:
        return Answer(None, error=f"status {exc.status_code}")
    except anthropic.APIConnectionError:
        return Answer(None, error="no connection")
    used = reply.usage
    if reply.stop_reason != "end_turn":
        return Answer(None, used.input_tokens, used.output_tokens, f"stopped: {reply.stop_reason}"[:60])
    text = next((b.text for b in reversed(reply.content) if b.type == "text"), "")
    thing = _thing(text)
    return Answer(thing, used.input_tokens, used.output_tokens, None if thing else "unclear answer")


def dollars(input_tokens: int, output_tokens: int) -> float:
    return (input_tokens * INPUT_PRICE + output_tokens * OUTPUT_PRICE) / 1_000_000
