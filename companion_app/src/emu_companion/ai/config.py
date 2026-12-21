from __future__ import annotations

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from .errors import AiConfigError, ProviderSelectionError


class ProviderKind(StrEnum):
    MISTRAL = "mistral"


@dataclass(frozen=True)
class ModelSelection:
    provider: ProviderKind
    model: str

    def __post_init__(self) -> None:
        if not self.model.strip():
            raise AiConfigError("Model selection requires a non-empty model name.")


@dataclass(frozen=True)
class ProviderConfig:
    base_url: str
    api_key: str | None = None
    api_key_env: str | None = None
    timeout_s: float = 60.0
    extra_headers: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.base_url.strip():
            raise AiConfigError("Provider configuration requires a non-empty base_url.")
        if self.timeout_s <= 0:
            raise AiConfigError("Provider timeout_s must be greater than zero.")

    def resolve(self, env: Mapping[str, str] | None = None) -> "ResolvedProviderConfig":
        resolved_env = env or {}
        api_key = self.api_key
        if api_key is None and self.api_key_env:
            api_key = resolved_env.get(self.api_key_env)
        return ResolvedProviderConfig(
            base_url=self.base_url.rstrip("/"),
            api_key=api_key,
            timeout_s=self.timeout_s,
            extra_headers=dict(self.extra_headers),
        )


@dataclass(frozen=True)
class ResolvedProviderConfig:
    base_url: str
    api_key: str | None
    timeout_s: float
    extra_headers: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class AiConfig:
    default_selection: ModelSelection
    providers: Mapping[ProviderKind, ProviderConfig]

    @classmethod
    def default(cls) -> "AiConfig":
        return cls(
            default_selection=ModelSelection(
                provider=ProviderKind.MISTRAL,
                model="mistral-small-latest",
            ),
            providers={
                ProviderKind.MISTRAL: ProviderConfig(
                    base_url="https://api.mistral.ai",
                    api_key_env="MISTRAL_API_KEY",
                    timeout_s=60.0,
                )
            },
        )

    def __post_init__(self) -> None:
        if self.default_selection.provider not in self.providers:
            raise ProviderSelectionError(
                f"Default provider '{self.default_selection.provider.value}' is not configured."
            )

    def provider_config(self, kind: ProviderKind) -> ProviderConfig:
        try:
            return self.providers[kind]
        except KeyError as exc:
            raise ProviderSelectionError(f"Provider '{kind.value}' is not configured.") from exc

    def resolve_provider_config(
        self,
        kind: ProviderKind,
        env: Mapping[str, str] | None = None,
    ) -> ResolvedProviderConfig:
        return self.provider_config(kind).resolve(env)

    @classmethod
    def from_mapping(cls, data: Mapping[str, object]) -> "AiConfig":
        default_section = _require_mapping(data.get("default"), "[default]")
        providers_section = _require_mapping(data.get("providers"), "[providers]")

        default_provider = _parse_provider_kind(
            _require_str(default_section.get("provider"), "[default].provider")
        )
        default_model = _require_str(default_section.get("model"), "[default].model")

        providers: dict[ProviderKind, ProviderConfig] = {}
        for raw_name, raw_config in providers_section.items():
            kind = _parse_provider_kind(str(raw_name))
            config_mapping = _require_mapping(raw_config, f"[providers.{raw_name}]")
            providers[kind] = ProviderConfig(
                base_url=_require_str(config_mapping.get("base_url"), f"[providers.{raw_name}].base_url"),
                api_key=_optional_str(config_mapping.get("api_key"), f"[providers.{raw_name}].api_key"),
                api_key_env=_optional_str(
                    config_mapping.get("api_key_env"),
                    f"[providers.{raw_name}].api_key_env",
                ),
                timeout_s=_optional_float(
                    config_mapping.get("timeout_s"),
                    f"[providers.{raw_name}].timeout_s",
                    default=60.0,
                ),
                extra_headers=_coerce_headers(
                    config_mapping.get("extra_headers", config_mapping.get("headers", {})),
                    f"[providers.{raw_name}].extra_headers",
                ),
            )

        return cls(
            default_selection=ModelSelection(provider=default_provider, model=default_model),
            providers=providers,
        )


def load_ai_config(path: str | Path) -> AiConfig:
    config_path = Path(path)
    with config_path.open("rb") as handle:
        raw_config = tomllib.load(handle)
    return AiConfig.from_mapping(raw_config)


def _parse_provider_kind(raw_value: str) -> ProviderKind:
    try:
        return ProviderKind(raw_value.strip().lower())
    except ValueError as exc:
        raise ProviderSelectionError(f"Unsupported provider '{raw_value}'.") from exc


def _require_mapping(value: object, label: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise AiConfigError(f"{label} must be a table.")
    return value


def _require_str(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AiConfigError(f"{label} must be a non-empty string.")
    return value.strip()


def _optional_str(value: object, label: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise AiConfigError(f"{label} must be a string when provided.")
    stripped = value.strip()
    return stripped or None


def _optional_float(value: object, label: str, default: float) -> float:
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return float(value)
    raise AiConfigError(f"{label} must be a number when provided.")


def _coerce_headers(value: object, label: str) -> Mapping[str, str]:
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise AiConfigError(f"{label} must be a table when provided.")
    headers: dict[str, str] = {}
    for key, header_value in value.items():
        if not isinstance(key, str) or not isinstance(header_value, str):
            raise AiConfigError(f"{label} entries must map strings to strings.")
        headers[key] = header_value
    return headers