# pyright: reportMissingImports=false

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.ai.config import AiConfig, ProviderKind, load_ai_config  # noqa: E402
from emu_companion.ai.errors import ProviderSelectionError  # noqa: E402


class AiConfigTests(unittest.TestCase):
    def test_default_config_uses_mistral(self) -> None:
        config = AiConfig.default()

        self.assertEqual(config.default_selection.provider, ProviderKind.MISTRAL)
        self.assertEqual(config.default_selection.model, "mistral-small-latest")

    def test_load_ai_config_resolves_api_key_from_env(self) -> None:
        raw_config = """
[default]
provider = "mistral"
model = "mistral-medium-latest"

[providers.mistral]
base_url = "https://api.mistral.ai"
api_key_env = "MISTRAL_API_KEY"
timeout_s = 45.0
"""
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "ai-config.toml"
            config_path.write_text(raw_config, encoding="utf-8")

            config = load_ai_config(config_path)
            resolved = config.resolve_provider_config(
                ProviderKind.MISTRAL,
                {"MISTRAL_API_KEY": "secret-token"},
            )

        self.assertEqual(config.default_selection.model, "mistral-medium-latest")
        self.assertEqual(resolved.api_key, "secret-token")
        self.assertEqual(resolved.timeout_s, 45.0)

    def test_load_ai_config_rejects_unknown_provider(self) -> None:
        raw_config = """
[default]
provider = "unknown"
model = "whatever"

[providers.unknown]
base_url = "https://example.invalid"
"""
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "ai-config.toml"
            config_path.write_text(raw_config, encoding="utf-8")

            with self.assertRaises(ProviderSelectionError):
                load_ai_config(config_path)