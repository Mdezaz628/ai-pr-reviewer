"""LLM client abstraction and Google Gemini implementation."""

from __future__ import annotations

from typing import Protocol, TypeVar
from google import genai
from google.genai import types
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class LLMClient(Protocol):
    """Protocol for structured-output LLM calls."""

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
    ) -> T:
        """Generate a response parsed into the given Pydantic model."""
        ...


class GeminiLLMClient:
    """Google Gemini structured output client using google-genai."""

    def __init__(self, api_key: str, model: str = "gemini-3.5-flash-lite") -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is required for GeminiLLMClient.")
        self.client = genai.Client(api_key=api_key)
        self.model = model

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
    ) -> T:
        """Call Gemini with JSON schema enforcement and parse into response_model."""
        response = self.client.models.generate_content(
            model=self.model,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.1,
                response_mime_type="application/json",
                response_schema=response_model,
            ),
        )
        return response_model.model_validate_json(response.text)
