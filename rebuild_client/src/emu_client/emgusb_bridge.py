from __future__ import annotations

import argparse
import logging
import socket
import struct
import threading
from collections import deque
from pathlib import Path

from .transport import PyUsbTransport

REQUEST_MAGIC = 0x42554D45  # EMUB
RESPONSE_MAGIC = 0x52554D45  # EMUR
PROTOCOL_VERSION = 1
HANDLE_VALUE = 1

OP_IS_CONNECTED = 1
OP_OPEN = 2
OP_CLOSE = 3
OP_WRITE = 4
OP_CHECK_IN_QUE = 5
OP_READ = 6
OP_FLUSH = 7

REQUEST_HEADER = struct.Struct("<IHHI")
RESPONSE_HEADER = struct.Struct("<IHHiI")
UINT32 = struct.Struct("<I")
INT32 = struct.Struct("<i")
TWO_UINT32 = struct.Struct("<II")
THREE_UINT32 = struct.Struct("<III")


def _error_is_timeout(error: Exception) -> bool:
    errno = getattr(error, "errno", None)
    if errno in {60, 110}:
        return True
    message = str(error).lower()
    return "timed out" in message or "timeout" in message


def _recv_exact(connection: socket.socket, size: int) -> bytes:
    chunks = bytearray()
    while len(chunks) < size:
        payload = connection.recv(size - len(chunks))
        if not payload:
            raise EOFError("bridge client disconnected")
        chunks.extend(payload)
    return bytes(chunks)


def _workspace_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _default_log_file() -> Path:
    return _workspace_root() / "notes" / "hardware_tests" / "emgusb_bridge_runtime.log"


class RawUsbBridgeState:
    def __init__(self, *, logger: logging.Logger, pump_timeout_ms: int) -> None:
        self._logger = logger
        self._pump_timeout_ms = max(1, pump_timeout_ms)
        self._state_lock = threading.RLock()
        self._queue_lock = threading.Lock()
        self._transport: PyUsbTransport | None = None
        self._rx_queue: deque[int] = deque()
        self._rx_fault: str | None = None

    def is_connected(self) -> bool:
        with self._state_lock:
            if self._transport is not None:
                return True
        try:
            import usb.core
        except ImportError:
            return False
        device = usb.core.find(idVendor=0x0D89, idProduct=0x0301)
        return device is not None

    def open(self, device_id: int) -> int:
        _ = device_id
        with self._state_lock:
            if self._transport is not None:
                return HANDLE_VALUE

            transport = PyUsbTransport(timeout_ms=max(1000, self._pump_timeout_ms))
            transport.open()
            with self._queue_lock:
                self._rx_queue.clear()
            self._rx_fault = None
            self._transport = transport

        self._logger.info("transport opened handle=%d", HANDLE_VALUE)
        return HANDLE_VALUE

    def close(self) -> None:
        with self._state_lock:
            transport = self._transport

        if transport is not None:
            try:
                transport.close()
            except Exception:
                self._logger.exception("transport close failed")

        with self._state_lock:
            self._transport = None
            self._rx_fault = None
        with self._queue_lock:
            self._rx_queue.clear()

        self._logger.info("transport closed")

    def write(self, data: bytes) -> int:
        transport = self._require_transport()
        self._raise_if_faulted()
        payload = bytes(data)
        transport.write(payload)
        self._logger.info("tx len=%d hex=%s", len(payload), payload.hex())
        return len(payload)

    def check_in_queue(self) -> int:
        self._raise_if_faulted()
        self._require_transport()
        with self._queue_lock:
            has_pending = bool(self._rx_queue)
        if not has_pending:
            self._poll_usb_once()
        with self._queue_lock:
            return len(self._rx_queue)

    def read(self, max_length: int) -> bytes:
        self._raise_if_faulted()
        self._require_transport()
        with self._queue_lock:
            has_pending = bool(self._rx_queue)
        if not has_pending:
            self._poll_usb_once()
        with self._queue_lock:
            count = min(max(0, max_length), len(self._rx_queue))
            payload = bytes(self._rx_queue.popleft() for _ in range(count))
        self._logger.info("read len=%d hex=%s", len(payload), payload.hex())
        return payload

    def flush(self, flush_tx: int, flush_rx: int) -> None:
        _ = flush_tx
        if flush_rx:
            with self._queue_lock:
                self._rx_queue.clear()
        self._logger.info("flush tx=%d rx=%d", flush_tx, flush_rx)

    def _require_transport(self) -> PyUsbTransport:
        with self._state_lock:
            if self._transport is None:
                raise RuntimeError("transport is not open")
            return self._transport

    def _raise_if_faulted(self) -> None:
        with self._state_lock:
            if self._rx_fault is not None:
                raise RuntimeError(self._rx_fault)

    def _poll_usb_once(self) -> None:
        transport = self._require_transport()
        try:
            payload = transport.read(timeout_ms=self._pump_timeout_ms)
        except Exception as exc:
            if _error_is_timeout(exc):
                return
            with self._state_lock:
                self._rx_fault = str(exc)
            raise RuntimeError(str(exc)) from exc
        if not payload:
            return
        with self._queue_lock:
            self._rx_queue.extend(payload)
            queued = len(self._rx_queue)
        self._logger.info("rx len=%d queue=%d hex=%s", len(payload), queued, payload.hex())


