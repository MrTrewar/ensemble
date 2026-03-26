from __future__ import annotations

MODELS = [
    {
        "name": "claude-sonnet-4-6",
        "provider": "anthropic",
        "model_id": "claude-sonnet-4-6",
        "enabled": True,
        "cost_input": 3.00,
        "cost_output": 15.00,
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
        "name": "gemini-2.0-flash",
        "provider": "google",
        "model_id": "gemini-2.0-flash",
        "enabled": True,
        "cost_input": 0.10,
        "cost_output": 0.40,
    },
    {
        "name": "gemini-1.5-pro",
        "provider": "google",
        "model_id": "gemini-1.5-pro",
        "enabled": True,
        "cost_input": 1.25,
        "cost_output": 5.00,
    },
]

RETRY_ATTEMPTS = 3
RETRY_BACKOFF_BASE = 1  # seconds, doubles per attempt


def get_enabled_models(disabled: list[str] | None = None) -> list[dict]:
    disabled = disabled or []
    return [m for m in MODELS if m["enabled"] and m["name"] not in disabled]
