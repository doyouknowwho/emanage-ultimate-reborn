from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from time import perf_counter, sleep

from .models import HandshakeReply
from .protocol import CAPTURED_CONNECT_REQUEST_HEX, RX_TYPE_BYTES, EmuFrame, parse_handshake_reply
from .transport import PyUsbTransport, UsbDeviceInfo, UsbReadResult


@dataclass(frozen=True, slots=True)
class HandshakeCampaignVariant:
    slug: str
    title: str
    objective: str
    settle_ms: int = 0
    predrain_reads: int = 0
    read_cadence_ms: int = 10
    read_window_ms: int = 100
    connect_attempts: int = 1
    reopen_between_attempts: bool = False


@dataclass(slots=True)
class ReadEvent:
    phase: str
    elapsed_ms: int
    status: str
    length: int
    data_hex: str | None = None
    error: str | None = None


@dataclass(slots=True)
class AttemptReport:
    attempt_index: int
    outbound_hex: str
    predrain_events: list[ReadEvent] = field(default_factory=list)
    rx_events: list[ReadEvent] = field(default_factory=list)
    first_valid_frame: EmuFrame | None = None
    first_valid_frame_elapsed_ms: int | None = None
    error_phase: str | None = None
    error: str | None = None
    closed: bool = False


@dataclass(slots=True)
class HandshakeCampaignResult:
    test_id: int
    variant: HandshakeCampaignVariant
    report_path: str
    outcome: str
    safety_mode: str
    device: UsbDeviceInfo | None
    writes_attempted: int
    last_outbound_hex: str | None
    first_valid_frame: EmuFrame | None
    handshake: HandshakeReply | None
    error: str | None
    attempts: list[AttemptReport]


class RxFrameAssembler:
    def __init__(self) -> None:
        self._buffer = bytearray()

    def feed(self, chunk: bytes) -> list[EmuFrame]:
        self._buffer.extend(chunk)
        frames: list[EmuFrame] = []

        while True:
            start_index = self._find_frame_start()
            if start_index is None:
                self._buffer.clear()
                break
            if start_index > 0:
                del self._buffer[:start_index]
            if len(self._buffer) < 2:
                break

            declared_length = self._buffer[1]
            if declared_length < 5:
                del self._buffer[0]
                continue
            if len(self._buffer) < declared_length:
                break

            candidate = bytes(self._buffer[:declared_length])
            try:
                frame = EmuFrame.from_bytes(candidate)
            except ValueError:
                del self._buffer[0]
                continue

            frames.append(frame)
            del self._buffer[:declared_length]

        return frames

    def _find_frame_start(self) -> int | None:
        for index, byte in enumerate(self._buffer):
            if byte in RX_TYPE_BYTES:
                return index
        return None


def default_handshake_campaign_variants() -> tuple[HandshakeCampaignVariant, ...]:
    return (
        HandshakeCampaignVariant(
            slug="exact_connect_rx_loop_64b_10ms_100ms",
            title="Exact connect with RX loop 64B/10ms/100ms",
            objective="Reproduce the minimal capture-backed connect and read behavior with a short paced RX loop.",
        ),
        HandshakeCampaignVariant(
            slug="connect_settle250_predrain3_rx_loop",
            title="Connect after settle 250ms and pre-drain x3",
            objective="Test whether a short settle and RX pre-drain are needed before the first connect.",
            settle_ms=250,
            predrain_reads=3,
        ),
        HandshakeCampaignVariant(
            slug="connect_reopen_second_connect",
            title="Connect, reopen, second connect",
            objective="Test whether the first connect is lost and a reopen plus one second exact connect recovers the handshake.",
            settle_ms=250,
            read_window_ms=100,
            connect_attempts=2,
            reopen_between_attempts=True,
        ),
    )


def run_default_handshake_campaign(*, stop_on_success: bool = True) -> tuple[int, dict[str, object]]:
    report_dir = _workspace_root() / "notes" / "hardware_tests"
    variants = default_handshake_campaign_variants()
    next_test_id = _next_test_number(report_dir)
    results: list[HandshakeCampaignResult] = []
    successful = False

    for offset, variant in enumerate(variants):
        result = _run_handshake_variant(report_dir, next_test_id + offset, variant)
        results.append(result)
        if result.outcome in {"handshake-ok", "valid-frame"}:
            successful = True
            if stop_on_success:
                break

    payload = {
        "mode": "campaign-handshake",
        "safety_mode": "guarded-write",
        "stop_on_success": stop_on_success,
        "success": successful,
        "results": [
            {
                "test_id": result.test_id,
                "slug": result.variant.slug,
                "title": result.variant.title,
                "outcome": result.outcome,
                "writes_attempted": result.writes_attempted,
                "last_outbound_hex": result.last_outbound_hex,
                "report_path": result.report_path,
                "error": result.error,
            }
            for result in results
        ],
    }
    exit_code = 0 if successful else 1
    return exit_code, payload