def _dispatch_request(opcode: int, payload: bytes, state: RawUsbBridgeState) -> bytes:
    if opcode == OP_IS_CONNECTED:
        return UINT32.pack(1 if state.is_connected() else 0)

    if opcode == OP_OPEN:
        if len(payload) != UINT32.size:
            raise ValueError("open payload must be 4 bytes")
        (device_id,) = UINT32.unpack(payload)
        handle = state.open(device_id)
        return INT32.pack(handle)

    if opcode == OP_CLOSE:
        if len(payload) != UINT32.size:
            raise ValueError("close payload must be 4 bytes")
        state.close()
        return b""

    if opcode == OP_WRITE:
        if len(payload) < TWO_UINT32.size:
            raise ValueError("write payload too short")
        handle, declared_length = TWO_UINT32.unpack(payload[: TWO_UINT32.size])
        if handle != HANDLE_VALUE:
            raise ValueError(f"unexpected handle {handle}")
        data = payload[TWO_UINT32.size :]
        if len(data) != declared_length:
            raise ValueError(
                f"write payload mismatch declared={declared_length} actual={len(data)}"
            )
        written = state.write(data)
        return UINT32.pack(written)

    if opcode == OP_CHECK_IN_QUE:
        if len(payload) != UINT32.size:
            raise ValueError("check payload must be 4 bytes")
        (handle,) = UINT32.unpack(payload)
        if handle != HANDLE_VALUE:
            raise ValueError(f"unexpected handle {handle}")
        return UINT32.pack(state.check_in_queue())

    if opcode == OP_READ:
        if len(payload) != TWO_UINT32.size:
            raise ValueError("read payload must be 8 bytes")
        handle, max_length = TWO_UINT32.unpack(payload)
        if handle != HANDLE_VALUE:
            raise ValueError(f"unexpected handle {handle}")
        data = state.read(max_length)
        return UINT32.pack(len(data)) + data

    if opcode == OP_FLUSH:
        if len(payload) != THREE_UINT32.size:
            raise ValueError("flush payload must be 12 bytes")
        handle, flush_tx, flush_rx = THREE_UINT32.unpack(payload)
        if handle != HANDLE_VALUE:
            raise ValueError(f"unexpected handle {handle}")
        state.flush(flush_tx, flush_rx)
        return b""

    raise ValueError(f"unsupported opcode {opcode}")


def _send_response(connection: socket.socket, opcode: int, status: int, payload: bytes) -> None:
    response = RESPONSE_HEADER.pack(
        RESPONSE_MAGIC,
        PROTOCOL_VERSION,
        opcode,
        status,
        len(payload),
    )
    connection.sendall(response)
    if payload:
        connection.sendall(payload)


def _handle_client(connection: socket.socket, address: tuple[str, int], state: RawUsbBridgeState, logger: logging.Logger) -> None:
    logger.info("client connected peer=%s:%d", address[0], address[1])
    try:
        while True:
            header = _recv_exact(connection, REQUEST_HEADER.size)
            magic, version, opcode, payload_length = REQUEST_HEADER.unpack(header)
            if magic != REQUEST_MAGIC:
                raise ValueError(f"bad request magic 0x{magic:08x}")
            if version != PROTOCOL_VERSION:
                raise ValueError(f"unsupported protocol version {version}")
            payload = _recv_exact(connection, payload_length)
            try:
                response_payload = _dispatch_request(opcode, payload, state)
            except Exception as exc:
                logger.exception("request failed opcode=%d", opcode)
                error_payload = str(exc).encode("utf-8", errors="replace")[:4096]
                _send_response(connection, opcode, -1, error_payload)
                continue
            _send_response(connection, opcode, 0, response_payload)
    except EOFError:
        logger.info("client disconnected peer=%s:%d", address[0], address[1])
    finally:
        try:
            state.close()
        except Exception:
            logger.exception("state close failed after client disconnect")


def _build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Expose raw EmgUsb-compatible USB transport over localhost")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=28031)
    parser.add_argument("--pump-timeout-ms", type=int, default=5)
    parser.add_argument("--log-file", type=Path, default=_default_log_file())
    parser.add_argument("--verbose", action="store_true")
    return parser


def _configure_logger(log_file: Path, verbose: bool) -> logging.Logger:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("emu.emgusb_bridge")
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    logger.handlers.clear()

    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)
    return logger


def main(argv: list[str] | None = None) -> int:
    parser = _build_argument_parser()
    args = parser.parse_args(argv)

    logger = _configure_logger(args.log_file, args.verbose)
    state = RawUsbBridgeState(logger=logger, pump_timeout_ms=args.pump_timeout_ms)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((args.host, args.port))
        server.listen(1)
        logger.info("bridge listening host=%s port=%d", args.host, args.port)

        try:
            while True:
                connection, address = server.accept()
                with connection:
                    _handle_client(connection, address, state, logger)
        except KeyboardInterrupt:
            logger.info("bridge interrupted")
        finally:
            try:
                state.close()
            except Exception:
                logger.exception("state close failed during shutdown")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())