"""
Offline Piper TTS: ONNX voice + either the official ``piper`` CLI or the ``piper-tts`` Python package.

Model: ``models/*.onnx`` + ``.onnx.json``, or ``PIPER_MODEL``.

Backends (``--backend`` or ``PIPER_BACKEND``):
  auto — try CLI first, fall back to Python (recommended on macOS; upstream CLI archives often lack .dylibs).
  cli  — ``piper`` subprocess only.
  python — ``pip install -r requirements.txt`` then uses ``PiperVoice``.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import wave
from pathlib import Path


def default_model_path(repo_root: Path) -> Path:
    override = os.environ.get("PIPER_MODEL")
    if override:
        return Path(override)
    return repo_root / "models" / "zh_CN-huayan-medium.onnx"


def find_piper() -> str:
    return os.environ.get("PIPER_BINARY") or shutil.which("piper") or ""


def synthesize_cli(piper_exe: str, model: Path, text: str, output: Path) -> int:
    cmd = [
        piper_exe,
        "--model",
        str(model),
        "--output_file",
        str(output.resolve()),
    ]
    proc = subprocess.run(
        cmd,
        input=text.encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if proc.returncode != 0:
        print(proc.stderr.decode("utf-8", errors="replace"), file=sys.stderr)
    return proc.returncode


def synthesize_python(model: Path, text: str, output: Path) -> tuple[int, str | None]:
    try:
        from piper import PiperVoice
    except ImportError:
        msg = (
            "piper (Python) not installed. Run: cd server && python3.11 -m venv .venv && "
            ".venv/bin/pip install -r requirements.txt"
        )
        print(msg, file=sys.stderr)
        return 1, msg

    voice = PiperVoice.load(model)
    out_path = output.resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        chunks = list(voice.synthesize(text))
    except ModuleNotFoundError as e:
        bad = getattr(e, "name", None) == "g2pw" or (
            e.args and isinstance(e.args[0], str) and "g2pw" in e.args[0].lower()
        )
        if bad:
            msg = (
                "缺少中文 PINYIN 依赖：pip 包 g2pW（import 名为 g2pw），小雅/超文等音色需要。"
                " 在 server 目录执行: .venv/bin/pip install -U -r requirements.txt"
            )
            print(msg, file=sys.stderr)
            return 1, msg
        raise

    if not chunks:
        msg = (
            "piper: no audio chunks (empty phonemes). Try other text/voice or avoid mixing "
            "scripts this model does not cover."
        )
        print(msg, file=sys.stderr)
        return 1, msg

    with wave.open(str(out_path), "wb") as wav_file:
        first = chunks[0]
        wav_file.setnchannels(first.sample_channels)
        wav_file.setsampwidth(first.sample_width)
        wav_file.setframerate(first.sample_rate)
        for chunk in chunks:
            wav_file.writeframes(chunk.audio_int16_bytes)
    return 0, None


def main() -> int:
    parser = argparse.ArgumentParser(description="Piper offline TTS (stdin or --text)")
    parser.add_argument(
        "--text",
        default="大家好，这是 Piper 离线语音。Hello from Piper.",
        help="Text to synthesize",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="out.wav",
        help="Output WAV path",
    )
    parser.add_argument(
        "--backend",
        choices=("auto", "cli", "python"),
        default=os.environ.get("PIPER_BACKEND", "auto"),
        help="auto: try piper CLI then Python; cli/python: force one backend",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent
    model = default_model_path(repo_root)
    output_path = Path(args.output)

    if not model.is_file():
        print(f"model missing: {model}\nDownload .onnx + .onnx.json (see README).", file=sys.stderr)
        return 1

    json_sidecar = model.with_suffix(".onnx.json")
    if not json_sidecar.is_file():
        print(f"model json missing: {json_sidecar}", file=sys.stderr)
        return 1

    backend = args.backend
    piper_exe = find_piper()

    if backend == "python":
        rc, _ = synthesize_python(model, args.text, output_path)
        if rc == 0:
            print(output_path.resolve())
        return rc

    if backend == "cli":
        if not piper_exe:
            print("piper CLI not found. Set PIPER_BINARY or install piper (see README).", file=sys.stderr)
            return 1
        rc = synthesize_cli(piper_exe, model, args.text, output_path)
        if rc == 0:
            print(output_path.resolve())
        return rc

    # auto
    if piper_exe:
        rc = synthesize_cli(piper_exe, model, args.text, output_path)
        if rc == 0:
            print(output_path.resolve())
            return 0
        print("piper CLI failed; falling back to Python backend.", file=sys.stderr)

    rc, _ = synthesize_python(model, args.text, output_path)
    if rc == 0:
        print(output_path.resolve())
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
