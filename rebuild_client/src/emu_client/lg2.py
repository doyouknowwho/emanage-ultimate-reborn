from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
import re
import struct


LG2_HEADER_SIZE = 0x14BC
LG2_RECORD_SIZE = 212
LG2_CHANNEL_COUNT = 106
LG2_DISPLAY_SLOT_COUNT = 72
LG2_INVALID_VALUE = -4096
LG2_V3_EXCLUDED_CHANNEL_IDS = (1178, 1179, 1180, 1181)
LG2_V3_RECORD_CHANNEL_IDS = tuple(
    channel_id for channel_id in range(1101, 1211) if channel_id not in LG2_V3_EXCLUDED_CHANNEL_IDS
)
DOCUMENTED_LOGGER_CHANNEL_IDS = tuple(range(1101, 1222))
LG2_V3_RECORD_INDEX_BY_CHANNEL_ID = {
    channel_id: record_index for record_index, channel_id in enumerate(LG2_V3_RECORD_CHANNEL_IDS)
}
LG2_CONFIRMED_INDEX_ANCHORS = {
    0: 1101,
    22: 1123,
    24: 1125,
    40: 1141,
    48: 1149,
    50: 1151,
    76: 1177,
    104: 1209,
    105: 1210,
}

# Confirmed ground-truth scaling overrides, keyed by channel_id.
# These overturn the on-disk format hypotheses encoded in
# build_default_channel_catalog (which still document the fixed-order view)
# with values proven against the original software cursor read-out plus
# full-log shape correlation. See notes/handoff_lg2_channel_mapping_fix.md.
#
# IMPORTANT: the .lg2 record has NO fixed channel order. Each slot stores the
# channel given by `1100 + header.code_table[slot]`. The header-driven path
# (build_channel_catalog_by_id + resolve_logged_channels) is the correct one;
# the fixed LG2_V3_RECORD_CHANNEL_IDS sequence only describes the documented
# 106-slot universe and must not be used to read record columns.
LG2_CONFIRMED_SCALE_OVERRIDES: dict[int, dict[str, object]] = {
    1141: {
        "label": "A/F Meter",
        "label_unit": "A/F",
        "display_unit": "A/F",
        "scale_factor": 0.1,
        "offset": 0.0,
        "scale_status": "ground-truth",
        "note": (
            "Stored value = displayed A/F x 10 (reproduces the original software). "
            "The A/F scale is configuration-dependent (OTHER sensor min/max in the "
            ".EM2 setup); 0.1 reproduces the legacy display generically."
        ),
    },
    1123: {
        "label": "Ignition Timing",
        "label_unit": "deg",
        "display_unit": "deg",
        "scale_factor": 0.1,
        "offset": 0.0,
        "scale_status": "ground-truth",
        "note": "Stored value / 10 = degrees of advance; negative = retard.",
    },
}

_RESOURCE_LINE_RE = re.compile(r'^\[(\d+)\]="(.*)"$')
_UNIT_SUFFIXES = (
    ("(rpm)", "rpm"),
    ("(%)", "%"),
    ("(v)", "V"),
    ("(hz)", "Hz"),
    ("(ms)", "ms"),
    ("(0-5v)", "V"),
    (" kpa", "kPa"),
    (" kg/cm2", "kg/cm2"),
    (" mmhg", "mmHg"),
    (" psi", "PSI"),
    (" c", "C"),
    (" f", "F"),
)
_KNOWN_UNITS = {
    "rpm": "rpm",
    "%": "%",
    "v": "V",
    "hz": "Hz",
    "ms": "ms",
    "0-5v": "V",
    "kpa": "kPa",
    "kg/cm2": "kg/cm2",
    "mmhg": "mmHg",
    "psi": "PSI",
    "c": "C",
    "f": "F",
}


@dataclass(frozen=True, slots=True)
class ScaleDefinition:
    index: int
    divisor: int
    min_raw: int
    max_raw: int
    step_raw: int
    decimals: int
    axis_values: tuple[int, ...]
    title: str
    detail: str
    short_label: str
    format_string: str

    @property
    def display_factor(self) -> float:
        return 1.0 / self.divisor if self.divisor else 1.0


