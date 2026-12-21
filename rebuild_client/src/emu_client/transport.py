from __future__ import annotations

from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass, field

from .protocol import RX_TYPE_BYTES, EmuFrame


_USB_TIMEOUT_ERRNOS = {60, 110}


class EmuTransport(ABC):
    @abstractmethod
    def open(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def close(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def write(self, data: bytes) -> None:
        raise NotImplementedError

    @abstractmethod
    def read(self, timeout_ms: int | None = None) -> bytes:
        raise NotImplementedError

    def read_frame(self, timeout_ms: int | None = None) -> EmuFrame:
        return EmuFrame.from_bytes(self.read(timeout_ms))

    def exchange(self, frame: EmuFrame, timeout_ms: int | None = None) -> EmuFrame:
        self.write(frame.to_bytes())
        return self.read_frame(timeout_ms)


@dataclass(slots=True)
class UsbEndpointInfo:
    address: int
    direction: str
    transfer_type: str
    max_packet_size: int
    interval: int


@dataclass(slots=True)
class UsbDeviceInfo:
    vendor_id: int
    product_id: int
    bus: int | None
    address: int | None
    manufacturer: str | None
    product: str | None
    serial_number: str | None
    configuration_value: int | None
    interface_number: int | None
    interface_class: int | None
    interface_subclass: int | None
    interface_protocol: int | None
    endpoints: list[UsbEndpointInfo]


@dataclass(slots=True)
class UsbReadResult:
    status: str
    timeout_ms: int
    length: int
    data_hex: str | None = None
    error: str | None = None


def _usb_error_is_timeout(error: Exception) -> bool:
    errno = getattr(error, "errno", None)
    if errno in _USB_TIMEOUT_ERRNOS:
        return True
    message = str(error).lower()
    return "timed out" in message or "timeout" in message


def _safe_usb_string(device: object, attribute_name: str) -> str | None:
    try:
        value = getattr(device, attribute_name, None)
    except Exception:
        return None
    if value in (None, ""):
        return None
    return str(value)


def _endpoint_direction_name(usb_util: object, endpoint_address: int) -> str:
    if usb_util.endpoint_direction(endpoint_address) == usb_util.ENDPOINT_IN:
        return "in"
    return "out"


def _endpoint_transfer_type_name(usb_util: object, endpoint: object) -> str:
    transfer_type = usb_util.endpoint_type(endpoint.bmAttributes)
    transfer_names = {
        usb_util.ENDPOINT_TYPE_BULK: "bulk",
        usb_util.ENDPOINT_TYPE_CTRL: "control",
        usb_util.ENDPOINT_TYPE_INTR: "interrupt",
        usb_util.ENDPOINT_TYPE_ISO: "isochronous",
    }
    return transfer_names.get(transfer_type, "unknown")


@dataclass(slots=True)
class MockTransport(EmuTransport):
    inbound_frames: deque[bytes] = field(default_factory=deque)
    written_frames: list[bytes] = field(default_factory=list)
    is_open: bool = False

    def __init__(self, inbound_frames: list[bytes | EmuFrame] | None = None) -> None:
        frames = deque()
        if inbound_frames:
            for frame in inbound_frames:
                if isinstance(frame, EmuFrame):
                    frames.append(frame.to_bytes())
                else:
                    frames.append(bytes(frame))
        self.inbound_frames = frames
        self.written_frames = []
        self.is_open = False

    def open(self) -> None:
        self.is_open = True

    def close(self) -> None:
        self.is_open = False

    def write(self, data: bytes) -> None:
        if not self.is_open:
            raise RuntimeError("mock transport is closed")
        self.written_frames.append(bytes(data))

    @property
    def write_count(self) -> int:
        return len(self.written_frames)

    @property
    def last_write(self) -> bytes | None:
        if not self.written_frames:
            return None
        return self.written_frames[-1]

    def read(self, timeout_ms: int | None = None) -> bytes:
        _ = timeout_ms
        if not self.is_open:
            raise RuntimeError("mock transport is closed")
        if not self.inbound_frames:
            raise TimeoutError("mock transport has no queued inbound frame")
        return self.inbound_frames.popleft()


@dataclass(slots=True)
class PyUsbTransport(EmuTransport):
    vendor_id: int = 0x0D89
    product_id: int = 0x0301
    endpoint_out: int = 0x01
    endpoint_in: int = 0x81
    max_packet_size: int = 512
    timeout_ms: int = 1000
    _device: object | None = field(init=False, default=None, repr=False)
    _interface: object | None = field(init=False, default=None, repr=False)
    _ep_out: object | None = field(init=False, default=None, repr=False)
    _ep_in: object | None = field(init=False, default=None, repr=False)
    _usb_core: object | None = field(init=False, default=None, repr=False)
    _usb_util: object | None = field(init=False, default=None, repr=False)
    _write_count: int = field(init=False, default=0, repr=False)
    _last_write: bytes | None = field(init=False, default=None, repr=False)
    _rx_buffer: bytes = field(init=False, default=b"", repr=False)
    _interleaved_frames: list[EmuFrame] = field(init=False, default_factory=list, repr=False)

    def open(self) -> None:
        try:
            import usb.core
            import usb.util
        except ImportError as exc:
            raise RuntimeError(
                "PyUSB transport requires the optional 'usb' extra and a WinUSB/libusbK device binding"
            ) from exc

        self._usb_core = usb.core
        self._usb_util = usb.util
        self._device = usb.core.find(idVendor=self.vendor_id, idProduct=self.product_id)
        if self._device is None:
            raise RuntimeError(
                f"device {self.vendor_id:04x}:{self.product_id:04x} not found; check cable, power, and driver access"
            )
        try:
            self._device.set_configuration()
        except usb.core.USBError:
            pass

        # USBXpress vendor init sequence observed in USB capture (frames 31-39).
        # Equivalent to SI_FlushBuffers + SI_SetBaudRate performed by the legacy
        # EmgUsb.dll shim. Must run before any bulk transfer or the device ignores
        # all incoming packets.
        # bmRequestType=0x40: Vendor | Device | Host-to-Device, wIndex=0, wLength=0
        _VENDOR_INIT = (
            (0x00, 0xFFFF),  # IFC_ENABLE / flush
            (0x01, 0x2000),  # SET_BAUDDIV (pre-phase)
            (0x12, 0x000C),  # flow control / line params
            (0x01, 0x0020),  # SET_BAUDDIV (operational)
        )
        ctrl_timeout = max(self.timeout_ms, 500)
        for breq, wval in _VENDOR_INIT:
            self._device.ctrl_transfer(0x40, breq, wval, 0, None, ctrl_timeout)

        self._write_count = 0
        self._last_write = None
        self._rx_buffer = b""
        self._interleaved_frames = []

        configuration = self._device.get_active_configuration()
        interface = configuration[(0, 0)]
        self._interface = interface
        self._ep_out = usb.util.find_descriptor(interface, bEndpointAddress=self.endpoint_out)
        self._ep_in = usb.util.find_descriptor(interface, bEndpointAddress=self.endpoint_in)
        if self._ep_out is None or self._ep_in is None:
            raise RuntimeError("could not resolve EMU bulk endpoints 0x01/0x81")
        self.max_packet_size = max(1, int(getattr(self._ep_in, "wMaxPacketSize", self.max_packet_size)))

    def close(self) -> None:
        if self._device is not None and self._usb_util is not None:
            self._usb_util.dispose_resources(self._device)
        self._device = None
        self._interface = None
        self._ep_out = None
        self._ep_in = None
        self._rx_buffer = b""

    def write(self, data: bytes) -> None:
        if self._ep_out is None:
            raise RuntimeError("transport is not open")
        payload = bytes(data)
        self._write_count += 1
        self._last_write = payload
        self._ep_out.write(payload, timeout=self.timeout_ms)

    def read(self, timeout_ms: int | None = None) -> bytes:
        if self._ep_in is None:
            raise RuntimeError("transport is not open")
        effective_timeout = self.timeout_ms if timeout_ms is None else timeout_ms
        return bytes(self._ep_in.read(self.max_packet_size, timeout=effective_timeout))

    def _read_frame(self, timeout_ms: int) -> EmuFrame:
        """Assemble one complete EMU frame from the streaming RX byte buffer.

        The device packs multiple protocol frames into a single 64-byte USB
        bulk packet (e.g. a poll reply followed by an autonomous log chunk).
        This method maintains a buffer across calls so that leftover bytes
        from a previous read are not lost.
        """
        if self._ep_in is None:
            raise RuntimeError("transport is not open")
        while True:
            start_index = self._find_frame_start()
            if start_index is None:
                self._rx_buffer = b""
            elif start_index > 0:
                self._rx_buffer = self._rx_buffer[start_index:]

            while len(self._rx_buffer) < 2:
                self._rx_buffer += bytes(self._ep_in.read(self.max_packet_size, timeout=timeout_ms))
                start_index = self._find_frame_start()
                if start_index is None:
                    self._rx_buffer = b""
                elif start_index > 0:
                    self._rx_buffer = self._rx_buffer[start_index:]

            declared_length = self._rx_buffer[1]
            if declared_length < 5:
                self._rx_buffer = self._rx_buffer[1:]
                continue

            while len(self._rx_buffer) < declared_length:
                self._rx_buffer += bytes(self._ep_in.read(self.max_packet_size, timeout=timeout_ms))

            candidate = self._rx_buffer[:declared_length]
            try:
                frame = EmuFrame.from_bytes(candidate)
            except ValueError:
                self._rx_buffer = self._rx_buffer[1:]
                continue

            self._rx_buffer = self._rx_buffer[declared_length:]
            return frame

    def _find_frame_start(self) -> int | None:
        for index, byte in enumerate(self._rx_buffer):
            if byte in RX_TYPE_BYTES:
                return index
        return None

    def read_frame(self, timeout_ms: int | None = None) -> EmuFrame:
        effective_timeout = self.timeout_ms if timeout_ms is None else timeout_ms
        return self._read_frame(effective_timeout)

    def exchange(self, frame: EmuFrame, timeout_ms: int | None = None) -> EmuFrame:
        """Write one frame then read frames until the expected reply cmd0 arrives.

        The device may send autonomous frames (e.g. log chunks, cmd0=0x08)
        between solicited replies.  We match the reply by cmd0: a connect
        request (cmd0=0x01 out) expects cmd0=0x01 in, a poll (cmd0=0x06 out)
        expects cmd0=0x06 in, and so on.  Unmatched frames are silently
        consumed from the stream.
        """
        self.write(frame.to_bytes())
        expected_cmd0 = frame.cmd0
        effective_timeout = self.timeout_ms if timeout_ms is None else timeout_ms
        while True:
            reply = self._read_frame(effective_timeout)
            if reply.cmd0 == expected_cmd0:
                return reply
            self._interleaved_frames.append(reply)
            # Unsolicited frame (autonomous log chunk etc.): record then loop

    def describe(self) -> UsbDeviceInfo:
        if self._device is None or self._usb_util is None or self._interface is None:
            raise RuntimeError("transport is not open")

        endpoints = [
            UsbEndpointInfo(
                address=endpoint.bEndpointAddress,
                direction=_endpoint_direction_name(self._usb_util, endpoint.bEndpointAddress),
                transfer_type=_endpoint_transfer_type_name(self._usb_util, endpoint),
                max_packet_size=endpoint.wMaxPacketSize,
                interval=endpoint.bInterval,
            )
            for endpoint in self._interface
        ]
        configuration_value = None
        try:
            configuration_value = self._device.get_active_configuration().bConfigurationValue
        except Exception:
            pass

        return UsbDeviceInfo(
            vendor_id=self.vendor_id,
            product_id=self.product_id,
            bus=getattr(self._device, "bus", None),
            address=getattr(self._device, "address", None),
            manufacturer=_safe_usb_string(self._device, "manufacturer"),
            product=_safe_usb_string(self._device, "product"),
            serial_number=_safe_usb_string(self._device, "serial_number"),
            configuration_value=configuration_value,
            interface_number=getattr(self._interface, "bInterfaceNumber", None),
            interface_class=getattr(self._interface, "bInterfaceClass", None),
            interface_subclass=getattr(self._interface, "bInterfaceSubClass", None),
            interface_protocol=getattr(self._interface, "bInterfaceProtocol", None),
            endpoints=endpoints,
        )

    def probe_read(self, timeout_ms: int | None = None) -> UsbReadResult:
        effective_timeout = self.timeout_ms if timeout_ms is None else timeout_ms
        try:
            payload = self.read(timeout_ms=effective_timeout)
        except Exception as exc:
            if _usb_error_is_timeout(exc):
                return UsbReadResult(
                    status="timeout",
                    timeout_ms=effective_timeout,
                    length=0,
                    error=str(exc),
                )
            return UsbReadResult(
                status="error",
                timeout_ms=effective_timeout,
                length=0,
                error=str(exc),
            )

        return UsbReadResult(
            status="data",
            timeout_ms=effective_timeout,
            length=len(payload),
            data_hex=payload.hex(),
        )

    @property
    def write_count(self) -> int:
        return self._write_count

    @property
    def last_write(self) -> bytes | None:
        return self._last_write

    @property
    def interleaved_frames(self) -> tuple[EmuFrame, ...]:
        return tuple(self._interleaved_frames)

    @property
    def interleaved_cmd08_frames(self) -> tuple[EmuFrame, ...]:
        return tuple(frame for frame in self._interleaved_frames if frame.cmd0 == 0x08)
