import os

from flask import current_app
from openai import OpenAI, OpenAIError


class AIUnavailable(Exception):
    pass


def generate(instructions, source, max_output_tokens=3500):
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise AIUnavailable("AI is unavailable. Configure OPENAI_API_KEY to enable it.")
    try:
        with OpenAI(api_key=key, timeout=50, max_retries=1) as client:
            response = client.responses.create(
                model=os.environ.get("OPENAI_MODEL") or "gpt-4.1-mini",
                instructions=instructions,
                input=source,
                max_output_tokens=max_output_tokens,
                store=False,
            )
    except OpenAIError as exc:
        current_app.logger.warning("OpenAI request failed (%s)", type(exc).__name__)
        raise AIUnavailable("AI generation failed. Try again shortly.") from exc
    if response.status != "completed" or not response.output_text.strip():
        raise AIUnavailable("AI did not return a complete response. Try again.")
    return response.output_text.strip()
