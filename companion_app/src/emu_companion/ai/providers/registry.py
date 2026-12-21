from __future__ import annotations

from collections.abc import Callable, Mapping

from ..config import AiConfig, ProviderKind, ResolvedProviderConfig
from ..errors import ProviderSelectionError
from .base import LlmProvider
from .http_transport import HttpTransport, StdlibHttpTransport
from .mistral_http import MistralHttpProvider

ProviderFactory = Callable[[ResolvedProviderConfig], LlmProvider]


class ProviderRegistry:
    def __init__(self, providers: Mapping[ProviderKind, LlmProvider] | None = None) -> None:
        self._providers = dict(providers or {})

    def register(self, provider: LlmProvider) -> None:
        self._providers[provider.kind] = provider

    def get(self, kind: ProviderKind) -> LlmProvider:
        try:
            return self._providers[kind]
        except KeyError as exc:
            raise ProviderSelectionError(f"Provider '{kind.value}' is not registered.") from exc

    @classmethod
    def build_default(
        cls,
        *,
        config: AiConfig,
        env: Mapping[str, str] | None = None,
        transport: HttpTransport | None = None,
    ) -> "ProviderRegistry":
        shared_transport = transport or StdlibHttpTransport()
        factories = default_provider_factories(shared_transport)
        providers: dict[ProviderKind, LlmProvider] = {}
        for kind in config.providers:
            try:
                factory = factories[kind]
            except KeyError as exc:
                raise ProviderSelectionError(
                    f"No provider factory is available for '{kind.value}'."
                ) from exc
            providers[kind] = factory(config.resolve_provider_config(kind, env))

        registry = cls(providers)
        registry.get(config.default_selection.provider)
        return registry


def default_provider_factories(transport: HttpTransport) -> Mapping[ProviderKind, ProviderFactory]:
    return {
        ProviderKind.MISTRAL: lambda resolved_config: MistralHttpProvider(
            config=resolved_config,
            transport=transport,
        )
    }