from __future__ import annotations

MODELS = [
    {
        "name": "claude-haiku-4-5",
        "provider": "anthropic",
        "model_id": "claude-haiku-4-5-20251001",
        "enabled": True,
        "cost_input": 0.80,
        "cost_output": 4.00,
    },
    {
        "name": "gemini-2.5-pro",
        "provider": "google",
        "model_id": "gemini-2.5-pro",
        "enabled": True,
        "cost_input": 1.25,
        "cost_output": 10.00,
    },
    {
        "name": "gemini-2.5-flash",
        "provider": "google",
        "model_id": "gemini-2.5-flash",
        "enabled": True,
        "cost_input": 0.15,
        "cost_output": 0.60,
    },
    {
        "name": "gemini-2.5-flash-lite",
        "provider": "google",
        "model_id": "gemini-2.5-flash-lite",
        "enabled": True,
        "cost_input": 0.075,
        "cost_output": 0.30,
    },
    {
        "name": "gemini-3-flash-preview",
        "provider": "google",
        "model_id": "gemini-3-flash-preview",
        "enabled": True,
        "cost_input": 0.15,
        "cost_output": 0.60,
    },
    {
        "name": "gemini-3.1-flash-lite-preview",
        "provider": "google",
        "model_id": "gemini-3.1-flash-lite-preview",
        "enabled": True,
        "cost_input": 0.075,
        "cost_output": 0.30,
    },
]

RETRY_ATTEMPTS = 3
RETRY_BACKOFF_BASE = 1  # seconds, doubles per attempt


def get_enabled_models(disabled: list[str] | None = None) -> list[dict]:
    disabled = disabled or []
    return [m for m in MODELS if m["enabled"] and m["name"] not in disabled]
