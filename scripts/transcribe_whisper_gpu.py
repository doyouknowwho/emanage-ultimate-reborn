from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import torch
from faster_whisper import WhisperModel


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Transcribe audio/video with faster-whisper on a forced GPU device."
    )
    parser.add_argument("input_file", help="Path to the source audio or video file")
    parser.add_argument(
        "--output-dir",
        required=True,
        help="Directory where transcript outputs will be written",
    )
    parser.add_argument("--model", default="large-v3", help="Whisper model name or path")
    parser.add_argument("--device", default="cuda", help="Inference device to use")
    parser.add_argument(
        "--device-index",
        type=int,
        default=0,
        help="GPU index to use when device is cuda",
    )
    parser.add_argument(
        "--compute-type",
        default="float16",
        help="CTranslate2 compute type to use on the selected device",
    )
    parser.add_argument("--task", default="transcribe", choices=["transcribe", "translate"])
    parser.add_argument("--language", default=None, help="Optional source language")
    parser.add_argument(
        "--initial-prompt",
        default="",
        help="Optional prompt to bias transcription toward domain terms",
    )
    parser.add_argument("--beam-size", type=int, default=5, help="Beam size for decoding")
    parser.add_argument(
        "--disable-vad-filter",
        action="store_true",
        help="Disable voice activity detection filtering",
    )
    return parser.parse_args()


