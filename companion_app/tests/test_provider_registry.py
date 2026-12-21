# pyright: reportMissingImports=false

from __future__ import annotations

from collections.abc import Iterator
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.ai.config import AiConfig, ProviderKind  # noqa: E402
from emu_companion.ai.errors import ProviderSelectionError  # noqa: E402
from emu_companion.ai.providers.registry import ProviderRegistry  # noqa: E402


class FakeTransport:
    def post_json(self, **_: object) -> bytes:
        raise AssertionError("No real HTTP request should be made in registry tests.")

    def post_json_stream(self, **_: object) -> Iterator[bytes]:
        raise AssertionError("No real streaming request should be made in registry tests.")


class ProviderRegistryTests(unittest.TestCase):
    def test_build_default_registry_registers_mistral(self) -> None:
        registry = ProviderRegistry.build_default(
            config=AiConfig.default(),
            env={"MISTRAL_API_KEY": "test-key"},
            transport=FakeTransport(),
        )

        provider = registry.get(ProviderKind.MISTRAL)

        self.assertEqual(provider.kind, ProviderKind.MISTRAL)

    def test_get_rejects_unregistered_provider(self) -> None:
        registry = ProviderRegistry()

        with self.assertRaises(ProviderSelectionError):
            registry.get(ProviderKind.MISTRAL)