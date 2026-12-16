"""Configuration for the Student Helper Agent.

Loads settings from environment variables (with optional .env file support).
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

# Load variables from a local .env file if it exists.
# Existing environment variables are not overridden.
load_dotenv()


@dataclass(frozen=True)
class Settings:
    """Application settings loaded from the environment."""

    openai_api_key: str
    model_name: str


def get_settings() -> Settings:
    """Read and validate required settings.

    Returns:
        Settings: Validated application settings.

    Raises:
        ValueError: If a required setting is missing.
    """
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    model_name = os.getenv("MODEL_NAME", "openai:gpt-5.5").strip()

    if not api_key or api_key == "your_api_key_here":
        raise ValueError(
            "OPENAI_API_KEY is missing. "
            "Set a real API key in .env or in your environment."
        )

    if not model_name:
        raise ValueError("MODEL_NAME is missing. Set it in .env (for example, openai:gpt-5.5).")

    if ":" not in model_name:
        raise ValueError(
            "MODEL_NAME must use the 'provider:model' format, "
            "for example 'openai:gpt-5.5' or 'openai:gpt-4o-mini'."
        )

    return Settings(openai_api_key=api_key, model_name=model_name)


def get_model_name() -> str:
    """Return the configured model name, with a safe default for local tooling."""
    return os.getenv("MODEL_NAME", "openai:gpt-5.5").strip() or "openai:gpt-5.5"