def _run_handshake_variant(
    report_dir: Path,
    test_id: int,
    variant: HandshakeCampaignVariant,
) -> HandshakeCampaignResult:
    device: UsbDeviceInfo | None = None
    attempts: list[AttemptReport] = []
    total_writes = 0
    last_outbound_hex: str | None = None
    first_valid_frame: EmuFrame | None = None
    handshake: HandshakeReply | None = None
    campaign_error: str | None = None
    outcome = "no-bytes"

    for attempt_index in range(1, variant.connect_attempts + 1):
        attempt = AttemptReport(attempt_index=attempt_index, outbound_hex=CAPTURED_CONNECT_REQUEST_HEX)
        transport = PyUsbTransport(timeout_ms=1000)
        opened = False
        try:
            transport.open()
            opened = True
            if device is None:
                device = transport.describe()

            if variant.settle_ms > 0:
                sleep(variant.settle_ms / 1000.0)

            attempt.predrain_events.extend(_predrain_transport(transport, variant))

            outbound = bytes.fromhex(CAPTURED_CONNECT_REQUEST_HEX)
            transport.write(outbound)
            total_writes += 1
            last_outbound_hex = outbound.hex()

            frame, rx_events, error_phase, error = _collect_first_valid_frame(transport, variant)
            attempt.rx_events.extend(rx_events)
            attempt.error_phase = error_phase
            attempt.error = error
            if frame is not None:
                attempt.first_valid_frame = frame
                attempt.first_valid_frame_elapsed_ms = _first_frame_elapsed_ms(rx_events)
                first_valid_frame = frame
                if frame.cmd0 == 0x01:
                    handshake = parse_handshake_reply(frame)
                    outcome = "handshake-ok"
                else:
                    outcome = "valid-frame"
                attempts.append(attempt)
                break

            if error is not None:
                campaign_error = error
                outcome = "transport-error"
                attempts.append(attempt)
                break

            if _attempt_received_any_bytes(attempt):
                outcome = "partial-bytes"
            attempts.append(attempt)
        except Exception as exc:
            attempt.error_phase = "open-or-write"
            attempt.error = str(exc)
            campaign_error = str(exc)
            outcome = "transport-error"
            attempts.append(attempt)
            break
        finally:
            if opened:
                try:
                    transport.close()
                    attempt.closed = True
                except Exception as exc:
                    attempt.closed = False
                    if campaign_error is None:
                        campaign_error = str(exc)
                        outcome = "transport-error"
            else:
                attempt.closed = False

        if first_valid_frame is not None:
            break

        if attempt_index < variant.connect_attempts and variant.reopen_between_attempts:
            sleep(0.05)

    report_path = str(_write_markdown_report(report_dir, test_id, variant, device, attempts, outcome, total_writes, last_outbound_hex, first_valid_frame, handshake, campaign_error))
    return HandshakeCampaignResult(
        test_id=test_id,
        variant=variant,
        report_path=report_path,
        outcome=outcome,
        safety_mode="guarded-write",
        device=device,
        writes_attempted=total_writes,
        last_outbound_hex=last_outbound_hex,
        first_valid_frame=first_valid_frame,
        handshake=handshake,
        error=campaign_error,
        attempts=attempts,
    )


def _predrain_transport(transport: PyUsbTransport, variant: HandshakeCampaignVariant) -> list[ReadEvent]:
    events: list[ReadEvent] = []
    for _ in range(variant.predrain_reads):
        result = transport.probe_read(timeout_ms=variant.read_cadence_ms)
        events.append(
            ReadEvent(
                phase="predrain",
                elapsed_ms=0,
                status=result.status,
                length=result.length,
                data_hex=result.data_hex,
                error=result.error,
            )
        )
        if result.status == "error":
            break
    return events