@dataclass(frozen=True, slots=True)
class AfSensorDefinition:
    index: int
    name: str
    selector_raw: int
    min_raw: int
    max_raw: int


@dataclass(frozen=True, slots=True)
class ChannelDefinition:
    record_index: int
    channel_id: int
    label: str
    label_unit: str | None
    display_unit: str
    scale_factor: float
    offset: float
    mapping_status: str
    scale_status: str
    scale_profile_hint: str | None
    note: str = ""

    @property
    def display_note(self) -> str:
        if self.scale_status == "raw":
            return "raw logger units"
        if self.scale_status == "confirmed":
            return f"scaled to {self.display_unit}"
        return f"scaled to {self.display_unit} ({self.scale_status})"


@dataclass(frozen=True, slots=True)
class DocumentedLoggerConstant:
    channel_id: int
    label: str
    label_unit: str | None
    live_record_index: int | None
    live_status: str
    note: str = ""


@dataclass(frozen=True, slots=True)
class ProfileFloatPair:
    raw_u32_a: int
    raw_u32_b: int
    float_a: float
    float_b: float


@dataclass(frozen=True, slots=True)
class DisplayProfileEntry:
    slot_index: int
    code: int
    channel_id: int
    color_ref: int
    color_hex: str
    primary_profile: ProfileFloatPair
    secondary_profile: ProfileFloatPair
    order_position: int | None


@dataclass(frozen=True, slots=True)
class Lg2Header:
    prefix_raw: bytes
    cycle_ms: int
    reserved_0x02: int
    sample_count: int
    year: int
    month: int
    day: int
    hour: int
    minute: int
    second: int
    version: int
    file_size: int
    code_table: tuple[int, ...]
    order_table: tuple[int, ...]
    visible_order: tuple[int, ...]
    color_table: tuple[int, ...]
    primary_profiles: tuple[ProfileFloatPair, ...]
    secondary_profiles: tuple[ProfileFloatPair, ...]

    @property
    def sample_rate_hz(self) -> float:
        if self.cycle_ms == 0:
            return 0.0
        return 1000.0 / self.cycle_ms

    @property
    def duration_seconds(self) -> float:
        return (self.cycle_ms * self.sample_count) / 1000.0

    def _profile_index(self, code: int) -> int:
        if code <= 0:
            raise ValueError(f"display code must be positive: {code}")
        return code - 1

    def color_for_code(self, code: int) -> int:
        return self.color_table[self._profile_index(code)]

    def primary_profile_for_code(self, code: int) -> ProfileFloatPair:
        return self.primary_profiles[self._profile_index(code)]

    def secondary_profile_for_code(self, code: int) -> ProfileFloatPair:
        return self.secondary_profiles[self._profile_index(code)]


@dataclass(frozen=True, slots=True)
class Lg2File:
    path: Path
    header: Lg2Header
    blob: bytes
    channels: tuple[ChannelDefinition, ...]

    @property
    def record_payload(self) -> memoryview:
        return memoryview(self.blob)[LG2_HEADER_SIZE:]

    def display_profile_entries(self) -> tuple[DisplayProfileEntry, ...]:
        order_lookup = {slot_index: order for order, slot_index in enumerate(self.header.visible_order)}
        entries: list[DisplayProfileEntry] = []
        for slot_index, code in enumerate(self.header.code_table):
            if code <= 0:
                continue
            channel_id = 1100 + code
            entries.append(
                DisplayProfileEntry(
                    slot_index=slot_index,
                    code=code,
                    channel_id=channel_id,
                    color_ref=self.header.color_for_code(code),
                    color_hex=colorref_to_hex(self.header.color_for_code(code)),
                    primary_profile=self.header.primary_profile_for_code(code),
                    secondary_profile=self.header.secondary_profile_for_code(code),
                    order_position=order_lookup.get(slot_index),
                )
            )
        return tuple(entries)


def _as_signed_u32(value: int) -> int:
    return struct.unpack("<i", struct.pack("<I", value))[0]


def _decode_shift_jis_cstring(raw: bytes) -> str:
    content = raw.split(b"\x00", 1)[0].strip()
    if not content:
        return ""
    return content.decode("shift_jis", errors="replace")


