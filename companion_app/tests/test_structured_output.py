# pyright: reportMissingImports=false

from __future__ import annotations

import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.ai.errors import StructuredOutputError  # noqa: E402
from emu_companion.ai.structured import StructuredOutputSpec  # noqa: E402


class StructuredOutputTests(unittest.TestCase):
    def test_decode_text_returns_json_object_when_no_decoder_is_defined(self) -> None:
        spec = StructuredOutputSpec(name="answer")

        value = spec.decode_text('{"answer": "ok"}')

        self.assertEqual(value, {"answer": "ok"})

    def test_decode_text_rejects_malformed_json(self) -> None:
        spec = StructuredOutputSpec(name="answer")

        with self.assertRaises(StructuredOutputError):
            spec.decode_text("not json")

    def test_decode_text_surfaces_decoder_rejection(self) -> None:
        def decoder(payload: object) -> str:
            raise ValueError(f"bad payload: {payload}")

        spec = StructuredOutputSpec(name="answer", decoder=decoder)

        with self.assertRaises(StructuredOutputError):
            spec.decode_text('{"answer": "nope"}')