def _collect_first_valid_frame(
    transport: PyUsbTransport,
    variant: HandshakeCampaignVariant,
) -> tuple[EmuFrame | None, list[ReadEvent], str | None, str | None]:
    assembler = RxFrameAssembler()
    events: list[ReadEvent] = []
    started = perf_counter()

    while True:
        elapsed_ms = int((perf_counter() - started) * 1000)
        if elapsed_ms >= variant.read_window_ms:
            return None, events, None, None
        timeout_ms = min(variant.read_cadence_ms, max(1, variant.read_window_ms - elapsed_ms))
        result = transport.probe_read(timeout_ms=timeout_ms)
        event = ReadEvent(
            phase="rx",
            elapsed_ms=elapsed_ms,
            status=result.status,
            length=result.length,
            data_hex=result.data_hex,
            error=result.error,
        )
        events.append(event)

        if result.status == "error":
            return None, events, "rx", result.error
        if result.status != "data" or result.data_hex is None:
            continue

        frames = assembler.feed(bytes.fromhex(result.data_hex))
        if frames:
            return frames[0], events, None, None


def _attempt_received_any_bytes(attempt: AttemptReport) -> bool:
    return any(event.status == "data" and event.length > 0 for event in attempt.predrain_events + attempt.rx_events)


def _first_frame_elapsed_ms(events: list[ReadEvent]) -> int | None:
    for event in events:
        if event.status == "data" and event.length > 0:
            return event.elapsed_ms
    return None


def _next_test_number(report_dir: Path) -> int:
    pattern = re.compile(r"test_(\d+)")
    highest = 0
    if report_dir.exists():
        for file_path in report_dir.glob("*.md"):
            match = pattern.search(file_path.name)
            if match is None:
                continue
            highest = max(highest, int(match.group(1)))
    return highest + 1


def _workspace_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _write_markdown_report(
    report_dir: Path,
    test_id: int,
    variant: HandshakeCampaignVariant,
    device: UsbDeviceInfo | None,
    attempts: list[AttemptReport],
    outcome: str,
    writes_attempted: int,
    last_outbound_hex: str | None,
    first_valid_frame: EmuFrame | None,
    handshake: HandshakeReply | None,
    error: str | None,
) -> Path:
    report_dir.mkdir(parents=True, exist_ok=True)
    file_path = report_dir / f"{date.today().isoformat()}_test_{test_id:03d}_{variant.slug}.md"
    while file_path.exists():
        file_path = report_dir / f"{date.today().isoformat()}_test_{test_id:03d}_{variant.slug}_{len(list(report_dir.glob(file_path.stem + '*'))):02d}.md"

    lines: list[str] = [
        f"# Test {test_id:03d} - {variant.title}",
        "",
        "## Statut",
        "- Execution live en serie via la campagne handshake.",
        f"- Resultat final: `{outcome}`.",
        "",
        "## Objectif",
        f"- {variant.objective}",
        "- Chercher un premier RX valide sans sortir de la whitelist de trames OUT.",
        "",
        "## Safety mode",
        "- `guarded-write`",
        "",
        "## Preconditions",
        "- Test 001 valide: transport USB ouvert en read-only.",
        "- Test 002 valide comme point de blocage sur le connect exact sans handshake recu.",
        "- Boitier branche et acces exclusif au peripherique.",
        "",
        "## Script / logiciel de test",
        "- Lanceur de campagne: `python rebuild_client/run_handshake_campaign.py`",
        f"- Variante executee: `{variant.slug}`",
        f"- Connect exact autorise: `{CAPTURED_CONNECT_REQUEST_HEX}`",
        "- Aucune autre trame OUT n'est autorisee dans cette campagne PyUSB.",
        "",
        "## Parametres de la variante",
        f"- `settle_ms = {variant.settle_ms}`",
        f"- `predrain_reads = {variant.predrain_reads}`",
        f"- `read_cadence_ms = {variant.read_cadence_ms}`",
        f"- `read_window_ms = {variant.read_window_ms}`",
        f"- `connect_attempts = {variant.connect_attempts}`",
        f"- `reopen_between_attempts = {str(variant.reopen_between_attempts).lower()}`",
        "",
        "## Observations",
    ]

    if device is not None:
        lines.extend(
            [
                f"- Device: `VID={device.vendor_id:04x}` `PID={device.product_id:04x}` produit `{device.product}` bus `{device.bus}` adresse `{device.address}`.",
                f"- Interface: numero `{device.interface_number}`, classe `{device.interface_class}`, sous-classe `{device.interface_subclass}`, protocole `{device.interface_protocol}`.",
                f"- Endpoints: {', '.join(f'0x{endpoint.address:02x} {endpoint.direction} {endpoint.transfer_type} max={endpoint.max_packet_size}' for endpoint in device.endpoints)}.",
            ]
        )
    lines.append(f"- `writes_attempted = {writes_attempted}`")
    if last_outbound_hex is not None:
        lines.append(f"- `last_outbound_hex = {last_outbound_hex}`")
    if first_valid_frame is not None:
        lines.append(f"- Premiere frame valide recue: `{first_valid_frame.to_bytes().hex()}`.")
    if handshake is not None:
        lines.append(f"- Handshake parse: model_code `{handshake.model_code}` version `{handshake.version_word}`.")
    if error is not None:
        lines.append(f"- Erreur finale: `{error}`.")

    for attempt in attempts:
        rx_timeout_count = sum(1 for event in attempt.rx_events if event.status == "timeout")
        rx_data_bytes = sum(event.length for event in attempt.rx_events if event.status == "data")
        predrain_data_bytes = sum(event.length for event in attempt.predrain_events if event.status == "data")
        lines.extend(
            [
                f"- Attempt {attempt.attempt_index}: outbound `{attempt.outbound_hex}`, predrain_reads `{len(attempt.predrain_events)}`, predrain_data_bytes `{predrain_data_bytes}`, rx_timeouts `{rx_timeout_count}`, rx_data_bytes `{rx_data_bytes}`, closed `{str(attempt.closed).lower()}`.",
            ]
        )
        if attempt.first_valid_frame is not None:
            lines.append(
                f"- Attempt {attempt.attempt_index}: first valid frame at about `{attempt.first_valid_frame_elapsed_ms}` ms -> `{attempt.first_valid_frame.to_bytes().hex()}`."
            )
        if attempt.error is not None:
            lines.append(f"- Attempt {attempt.attempt_index}: error during `{attempt.error_phase}` -> `{attempt.error}`.")

    lines.extend(
        [
            "",
            "## Conclusion",
            *_build_conclusion_lines(outcome, handshake, first_valid_frame, attempts),
            "",
            "## Compte rendu de test",
            "- Rapport genere automatiquement par la campagne handshake live.",
        ]
    )
    file_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return file_path