def format_srt_timestamp(seconds: float) -> str:
    total_milliseconds = max(0, int(round(seconds * 1000)))
    hours, remainder = divmod(total_milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, milliseconds = divmod(remainder, 1_000)
    return f"{hours:02d}:{minutes:02d}:{whole_seconds:02d},{milliseconds:03d}"


def word_to_dict(word: object) -> dict[str, float | str | None]:
    return {
        "start": getattr(word, "start", None),
        "end": getattr(word, "end", None),
        "word": getattr(word, "word", ""),
        "probability": getattr(word, "probability", None),
    }


def segment_to_dict(segment: object) -> dict[str, object]:
    words = getattr(segment, "words", None) or []
    return {
        "id": getattr(segment, "id", None),
        "seek": getattr(segment, "seek", None),
        "start": getattr(segment, "start", None),
        "end": getattr(segment, "end", None),
        "text": getattr(segment, "text", "").strip(),
        "avg_logprob": getattr(segment, "avg_logprob", None),
        "compression_ratio": getattr(segment, "compression_ratio", None),
        "no_speech_prob": getattr(segment, "no_speech_prob", None),
        "words": [word_to_dict(word) for word in words],
    }


def build_compute_types(requested_type: str, device: str) -> list[str]:
    compute_types = [requested_type]
    if device.startswith("cuda") and requested_type == "float16":
        compute_types.append("int8_float16")
    return compute_types


def is_gpu_memory_error(error: Exception) -> bool:
    message = str(error).lower()
    return "out of memory" in message or ("cuda" in message and "memory" in message)


def transcribe_once(
    input_path: Path,
    model_name: str,
    device: str,
    device_index: int,
    compute_type: str,
    transcribe_kwargs: dict[str, object],
) -> tuple[object, list[dict[str, object]]]:
    model = WhisperModel(
        model_name,
        device=device,
        device_index=device_index,
        compute_type=compute_type,
    )
    segments, info = model.transcribe(str(input_path), **transcribe_kwargs)
    materialized_segments = [segment_to_dict(segment) for segment in segments]
    return info, materialized_segments


def write_outputs(
    input_path: Path,
    output_dir: Path,
    info: object,
    segments: list[dict[str, object]],
    model_name: str,
    device: str,
    device_index: int,
    compute_type: str,
    elapsed_seconds: float,
) -> None:
    stem = input_path.stem
    txt_path = output_dir / f"{stem}.txt"
    srt_path = output_dir / f"{stem}.srt"
    json_path = output_dir / f"{stem}.json"

    with txt_path.open("w", encoding="utf-8") as txt_handle:
        for segment in segments:
            text = str(segment["text"]).strip()
            if text:
                txt_handle.write(text)
                txt_handle.write("\n")

    with srt_path.open("w", encoding="utf-8") as srt_handle:
        line_number = 1
        for segment in segments:
            text = str(segment["text"]).strip()
            if not text:
                continue
            srt_handle.write(f"{line_number}\n")
            srt_handle.write(
                f"{format_srt_timestamp(float(segment['start'] or 0.0))} --> "
                f"{format_srt_timestamp(float(segment['end'] or 0.0))}\n"
            )
            srt_handle.write(text)
            srt_handle.write("\n\n")
            line_number += 1

    payload = {
        "input_file": str(input_path),
        "model": model_name,
        "device": device,
        "device_index": device_index,
        "compute_type": compute_type,
        "elapsed_seconds": elapsed_seconds,
        "language": getattr(info, "language", None),
        "language_probability": getattr(info, "language_probability", None),
        "duration": getattr(info, "duration", None),
        "duration_after_vad": getattr(info, "duration_after_vad", None),
        "segments": segments,
    }
    with json_path.open("w", encoding="utf-8") as json_handle:
        json.dump(payload, json_handle, ensure_ascii=False, indent=2)


def main() -> int:
    args = parse_args()

    input_path = Path(args.input_file).expanduser().resolve()
    output_dir = Path(args.output_dir).expanduser().resolve()

    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    if args.device.startswith("cuda") and not torch.cuda.is_available():
        raise RuntimeError("CUDA was requested, but this interpreter does not expose a CUDA device.")

    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"Using torch {torch.__version__}")
    if args.device.startswith("cuda"):
        print(f"Using GPU {args.device_index}: {torch.cuda.get_device_name(args.device_index)}")

    transcribe_kwargs: dict[str, object] = {
        "task": args.task,
        "beam_size": args.beam_size,
        "word_timestamps": True,
        "condition_on_previous_text": True,
        "vad_filter": not args.disable_vad_filter,
        "temperature": 0.0,
    }
    if args.language:
        transcribe_kwargs["language"] = args.language
    if args.initial_prompt:
        transcribe_kwargs["initial_prompt"] = args.initial_prompt

    last_error: Exception | None = None
    start_time = time.perf_counter()

    for compute_type in build_compute_types(args.compute_type, args.device):
        print(f"Loading model: {args.model}")
        print(f"Requested device: {args.device}")
        print(f"Requested compute type: {compute_type}")
        try:
            info, segments = transcribe_once(
                input_path=input_path,
                model_name=args.model,
                device=args.device,
                device_index=args.device_index,
                compute_type=compute_type,
                transcribe_kwargs=transcribe_kwargs,
            )
            elapsed_seconds = time.perf_counter() - start_time
            print(f"Detected language: {getattr(info, 'language', 'unknown')}")
            print(f"Segments: {len(segments)}")
            write_outputs(
                input_path=input_path,
                output_dir=output_dir,
                info=info,
                segments=segments,
                model_name=args.model,
                device=args.device,
                device_index=args.device_index,
                compute_type=compute_type,
                elapsed_seconds=elapsed_seconds,
            )
            print(f"Transcript written to: {output_dir / f'{input_path.stem}.txt'}")
            print(f"Subtitle written to: {output_dir / f'{input_path.stem}.srt'}")
            print(f"Metadata written to: {output_dir / f'{input_path.stem}.json'}")
            return 0
        except Exception as error:
            last_error = error
            if compute_type != args.compute_type:
                raise
            if not is_gpu_memory_error(error):
                raise
            print("float16 did not fit in GPU memory, retrying with int8_float16 on the same GPU.")

    if last_error is not None:
        raise last_error
    return 1


if __name__ == "__main__":
    raise SystemExit(main())