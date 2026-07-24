"""
OpenAI-backed helpers.

Design choice: the LLM never does the recurrence math (see detection.py) —
it's used only for two things it's actually good at: (1) turning messy
statement text into a clean merchant name + category, and (2) turning
structured numbers into a plain-English summary. Both use structured
outputs (JSON schema) so the rest of the app can treat responses as data,
not text to parse with regex.
"""

import json
import os
from openai import OpenAI

client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])

MODEL = "gpt-4o-mini"  # cheap + fast, good enough for categorization/summaries

CATEGORY_LIST = [
    "Streaming & Media", "Music", "Software & SaaS", "News & Publications",
    "Fitness & Wellness", "Gaming", "Cloud Storage", "Food & Delivery",
    "Utilities", "Insurance", "Education", "Other",
]


def categorize_merchants(merchant_names: list[str]) -> dict[str, dict]:
    """Batch-categorize a list of merchant names. Returns
    { merchant: {"clean_name": str, "category": str} }.
    Batching keeps this to one API call regardless of transaction volume."""
    schema = {
        "type": "object",
        "properties": {
            "merchants": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "input_name": {"type": "string"},
                        "clean_name": {"type": "string"},
                        "category": {"type": "string", "enum": CATEGORY_LIST},
                    },
                    "required": ["input_name", "clean_name", "category"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["merchants"],
        "additionalProperties": False,
    }

    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {
                "role": "system",
                "content": (
                    "You clean up noisy bank-statement merchant strings into "
                    "recognizable brand names and assign one category from the "
                    "allowed list. Be concise and consistent."
                ),
            },
            {
                "role": "user",
                "content": f"Merchant strings: {json.dumps(merchant_names)}",
            },
        ],
        response_format={
            "type": "json_schema",
            "json_schema": {"name": "merchant_categorization", "schema": schema, "strict": True},
        },
    )

    parsed = json.loads(response.choices[0].message.content)
    return {
        m["input_name"]: {"clean_name": m["clean_name"], "category": m["category"]}
        for m in parsed["merchants"]
    }


def generate_monthly_summary(stats: dict) -> str:
    """Turn a dict of computed stats (already calculated in Python) into a
    short, plain-English paragraph. The model only phrases the numbers —
    it never invents or recalculates them."""
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {
                "role": "system",
                "content": (
                    "You write a short, friendly 2-3 sentence summary of a "
                    "person's monthly subscription spending using only the "
                    "numbers provided. Do not invent figures. Be direct and "
                    "specific, no filler."
                ),
            },
            {"role": "user", "content": json.dumps(stats)},
        ],
    )
    return response.choices[0].message.content.strip()


def suggest_savings(subscriptions: list[dict]) -> list[dict]:
    """Given detected subscriptions (as plain dicts), ask the model to
    prioritize and phrase savings suggestions. Structured output so the
    frontend can render it as a list of cards."""
    schema = {
        "type": "object",
        "properties": {
            "suggestions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "merchant": {"type": "string"},
                        "reason": {"type": "string"},
                        "suggested_action": {
                            "type": "string",
                            "enum": ["cancel", "downgrade", "negotiate", "review"],
                        },
                        "estimated_annual_savings": {"type": "number"},
                    },
                    "required": ["merchant", "reason", "suggested_action", "estimated_annual_savings"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["suggestions"],
        "additionalProperties": False,
    }

    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a savings advisor. Given a user's detected "
                    "subscriptions (with cadence, amount, and status), suggest "
                    "up to 5 concrete actions ranked by estimated annual "
                    "savings. Only use the data given."
                ),
            },
            {"role": "user", "content": json.dumps(subscriptions)},
        ],
        response_format={
            "type": "json_schema",
            "json_schema": {"name": "savings_suggestions", "schema": schema, "strict": True},
        },
    )

    return json.loads(response.choices[0].message.content)["suggestions"]
