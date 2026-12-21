from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Generic, TypeVar, cast

from .errors import StructuredOutputError

T = TypeVar("T")


class StructuredOutputMode(StrEnum):
    NONE = "none"
    JSON_OBJECT = "json_object"
    JSON_SCHEMA = "json_schema"


@dataclass(frozen=True)
class StructuredOutputSpec(Generic[T]):
    name: str
    decoder: Callable[[object], T] | None = None
    json_schema: Mapping[str, object] | None = None

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise StructuredOutputError("Structured output requires a non-empty name.")

    @property
    def mode(self) -> StructuredOutputMode:
        if self.json_schema is not None:
            return StructuredOutputMode.JSON_SCHEMA
        return StructuredOutputMode.JSON_OBJECT

    def response_format(self) -> Mapping[str, object]:
        if self.json_schema is None:
            return {"type": StructuredOutputMode.JSON_OBJECT.value}
        return {
            "type": StructuredOutputMode.JSON_SCHEMA.value,
            "json_schema": {
                "name": self.name,
                "schema": self.json_schema,
            },
        }

    def decode_text(self, text: str) -> T:
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise StructuredOutputError("Structured output is not valid JSON.") from exc

        if not isinstance(parsed, dict):
            raise StructuredOutputError("Structured output must be a JSON object.")

        if self.decoder is None:
            return cast(T, parsed)

        try:
            return self.decoder(parsed)
        except StructuredOutputError:
            raise
        except Exception as exc:
            raise StructuredOutputError("Structured output decoder rejected the payload.") from exc