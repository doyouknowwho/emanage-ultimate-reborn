from __future__ import annotations

import json
from collections.abc import Iterator, Mapping, Sequence

from ..config import ModelSelection, ProviderKind, ResolvedProviderConfig
from ..errors import ProviderAuthError, ProviderProtocolError, StreamDecodingError
from ..messages import ChatMessage, ChatRequest, ChatResponse, TokenUsage
from ..structured import StructuredOutputMode
from .base import ProviderCapabilities, ProviderTextDelta
from .http_transport import HttpTransport, StdlibHttpTransport


class MistralHttpProvider:
    kind = ProviderKind.MISTRAL
    capabilities = ProviderCapabilities(
        streaming_text=True,
        structured_output=StructuredOutputMode.JSON_SCHEMA,
    )

    def __init__(
        self,
        *,
        config: ResolvedProviderConfig,
        transport: HttpTransport | None = None,
        endpoint_path: str = "/v1/chat/completions",
    ) -> None:
        self._config = config
        self._transport = transport or StdlibHttpTransport()
        self._endpoint_path = endpoint_path

    def complete(self, request: ChatRequest[object]) -> ChatResponse[object]:
        selection = self._require_selection(request)
        response_bytes = self._transport.post_json(
            url=self._endpoint_url(),
            headers=self._build_headers(accept="application/json"),
            payload=self._build_payload(request, selection=selection, stream=False),
            timeout_s=self._config.timeout_s,
        )
        payload = self._decode_json_bytes(response_bytes, stream=False)
        return self._parse_completion_payload(payload, selection)

    def stream(self, request: ChatRequest[object]) -> Iterator[ProviderTextDelta | ChatResponse[object]]:
        selection = self._require_selection(request)
        raw_lines = self._transport.post_json_stream(
            url=self._endpoint_url(),
            headers=self._build_headers(accept="text/event-stream"),
            payload=self._build_payload(request, selection=selection, stream=True),
            timeout_s=self._config.timeout_s,
        )

        text_parts: list[str] = []
        finish_reason: str | None = None
        usage: TokenUsage | None = None
        response_model = selection.model
        data_lines: list[bytes] = []

        for raw_line in raw_lines:
            if not raw_line:
                event_payload = self._flush_sse_event(data_lines)
                data_lines = []
                if event_payload is None:
                    continue
                if event_payload == "[DONE]":
                    break
                payload = self._decode_json_bytes(event_payload, stream=True)
                response_model = str(payload.get("model") or response_model)
                usage = self._parse_usage(payload.get("usage")) or usage

                delta_text = self._extract_stream_text(payload, text_already_emitted=bool(text_parts))
                if delta_text:
                    text_parts.append(delta_text)
                    yield ProviderTextDelta(delta_text)

                event_finish_reason = self._extract_finish_reason(payload)
                if event_finish_reason is not None:
                    finish_reason = event_finish_reason
                continue

            if raw_line.startswith(b":"):
                continue

            if raw_line.startswith(b"data:"):
                data_lines.append(raw_line[5:].lstrip())

        trailing_payload = self._flush_sse_event(data_lines)
        if trailing_payload not in (None, "[DONE]"):
            payload = self._decode_json_bytes(trailing_payload, stream=True)
            response_model = str(payload.get("model") or response_model)
            usage = self._parse_usage(payload.get("usage")) or usage
            delta_text = self._extract_stream_text(payload, text_already_emitted=bool(text_parts))
            if delta_text:
                text_parts.append(delta_text)
                yield ProviderTextDelta(delta_text)
            event_finish_reason = self._extract_finish_reason(payload)
            if event_finish_reason is not None:
                finish_reason = event_finish_reason

        yield ChatResponse(
            provider=self.kind,
            model=response_model,
            text="".join(text_parts),
            finish_reason=finish_reason,
            usage=usage,
        )

    def _endpoint_url(self) -> str:
        return f"{self._config.base_url}{self._endpoint_path}"

    def _require_selection(self, request: ChatRequest[object]) -> ModelSelection:
        if request.selection is None:
            raise ProviderProtocolError("Provider request selection must be resolved before dispatch.")
        if request.selection.provider != self.kind:
            raise ProviderProtocolError(
                f"Mistral provider cannot serve selection '{request.selection.provider.value}'."
            )
        return request.selection

    def _build_headers(self, *, accept: str) -> Mapping[str, str]:
        if not self._config.api_key:
            raise ProviderAuthError("Mistral provider requires an API key.")
        headers = {
            "Accept": accept,
            "Authorization": f"Bearer {self._config.api_key}",
        }
        headers.update(self._config.extra_headers)
        return headers

    def _build_payload(
        self,
        request: ChatRequest[object],
        *,
        selection: ModelSelection,
        stream: bool,
    ) -> Mapping[str, object]:
        payload: dict[str, object] = {
            "model": selection.model,
            "messages": self._encode_messages(request.messages),
            "stream": stream,
        }
        if request.temperature is not None:
            payload["temperature"] = request.temperature
        if request.max_output_tokens is not None:
            payload["max_tokens"] = request.max_output_tokens
        if request.structured_output is not None:
            payload["response_format"] = request.structured_output.response_format()
        if stream:
            payload["stream_options"] = {"include_usage": True}
        return payload

    def _encode_messages(self, messages: Sequence[ChatMessage]) -> list[dict[str, str]]:
        return [{"role": message.role.value, "content": message.content} for message in messages]

    def _parse_completion_payload(
        self,
        payload: Mapping[str, object],
        selection: ModelSelection,
    ) -> ChatResponse[object]:
        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ProviderProtocolError("Completion payload did not contain any choices.")
        first_choice = choices[0]
        if not isinstance(first_choice, Mapping):
            raise ProviderProtocolError("Completion choice payload is not a JSON object.")
        message = first_choice.get("message")
        if not isinstance(message, Mapping):
            raise ProviderProtocolError("Completion payload did not contain a message object.")

        return ChatResponse(
            provider=self.kind,
            model=str(payload.get("model") or selection.model),
            text=self._coerce_text(message.get("content")),
            finish_reason=_optional_str(first_choice.get("finish_reason")),
            usage=self._parse_usage(payload.get("usage")),
        )

    def _decode_json_bytes(self, payload: bytes, *, stream: bool) -> Mapping[str, object]:
        try:
            decoded = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            if stream:
                raise StreamDecodingError("Streaming payload is not valid UTF-8 JSON.") from exc
            raise ProviderProtocolError("Provider payload is not valid UTF-8 JSON.") from exc
        if not isinstance(decoded, Mapping):
            if stream:
                raise StreamDecodingError("Streaming payload root must be a JSON object.")
            raise ProviderProtocolError("Provider payload root must be a JSON object.")
        return decoded

    def _flush_sse_event(self, data_lines: list[bytes]) -> bytes | str | None:
        if not data_lines:
            return None
        payload = b"\n".join(data_lines)
        if payload == b"[DONE]":
            return "[DONE]"
        return payload

    def _extract_stream_text(self, payload: Mapping[str, object], *, text_already_emitted: bool) -> str:
        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices:
            return ""
        first_choice = choices[0]
        if not isinstance(first_choice, Mapping):
            return ""

        delta = first_choice.get("delta")
        if isinstance(delta, Mapping):
            text = self._coerce_text(delta.get("content"), allow_empty=True)
            if text:
                return text

        if text_already_emitted:
            return ""
        message = first_choice.get("message")
        if isinstance(message, Mapping):
            return self._coerce_text(message.get("content"), allow_empty=True)
        return ""

    def _extract_finish_reason(self, payload: Mapping[str, object]) -> str | None:
        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices:
            return None
        first_choice = choices[0]
        if not isinstance(first_choice, Mapping):
            return None
        return _optional_str(first_choice.get("finish_reason"))

    def _parse_usage(self, raw_usage: object) -> TokenUsage | None:
        if not isinstance(raw_usage, Mapping):
            return None
        return TokenUsage(
            input_tokens=_optional_int(raw_usage.get("prompt_tokens")),
            output_tokens=_optional_int(raw_usage.get("completion_tokens")),
            total_tokens=_optional_int(raw_usage.get("total_tokens")),
        )

    def _coerce_text(self, value: object, *, allow_empty: bool = False) -> str:
        if value is None:
            return ""
        if isinstance(value, str):
            return value
        if isinstance(value, list):
            parts: list[str] = []
            for item in value:
                if isinstance(item, str):
                    parts.append(item)
                    continue
                if isinstance(item, Mapping):
                    text_value = item.get("text")
                    if isinstance(text_value, str):
                        parts.append(text_value)
                        continue
                    content_value = item.get("content")
                    if isinstance(content_value, str):
                        parts.append(content_value)
                        continue
            return "".join(parts)
        if allow_empty:
            return ""
        raise ProviderProtocolError("Provider content field is not text-like.")


def _optional_str(value: object) -> str | None:
    if isinstance(value, str) and value:
        return value
    return None


def _optional_int(value: object) -> int | None:
    if isinstance(value, int):
        return value
    return None