# pyright: reportMissingImports=false

from __future__ import annotations

import io
import json
import unittest
from collections.abc import Iterator
from pathlib import Path
import sys
from unittest import mock
from urllib import error as urllib_error

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.ai.config import ModelSelection, ProviderKind, ResolvedProviderConfig  # noqa: E402
from emu_companion.ai.errors import ProviderAuthError  # noqa: E402
from emu_companion.ai.messages import ChatMessage, ChatRequest, ChatRole  # noqa: E402
from emu_companion.ai.providers.base import ProviderTextDelta  # noqa: E402
from emu_companion.ai.providers.http_transport import StdlibHttpTransport  # noqa: E402
from emu_companion.ai.providers.mistral_http import MistralHttpProvider  # noqa: E402
from emu_companion.ai.structured import StructuredOutputSpec  # noqa: E402


class FakeTransport:
    def __init__(self) -> None:
        self.last_url: str | None = None
        self.last_headers: dict[str, str] | None = None
        self.last_payload: dict[str, object] | None = None
        self.response_bytes = b"{}"
        self.stream_lines: list[bytes] = []

    def post_json(self, **kwargs: object) -> bytes:
        self.last_url = kwargs["url"]  # type: ignore[index]
        self.last_headers = dict(kwargs["headers"])  # type: ignore[arg-type,index]
        self.last_payload = dict(kwargs["payload"])  # type: ignore[arg-type,index]
        return self.response_bytes

    def post_json_stream(self, **kwargs: object) -> Iterator[bytes]:
        self.last_url = kwargs["url"]  # type: ignore[index]
        self.last_headers = dict(kwargs["headers"])  # type: ignore[arg-type,index]
        self.last_payload = dict(kwargs["payload"])  # type: ignore[arg-type,index]
        return iter(self.stream_lines)


class MistralHttpTests(unittest.TestCase):
    def test_complete_builds_mistral_payload_and_auth_headers(self) -> None:
        transport = FakeTransport()
        transport.response_bytes = json.dumps(
            {
                "model": "mistral-small-latest",
                "choices": [
                    {
                        "message": {"role": "assistant", "content": "Hello back"},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {
                    "prompt_tokens": 7,
                    "completion_tokens": 2,
                    "total_tokens": 9,
                },
            }
        ).encode("utf-8")
        provider = MistralHttpProvider(
            config=ResolvedProviderConfig(
                base_url="https://api.mistral.ai",
                api_key="secret-key",
                timeout_s=30.0,
                extra_headers={"X-Companion": "emu-ai"},
            ),
            transport=transport,
        )
        request = ChatRequest(
            messages=[ChatMessage(role=ChatRole.USER, content="Hello")],
            selection=ModelSelection(ProviderKind.MISTRAL, "mistral-small-latest"),
            structured_output=StructuredOutputSpec(
                name="reply",
                json_schema={"type": "object", "properties": {"answer": {"type": "string"}}},
            ),
        )

        response = provider.complete(request)

        self.assertEqual(transport.last_url, "https://api.mistral.ai/v1/chat/completions")
        self.assertEqual(transport.last_headers["Authorization"], "Bearer secret-key")
        self.assertEqual(transport.last_headers["X-Companion"], "emu-ai")
        self.assertEqual(transport.last_payload["model"], "mistral-small-latest")
        self.assertEqual(
            transport.last_payload["response_format"],
            {
                "type": "json_schema",
                "json_schema": {
                    "name": "reply",
                    "schema": {"type": "object", "properties": {"answer": {"type": "string"}}},
                },
            },
        )
        self.assertEqual(response.text, "Hello back")
        self.assertEqual(response.finish_reason, "stop")
        self.assertEqual(response.usage.total_tokens, 9)

    def test_stream_parses_sse_lines_into_deltas_and_final_response(self) -> None:
        transport = FakeTransport()
        transport.stream_lines = [
            b'data: {"model":"mistral-small-latest","choices":[{"delta":{"content":"Hel"},"finish_reason":null}]}',
            b"",
            b'data: {"choices":[{"delta":{"content":"lo"},"finish_reason":"stop"}],"usage":{"prompt_tokens":4,"completion_tokens":2,"total_tokens":6}}',
            b"",
            b"data: [DONE]",
            b"",
        ]
        provider = MistralHttpProvider(
            config=ResolvedProviderConfig(
                base_url="https://api.mistral.ai",
                api_key="secret-key",
                timeout_s=30.0,
                extra_headers={},
            ),
            transport=transport,
        )
        request = ChatRequest(
            messages=[ChatMessage(role=ChatRole.USER, content="Hello")],
            selection=ModelSelection(ProviderKind.MISTRAL, "mistral-small-latest"),
        )

        items = list(provider.stream(request))

        self.assertEqual([item.text for item in items if isinstance(item, ProviderTextDelta)], ["Hel", "lo"])
        final_response = items[-1]
        self.assertEqual(final_response.text, "Hello")
        self.assertEqual(final_response.finish_reason, "stop")
        self.assertEqual(final_response.usage.total_tokens, 6)

    @mock.patch("emu_companion.ai.providers.http_transport.urllib_request.urlopen")
    def test_stdlib_http_transport_maps_auth_errors(self, mocked_urlopen: mock.Mock) -> None:
        mocked_urlopen.side_effect = urllib_error.HTTPError(
            url="https://api.mistral.ai/v1/chat/completions",
            code=401,
            msg="Unauthorized",
            hdrs=None,
            fp=io.BytesIO(b'{"error":"bad key"}'),
        )
        transport = StdlibHttpTransport()

        with self.assertRaises(ProviderAuthError):
            transport.post_json(
                url="https://api.mistral.ai/v1/chat/completions",
                headers={"Authorization": "Bearer bad"},
                payload={"model": "mistral-small-latest"},
                timeout_s=1.0,
            )