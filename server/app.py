"""FastAPI: voice catalog, HuggingFace download cache, Piper synthesis."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
from pathlib import Path

import httpx
from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

SERVER_ROOT = Path(__file__).resolve().parent
VOICES_CACHE = SERVER_ROOT / "voices_cache"

if str(SERVER_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVER_ROOT))

from synthesize import synthesize_python  # noqa: E402

_catalog_lock = threading.Lock()
_voice_fetch_locks: dict[str, threading.Lock] = {}


def _voice_lock(voice_id: str) -> threading.Lock:
    with _catalog_lock:
        if voice_id not in _voice_fetch_locks:
            _voice_fetch_locks[voice_id] = threading.Lock()
        return _voice_fetch_locks[voice_id]


def _load_catalog() -> dict:
    path = SERVER_ROOT / "voices.json"
    with path.open(encoding="utf-8") as f:
        return json.load(f)


CATALOG = _load_catalog()
# 国内访问 Hugging Face 不稳定时，可设环境变量指向镜像，例如 hf-mirror（路径需与官方 resolve URL 一致）。
BASE_URL = (
    os.environ.get("PIPER_VOICES_BASE_URL", "").strip().rstrip("/")
    or str(CATALOG["base_url"]).rstrip("/")
)
VOICE_ENTRIES: dict[str, dict] = {v["id"]: v for v in CATALOG["voices"]}

# Hugging Face 对部分默认 UA 会返回 HTML 错误页或非预期响应；用常见浏览器 UA 更稳。
_HTTPX_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
}


def _paths_for_voice(voice_id: str) -> tuple[Path, Path]:
    onnx = VOICES_CACHE / f"{voice_id}.onnx"
    cfg = VOICES_CACHE / f"{voice_id}.onnx.json"
    return onnx, cfg


def _voice_ready(voice_id: str) -> bool:
    onnx, cfg = _paths_for_voice(voice_id)
    return onnx.is_file() and cfg.is_file()


def _looks_like_html(path: Path) -> bool:
    try:
        head = path.read_bytes()[:512]
    except OSError:
        return True
    low = head.lstrip().lower()
    return low.startswith(b"<!doctype html") or low.startswith(b"<html")


def _atomic_replace(tmp: Path, dest: Path) -> None:
    dest.unlink(missing_ok=True)
    tmp.replace(dest)


def _download(url: str, dest: Path, *, min_bytes: int, is_json: bool) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    tmp.unlink(missing_ok=True)
    try:
        with httpx.Client(
            timeout=httpx.Timeout(600.0, connect=30.0),
            follow_redirects=True,
            headers=_HTTPX_HEADERS,
        ) as client:
            with client.stream("GET", url) as response:
                response.raise_for_status()
                with tmp.open("wb") as f:
                    for chunk in response.iter_bytes(chunk_size=256 * 1024):
                        f.write(chunk)
        if tmp.stat().st_size < min_bytes:
            raise ValueError(f"file too small ({tmp.stat().st_size} B), likely not a valid download")
        if _looks_like_html(tmp):
            raise ValueError("download looks like HTML (blocked page or error), not model/config")
        if is_json:
            text = tmp.read_text(encoding="utf-8-sig")
            json.loads(text)
        _atomic_replace(tmp, dest)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def ensure_voice_files(voice_id: str) -> Path:
    if voice_id not in VOICE_ENTRIES:
        raise HTTPException(status_code=404, detail="Unknown voice_id")

    onnx, cfg = _paths_for_voice(voice_id)
    if _voice_ready(voice_id):
        return onnx

    entry = VOICE_ENTRIES[voice_id]
    onnx_url = f"{BASE_URL}/{entry['onnx']}"
    json_url = f"{BASE_URL}/{entry['json']}"

    with _voice_lock(voice_id):
        if _voice_ready(voice_id):
            return onnx
        try:
            _download(onnx_url, onnx, min_bytes=500_000, is_json=False)
            _download(json_url, cfg, min_bytes=50, is_json=True)
        except httpx.HTTPStatusError as e:
            for p in (onnx, cfg):
                if p.is_file():
                    p.unlink(missing_ok=True)
            body = (e.response.text or "")[:500]
            raise HTTPException(
                status_code=502,
                detail=f"HTTP {e.response.status_code} from voice host: {body or str(e)}",
            ) from e
        except (httpx.RequestError, OSError, ValueError) as e:
            for p in (onnx, cfg):
                if p.is_file():
                    p.unlink(missing_ok=True)
            raise HTTPException(status_code=502, detail=f"Download failed: {e}") from e

    return onnx


app = FastAPI(title="Piper TTS demo API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/voices")
def list_voices() -> dict:
    voices = []
    for v in CATALOG["voices"]:
        vid = v["id"]
        voices.append(
            {
                "id": vid,
                "label": v["label"],
                "hint": v.get("hint", ""),
                "downloaded": _voice_ready(vid),
            }
        )
    return {"voices": voices}


class VoiceIdBody(BaseModel):
    voice_id: str


@app.post("/api/prefetch")
def prefetch_voice(body: VoiceIdBody) -> dict:
    already = _voice_ready(body.voice_id)
    ensure_voice_files(body.voice_id)
    return {"ok": True, "voice_id": body.voice_id, "already_cached": already}


class SpeakBody(BaseModel):
    voice_id: str
    text: str = Field(..., min_length=1, max_length=5000)


@app.post("/api/speak")
def speak(body: SpeakBody, background_tasks: BackgroundTasks):
    ensure_voice_files(body.voice_id)
    onnx, _ = _paths_for_voice(body.voice_id)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        out = Path(tmp.name)
    code, err = synthesize_python(onnx, body.text.strip(), out)
    if code != 0:
        out.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=err or "Synthesis failed")
    background_tasks.add_task(lambda p=out: p.unlink(missing_ok=True))
    return FileResponse(
        path=out,
        media_type="audio/wav",
        filename="speech.wav",
    )
