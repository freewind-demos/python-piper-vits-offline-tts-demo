"""
Call the Piper CLI locally: small ONNX models, fully offline after download.

Needs on PATH:
  - piper (see project README for install)
  - model files under models/ or PIPER_MODEL env
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path


def default_model_path(repo_root: Path) -> Path:
    override = os.environ.get("PIPER_MODEL")
    if override:
        return Path(override)
    return repo_root / "models" / "zh_CN-huayan-medium.onnx"


def find_piper() -> str:
    return os.environ.get("PIPER_BINARY") or shutil.which("piper") or ""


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
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    model = default_model_path(repo_root)
    piper = find_piper()

    if not piper:
        print("piper not found. Install binary and retry (see README).", file=sys.stderr)
        return 1
    if not model.is_file():
        print(f"model missing: {model}\nDownload .onnx + .onnx.json (see README).", file=sys.stderr)
        return 1

    json_sidecar = model.with_suffix(".onnx.json")
    if not json_sidecar.is_file():
        print(f"model json missing: {json_sidecar}", file=sys.stderr)
        return 1

    cmd = [
        piper,
        "--model",
        str(model),
        "--output_file",
        str(Path(args.output).resolve()),
    ]
    proc = subprocess.run(
        cmd,
        input=args.text.encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if proc.returncode != 0:
        print(proc.stderr.decode("utf-8", errors="replace"), file=sys.stderr)
        return proc.returncode
    print(Path(args.output).resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