def _extract_format_string(record: bytes) -> str:
    tail = record[0x100:0x120]
    match = re.search(rb"%[-+0-9.#]*[a-zA-Z]", tail)
    if not match:
        return ""
    return match.group(0).decode("ascii", errors="ignore")


def _profile_pair(blob: bytes, offset: int, index: int) -> ProfileFloatPair:
    base = offset + index * 8
    raw_u32_a, raw_u32_b = struct.unpack_from("<II", blob, base)
    float_a, float_b = struct.unpack_from("<ff", blob, base)
    return ProfileFloatPair(raw_u32_a, raw_u32_b, float_a, float_b)


def colorref_to_hex(color_ref: int) -> str:
    red = color_ref & 0xFF
    green = (color_ref >> 8) & 0xFF
    blue = (color_ref >> 16) & 0xFF
    return f"#{red:02x}{green:02x}{blue:02x}"


def parse_resource_strings(path: str | Path) -> dict[int, str]:
    mapping: dict[int, str] = {}
    for line in Path(path).read_text(encoding="cp1252", errors="replace").splitlines():
        match = _RESOURCE_LINE_RE.match(line.strip())
        if not match:
            continue
        mapping[int(match.group(1))] = match.group(2)
    return mapping


def load_scale_definitions(path: str | Path) -> dict[int, ScaleDefinition]:
    blob = Path(path).read_bytes()
    if len(blob) % 0x120 != 0:
        raise ValueError(f"Unexpected em2_scale.def size: {len(blob)}")
    definitions: dict[int, ScaleDefinition] = {}
    for offset in range(0, len(blob), 0x120):
        record = blob[offset : offset + 0x120]
        index, divisor, min_raw_u32, max_raw_u32, step_raw, decimals = struct.unpack_from("<6I", record, 0)
        axis_values = struct.unpack_from("<16I", record, 0x18)
        definitions[index] = ScaleDefinition(
            index=index,
            divisor=divisor,
            min_raw=_as_signed_u32(min_raw_u32),
            max_raw=_as_signed_u32(max_raw_u32),
            step_raw=step_raw,
            decimals=decimals,
            axis_values=tuple(_as_signed_u32(value) for value in axis_values),
            title=_decode_shift_jis_cstring(record[0x58:0x78]),
            detail=_decode_shift_jis_cstring(record[0x78:0x98]),
            short_label=_decode_shift_jis_cstring(record[0x98:0xB8]),
            format_string=_extract_format_string(record),
        )
    return definitions


def load_af_sensor_definitions(path: str | Path) -> tuple[AfSensorDefinition, ...]:
    blob = Path(path).read_bytes()
    entry_size = 0x16
    if len(blob) % entry_size != 0:
        raise ValueError(f"Unexpected af.dat size: {len(blob)}")
    sensors: list[AfSensorDefinition] = []
    for offset in range(0, len(blob), entry_size):
        entry = blob[offset : offset + entry_size]
        selector_raw, min_raw, max_raw = struct.unpack_from("<3H", entry, 16)
        sensors.append(
            AfSensorDefinition(
                index=offset // entry_size,
                name=entry[:16].split(b"\x00", 1)[0].decode("ascii", errors="replace"),
                selector_raw=selector_raw,
                min_raw=min_raw,
                max_raw=max_raw,
            )
        )
    return tuple(sensors)


