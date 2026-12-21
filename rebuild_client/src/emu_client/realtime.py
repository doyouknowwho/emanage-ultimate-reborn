from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .lg2 import (
    LG2_INVALID_VALUE,
    LG2_V3_RECORD_CHANNEL_IDS,
    ChannelDefinition,
    DocumentedLoggerConstant,
    build_default_channel_catalog,
    build_documented_logger_catalog,
)
from .protocol import EmuFrame, RX_TYPE_BYTES


LIVE_RECORD_PREFIX_BYTES = 4
LIVE_RECORD_CHANNEL_COUNT = 106
LIVE_RECORD_BYTES = LIVE_RECORD_CHANNEL_COUNT * 2
ENGINE_SPEED_RECORD_INDEX = 0
ENGINE_SPEED_CHANNEL_ID = LG2_V3_RECORD_CHANNEL_IDS[ENGINE_SPEED_RECORD_INDEX]


def _default_original_software_dir() -> Path:
    return Path(__file__).resolve().parents[3] / "original_software GReddy e-manage Ultimate"


@lru_cache(maxsize=1)
def _live_channel_catalog() -> tuple[ChannelDefinition, ...]:
    original_software_dir = _default_original_software_dir()
    return build_default_channel_catalog(
        original_software_dir / "e-manage2US.txt",
        original_software_dir / "em2_scale.def",
    )


@lru_cache(maxsize=1)
def _documented_logger_constants() -> tuple[DocumentedLoggerConstant, ...]:
    original_software_dir = _default_original_software_dir()
    return build_documented_logger_catalog(original_software_dir / "e-manage2US.txt")


def _display_decimals(scale_factor: float) -> int:
    normalized = f"{scale_factor:.6f}".rstrip("0").rstrip(".")
    if "." not in normalized:
        return 0
    return len(normalized.split(".", 1)[1])


@dataclass(frozen=True, slots=True)
class LiveRuntimeSample:
    sequence_word0: int
    sequence_word1: int
    channel_values: tuple[int, ...]

    @property
    def engine_speed_rpm(self) -> int:
        return self.channel_values[ENGINE_SPEED_RECORD_INDEX]

    @property
    def engine_speed_channel_id(self) -> int:
        return ENGINE_SPEED_CHANNEL_ID


def is_live_runtime_frame(frame: EmuFrame) -> bool:
    return frame.type_byte in RX_TYPE_BYTES and frame.cmd0 == 0x08 and len(frame.payload) >= LIVE_RECORD_PREFIX_BYTES + LIVE_RECORD_BYTES


def parse_live_runtime_sample(frame: EmuFrame) -> LiveRuntimeSample:
    if not is_live_runtime_frame(frame):
        raise ValueError("frame is not a long-form live runtime cmd0=0x08 frame")

    payload = frame.payload
    record = payload[LIVE_RECORD_PREFIX_BYTES : LIVE_RECORD_PREFIX_BYTES + LIVE_RECORD_BYTES]
    channel_values = tuple(
        int.from_bytes(record[offset : offset + 2], "big", signed=True)
        for offset in range(0, LIVE_RECORD_BYTES, 2)
    )
    return LiveRuntimeSample(
        sequence_word0=int.from_bytes(payload[0:2], "big"),
        sequence_word1=int.from_bytes(payload[2:4], "big"),
        channel_values=channel_values,
    )


def build_live_monitor_catalog() -> dict[str, object]:
    live_channels = [
        {
            "record_index": channel.record_index,
            "channel_id": channel.channel_id,
            "label": channel.label,
            "label_unit": channel.label_unit,
            "display_unit": channel.display_unit,
            "scale_factor": channel.scale_factor,
            "offset": channel.offset,
            "display_decimals": _display_decimals(channel.scale_factor),
            "mapping_status": channel.mapping_status,
            "scale_status": channel.scale_status,
            "note": channel.note,
        }
        for channel in _live_channel_catalog()
    ]
    documented_constants = _documented_logger_constants()
    documented_non_live_constants = [
        {
            "channel_id": constant.channel_id,
            "label": constant.label,
            "label_unit": constant.label_unit,
            "live_record_index": constant.live_record_index,
            "live_status": constant.live_status,
            "note": constant.note,
        }
        for constant in documented_constants
        if constant.live_record_index is None
    ]
    return {
        "mapping_status": "provisional-lg2-aligned",
        "invalid_marker": LG2_INVALID_VALUE,
        "engine_speed_channel_id": ENGINE_SPEED_CHANNEL_ID,
        "live_channel_count": len(live_channels),
        "documented_constant_count": len(documented_constants),
        "documented_non_live_count": len(documented_non_live_constants),
        "live_channels": live_channels,
        "documented_non_live_constants": documented_non_live_constants,
    }


def build_live_monitor_sample(frame: EmuFrame) -> dict[str, object]:
    sample = parse_live_runtime_sample(frame)
    return {
        "rpm": sample.engine_speed_rpm,
        "channel_id": sample.engine_speed_channel_id,
        "label": "Engine Speed",
        "unit": "rpm",
        "mapping_status": "provisional-lg2-aligned",
        "record_prefix": [sample.sequence_word0, sample.sequence_word1],
        "live_channel_count": len(sample.channel_values),
        "channel_values": list(sample.channel_values),
    }


def build_rpm_monitor_snapshot(frame: EmuFrame) -> dict[str, object]:
    return build_live_monitor_sample(frame)