def _build_conclusion_lines(
    outcome: str,
    handshake: HandshakeReply | None,
    first_valid_frame: EmuFrame | None,
    attempts: list[AttemptReport],
) -> list[str]:
    if outcome == "handshake-ok" and handshake is not None:
        return [
            "- La communication applicative A0/A1 est etablie pour le handshake.",
            f"- Le boitier a repondu au `connect` exact avec un handshake model_code `{handshake.model_code}`.",
            "- La prochaine etape logique est un poll court borne avec le meme backend et la meme strategie RX.",
        ]
    if outcome == "valid-frame" and first_valid_frame is not None:
        return [
            "- Un RX valide existe, donc la couche protocolaire commence a repondre.",
            f"- La premiere frame valide recue n'est pas un handshake: `{first_valid_frame.to_bytes().hex()}`.",
            "- La prochaine etape logique est d'identifier cette frame et de garder le meme variant comme base.",
        ]
    if outcome == "partial-bytes":
        return [
            "- Des octets RX ont ete observes mais aucun frame complet valide n'a ete reconstruit.",
            "- Le signal utile est que la boucle RX capte quelque chose, mais l'assemblage ou la fenetre de lecture reste insuffisante.",
            "- La prochaine etape logique est d'inspecter les chunks et d'ajuster la collecte avant de toucher au contenu des trames OUT.",
        ]
    if outcome == "transport-error":
        return [
            "- La variante s'est arretee sur une erreur transport ou de lecture avant d'obtenir un RX valide.",
            "- Le resultat reste utile pour borner le chemin fautif dans la campagne.",
            "- La prochaine etape logique est de comparer avec la variante suivante plutot que de reessayer sans changement.",
        ]
    no_byte_attempts = len([attempt for attempt in attempts if not _attempt_received_any_bytes(attempt)])
    return [
        "- Aucun octet RX exploitable n'a ete observe pendant la fenetre de lecture de cette variante.",
        f"- Attempts sans bytes: `{no_byte_attempts}` sur `{len(attempts)}`.",
        "- La prochaine etape logique est la variante suivante de la campagne, pas un retry identique.",
    ]