def parse_lg2_header(blob: bytes) -> Lg2Header:
    if len(blob) < LG2_HEADER_SIZE:
        raise ValueError(f"File too small for LG2 header: {len(blob)} bytes")
    cycle_ms = struct.unpack_from("<H", blob, 0x00)[0]
    reserved_0x02 = struct.unpack_from("<H", blob, 0x02)[0]
    sample_count = struct.unpack_from("<I", blob, 0x04)[0]
    year, month, day, hour, minute, second = struct.unpack_from("<6H", blob, 0x08)
    version = blob[0x14]
    expected_size = LG2_HEADER_SIZE + sample_count * LG2_RECORD_SIZE
    if len(blob) != expected_size:
        raise ValueError(f"Unexpected LG2 size: expected {expected_size}, got {len(blob)}")
    code_table = tuple(blob[0x2C : 0x2C + LG2_DISPLAY_SLOT_COUNT])
    order_table = tuple(blob[0x74 : 0x74 + LG2_DISPLAY_SLOT_COUNT])
    visible_order: list[int] = []
    for slot_index in order_table:
        if slot_index == 0xFF:
            break
        visible_order.append(slot_index)
    color_table = struct.unpack_from("<256I", blob, 0x14C)
    primary_profiles = tuple(_profile_pair(blob, 0x550, index) for index in range(256))
    secondary_profiles = tuple(_profile_pair(blob, 0xD50, index) for index in range(256))
    return Lg2Header(
        prefix_raw=blob[:0x2C],
        cycle_ms=cycle_ms,
        reserved_0x02=reserved_0x02,
        sample_count=sample_count,
        year=year,
        month=month,
        day=day,
        hour=hour,
        minute=minute,
        second=second,
        version=version,
        file_size=len(blob),
        code_table=code_table,
        order_table=order_table,
        visible_order=tuple(visible_order),
        color_table=tuple(color_table),
        primary_profiles=primary_profiles,
        secondary_profiles=secondary_profiles,
    )


def _normalize_unit(raw_unit: str) -> str | None:
    key = raw_unit.strip().lower()
    return _KNOWN_UNITS.get(key)


def _split_label_and_unit(label: str) -> tuple[str, str | None]:
    compact = " ".join(label.replace("\t", " ").split())
    lower = compact.lower()
    for suffix, unit in _UNIT_SUFFIXES:
        if lower.endswith(suffix):
            return compact[: -len(suffix)].strip(), unit
    match = re.fullmatch(r"(.+?)\(([^()]+)\)", compact)
    if not match:
        return compact, None
    normalized = _normalize_unit(match.group(2))
    if normalized is None:
        return compact, None
    return match.group(1).strip(), normalized


def _default_mapping_status(record_index: int, channel_id: int) -> str:
    if LG2_CONFIRMED_INDEX_ANCHORS.get(record_index) == channel_id:
        return "confirmed"
    return "correlation-partial"


def _channel_scale_rule(channel_id: int, label: str, label_unit: str | None) -> tuple[str, float, float, str, str | None, str]:
    lowered = label.lower()
    if channel_id == 1101:
        return "rpm", 1.0, 0.0, "confirmed", None, "Anchor from live stats and logger resources."
    if label_unit == "Hz":
        return "Hz", 1.0, 0.0, "confirmed", "2", "Frequency scale matches em2_scale.def profile 2."
    if label_unit == "V":
        hint = "0|1|3|8"
        note = "Voltage channels share a 1/1000 display factor in em2_scale.def."
        return "V", 0.001, 0.0, "correlation-partial", hint, note
    if label_unit in {"kPa", "kg/cm2", "mmHg", "PSI"}:
        hint = {
            "kPa": "4|9",
            "kg/cm2": "5|10",
            "mmHg": "6|11",
            "PSI": "7|12",
        }[label_unit]
        note = "Pressure unit scaling is 1/1000 in the matching absolute/relative profiles."
        return label_unit, 0.001, 0.0, "confirmed", hint, note
    if label_unit in {"C", "F"}:
        hint = "16" if label_unit == "C" else "17"
        note = "Temperature scaling is integer-by-integer in em2_scale.def temperature profiles."
        return label_unit, 1.0, 0.0, "confirmed", hint, note
    if channel_id == 1103:
        return "%", 0.1, 0.0, "confirmed", "13", "Throttle opening profile 13 uses 0.1-percent steps."
    if channel_id in {1120, 1121}:
        return "%", 1.0, 0.0, "correlation-partial", "14|15", "Efficiency labels line up with the dedicated percent profiles."
    if label_unit == "ms":
        return "raw", 1.0, 0.0, "raw", None, "Duration units are named in resources but the exact display factor is not closed here."
    if label_unit == "%":
        return "raw", 1.0, 0.0, "raw", None, "Percent-like logger channels are not all tied to one proven scaling profile."
    if "timing" in lowered:
        return "raw", 1.0, 0.0, "raw", None, "Timing channels remain in raw logger units pending a direct display-format proof."
    if "speed" in lowered:
        return "raw", 1.0, 0.0, "raw", None, "Vehicle-speed units are named in UI resources but not closed from the file format alone."
    if "switch" in lowered or "relay" in lowered or "vtec" in lowered or "vvtl" in lowered or "nvcs" in lowered:
        return "raw", 1.0, 0.0, "raw", None, "Discrete state channels are kept raw in the extractor."
    return "raw", 1.0, 0.0, "raw", None, "No closed on-disk scaling proof for this channel yet."


