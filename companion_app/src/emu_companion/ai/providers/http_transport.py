from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from typing import Protocol
from urllib import error as urllib_error
from urllib import request as urllib_request

from ..errors import ProviderAuthError, ProviderHttpError


class HttpTransport(Protocol):
    def post_json(
        self,
        *,
        url: str,
        headers: Mapping[str, str],
        payload: Mapping[str, object],
        timeout_s: float,
    ) -> bytes: ...

    def post_json_stream(
        self,
        *,
        url: str,
        headers: Mapping[str, str],
        payload: Mapping[str, object],
        timeout_s: float,
    ) -> Iterator[bytes]: ...


class StdlibHttpTransport:
    def post_json(
        self,
        *,
        url: str,
        headers: Mapping[str, str],
        payload: Mapping[str, object],
        timeout_s: float,
    ) -> bytes:
        request = self._build_request(url=url, headers=headers, payload=payload)
        try:
            with urllib_request.urlopen(request, timeout=timeout_s) as response:
                return response.read()
        except urllib_error.HTTPError as exc:
            self._raise_http_error(exc)
        except urllib_error.URLError as exc:
            raise ProviderHttpError(0, f"HTTP request failed: {exc.reason}") from exc

    def post_json_stream(
        self,
        *,
        url: str,
        headers: Mapping[str, str],
        payload: Mapping[str, object],
        timeout_s: float,
    ) -> Iterator[bytes]:
        request = self._build_request(url=url, headers=headers, payload=payload)
        try:
            with urllib_request.urlopen(request, timeout=timeout_s) as response:
                while True:
                    line = response.readline()
                    if not line:
                        break
                    yield line.rstrip(b"\r\n")
        except urllib_error.HTTPError as exc:
            self._raise_http_error(exc)
        except urllib_error.URLError as exc:
            raise ProviderHttpError(0, f"Streaming HTTP request failed: {exc.reason}") from exc

    def _build_request(
        self,
        *,
        url: str,
        headers: Mapping[str, str],
        payload: Mapping[str, object],
    ) -> urllib_request.Request:
        merged_headers = {"Content-Type": "application/json", **headers}
        body = json.dumps(payload).encode("utf-8")
        return urllib_request.Request(url=url, data=body, headers=merged_headers, method="POST")

    def _raise_http_error(self, exc: urllib_error.HTTPError) -> None:
        body = exc.read()
        message = body.decode("utf-8", errors="replace") or exc.reason
        if exc.code in (401, 403):
            raise ProviderAuthError(f"HTTP {exc.code}: {message}") from exc
        raise ProviderHttpError(exc.code, f"HTTP {exc.code}: {message}", body=body) from exc