def build_default_channel_catalog(
    us_resource_path: str | Path,
    scale_def_path: str | Path | None = None,
) -> tuple[ChannelDefinition, ...]:
    labels = parse_resource_strings(us_resource_path)
    if scale_def_path is not None:
        load_scale_definitions(scale_def_path)
    channels: list[ChannelDefinition] = []
    for record_index, channel_id in enumerate(LG2_V3_RECORD_CHANNEL_IDS):
        raw_label = labels.get(channel_id, f"Channel {channel_id}")
        label, label_unit = _split_label_and_unit(raw_label)
        display_unit, scale_factor, offset, scale_status, scale_profile_hint, note = _channel_scale_rule(
            channel_id,
            label,
            label_unit,
        )
        channels.append(
            ChannelDefinition(
                record_index=record_index,
                channel_id=channel_id,
                label=label,
                label_unit=label_unit,
                display_unit=display_unit,
                scale_factor=scale_factor,
                offset=offset,
                mapping_status=_default_mapping_status(record_index, channel_id),
                scale_status=scale_status,
                scale_profile_hint=scale_profile_hint,
                note=note,
            )
        )
    return tuple(channels)


def build_documented_logger_catalog(us_resource_path: str | Path) -> tuple[DocumentedLoggerConstant, ...]:
    labels = parse_resource_strings(us_resource_path)
    constants: list[DocumentedLoggerConstant] = []
    for channel_id in DOCUMENTED_LOGGER_CHANNEL_IDS:
        raw_label = labels.get(channel_id, f"Channel {channel_id}")
        label, label_unit = _split_label_and_unit(raw_label)
        live_record_index = LG2_V3_RECORD_INDEX_BY_CHANNEL_ID.get(channel_id)
        if live_record_index is not None:
            live_status = "live-106-slot"
            note = "Present in the closed 106-slot LG2/live runtime sequence."
        elif channel_id in {1219, 1220, 1221}:
            live_status = "documented-outside-live-106-slot"
            note = "Documented UI or computed logger channel outside the closed 106-slot runtime frame."
        else:
            live_status = "documented-outside-live-106-slot"
            note = "Documented in resources but outside the currently closed 106-slot runtime frame."
        constants.append(
            DocumentedLoggerConstant(
                channel_id=channel_id,
                label=label,
                label_unit=label_unit,
                live_record_index=live_record_index,
                live_status=live_status,
                note=note,
            )
        )
    return tuple(constants)


def load_lg2(
    path: str | Path,
    *,
    channel_catalog: tuple[ChannelDefinition, ...] | None = None,
    us_resource_path: str | Path | None = None,
    scale_def_path: str | Path | None = None,
) -> Lg2File:
    file_path = Path(path)
    blob = file_path.read_bytes()
    header = parse_lg2_header(blob)
    if channel_catalog is None:
        if us_resource_path is None:
            raise ValueError("us_resource_path is required when channel_catalog is not provided")
        channel_catalog = build_default_channel_catalog(us_resource_path, scale_def_path)
    if len(channel_catalog) != LG2_CHANNEL_COUNT:
        raise ValueError(f"LG2 channel catalog must contain {LG2_CHANNEL_COUNT} entries")
    return Lg2File(path=file_path, header=header, blob=blob, channels=channel_catalog)


def build_channel_catalog_by_id(
    us_resource_path: str | Path,
    scale_def_path: str | Path | None = None,
) -> dict[int, ChannelDefinition]:
    """Build a channel catalog keyed by ``channel_id`` over the documented range.

    Unlike :func:`build_default_channel_catalog`, this does not assume a fixed
    record order. ``record_index`` is left at ``-1`` here; the actual slot is
    assigned per file by :func:`resolve_logged_channels`. Confirmed ground-truth
    overrides (see :data:`LG2_CONFIRMED_SCALE_OVERRIDES`) are applied last.
    """
    labels = parse_resource_strings(us_resource_path)
    if scale_def_path is not None:
        load_scale_definitions(scale_def_path)
    catalog: dict[int, ChannelDefinition] = {}
    for channel_id in DOCUMENTED_LOGGER_CHANNEL_IDS:
        raw_label = labels.get(channel_id, f"Channel {channel_id}")
        label, label_unit = _split_label_and_unit(raw_label)
        display_unit, scale_factor, offset, scale_status, scale_profile_hint, note = _channel_scale_rule(
            channel_id,
            label,
            label_unit,
        )
        catalog[channel_id] = ChannelDefinition(
            record_index=-1,
            channel_id=channel_id,
            label=label,
            label_unit=label_unit,
            display_unit=display_unit,
            scale_factor=scale_factor,
            offset=offset,
            mapping_status="header-driven",
            scale_status=scale_status,
            scale_profile_hint=scale_profile_hint,
            note=note,
        )
    for channel_id, override in LG2_CONFIRMED_SCALE_OVERRIDES.items():
        base = catalog.get(channel_id)
        catalog[channel_id] = ChannelDefinition(
            record_index=-1,
            channel_id=channel_id,
            label=str(override["label"]),
            label_unit=override["label_unit"],  # type: ignore[arg-type]
            display_unit=str(override["display_unit"]),
            scale_factor=float(override["scale_factor"]),  # type: ignore[arg-type]
            offset=float(override["offset"]),  # type: ignore[arg-type]
            mapping_status="header-driven",
            scale_status=str(override["scale_status"]),
            scale_profile_hint=base.scale_profile_hint if base is not None else None,
            note=str(override["note"]),
        )
    return catalog


def resolve_logged_channels(
    header: Lg2Header,
    catalog_by_id: dict[int, ChannelDefinition],
) -> tuple[ChannelDefinition, ...]:
    """Return the channels actually logged in a file, in record-slot order.

    Each slot ``slot_index`` stores the channel ``1100 + code_table[slot_index]``
    when ``code > 0``. Slots with ``code == 0`` are not logged in that file.
    """
    channels: list[ChannelDefinition] = []
    for slot_index, code in enumerate(header.code_table):
        if code <= 0:
            continue
        channel_id = 1100 + code
        base = catalog_by_id.get(channel_id)
        if base is None:
            channels.append(
                ChannelDefinition(
                    record_index=slot_index,
                    channel_id=channel_id,
                    label=f"Channel {channel_id}",
                    label_unit=None,
                    display_unit="raw",
                    scale_factor=1.0,
                    offset=0.0,
                    mapping_status="header-driven-unknown",
                    scale_status="unknown",
                    scale_profile_hint=None,
                    note="Code present in header code_table but channel_id not documented.",
                )
            )
        else:
            channels.append(replace(base, record_index=slot_index, mapping_status="header-driven"))
    return tuple(channels)


def load_lg2_with_header_order(
    path: str | Path,
    *,
    us_resource_path: str | Path | None = None,
    scale_def_path: str | Path | None = None,
    catalog_by_id: dict[int, ChannelDefinition] | None = None,
) -> Lg2File:
    """Load an .lg2 file with the correct, header-driven channel mapping.

    This is the recommended loader. ``Lg2File.channels`` holds only the channels
    actually logged in the file, each with its real ``record_index`` (slot) and
    the metadata resolved by ``channel_id``.
    """
    file_path = Path(path)
    blob = file_path.read_bytes()
    header = parse_lg2_header(blob)
    if catalog_by_id is None:
        if us_resource_path is None:
            raise ValueError("us_resource_path is required when catalog_by_id is not provided")
        catalog_by_id = build_channel_catalog_by_id(us_resource_path, scale_def_path)
    channels = resolve_logged_channels(header, catalog_by_id)
    return Lg2File(path=file_path, header=header, blob=blob, channels=channels)