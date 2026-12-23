"""Authenticated local-demo speech recognition. Never uploads audio to an AI provider."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import BoundedSemaphore, Lock
from time import monotonic
import wave

from school_jarvis_gateway import GatewayError

_ROOT = Path.home() / "nexbridge-jarvis-schools"
PYTHON = _ROOT / ".voice-venv" / "Scripts" / "python.exe"
CACHE = _ROOT / ".voice-models"
MAX_BYTES = 384044  # 12 seconds of mono 16 kHz PCM and header
_slot = BoundedSemaphore(1)
_lock = Lock()
_last = []

def ready():
    return PYTHON.is_file() and (CACHE / "READY").is_file()

def validate(raw):
    try:
        with wave.open(io.BytesIO(raw), "rb") as audio:
            if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) != (1, 2, 16000):
                raise ValueError()
            frames = audio.getnframes()
            if not 1 <= frames <= 192000 or len(audio.readframes(frames)) != frames * 2:
                raise ValueError()
    except (ValueError, wave.Error, EOFError):
        raise GatewayError(400, "Send a short mono PCM voice recording.")

def transcribe(raw):
    validate(raw)
    if not ready():
        raise GatewayError(503, "Local speech recognition is not installed on the school server.")
    with _lock:
        now = monotonic()
        _last[:] = [t for t in _last if now-t < 3600]
        if len(_last) >= 30 or sum(now-t < 60 for t in _last) >= 5:
            raise GatewayError(429, "Voice limit reached. Type your question or try again later.")
        if not _slot.acquire(blocking=False):
            raise GatewayError(429, "Jarvis is processing another voice request.")
        _last.append(now)
    try:
        env = {**os.environ, "HF_HUB_OFFLINE":"1", "HF_HUB_DISABLE_TELEMETRY":"1"}
        result = subprocess.run([str(PYTHON), "-B", str(Path(__file__).resolve()), "--worker"],
                                input=raw, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                env=env, timeout=65, creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        if result.returncode or len(result.stdout)>4096:
            raise ValueError()
        text = json.loads(result.stdout)["text"]
        if not isinstance(text,str):
            raise ValueError()
        return {"text":text[:240]}
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
        raise GatewayError(503, "Local speech recognition could not finish. Type your question or try again.")
    finally:
        _slot.release()

def worker():
    os.environ["HF_HUB_OFFLINE"]="1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"]="1"
    import numpy as np
    from faster_whisper import WhisperModel
    raw = sys.stdin.buffer.read(MAX_BYTES+1)
    validate(raw)
    with wave.open(io.BytesIO(raw),"rb") as audio:
        samples=np.frombuffer(audio.readframes(audio.getnframes()),dtype="<i2").astype(np.float32)/32768
    model=WhisperModel("base",device="cpu",compute_type="int8",cpu_threads=2,download_root=str(CACHE),local_files_only=True)
    segments,_=model.transcribe(samples,language="en",beam_size=2,vad_filter=True,condition_on_previous_text=False,initial_prompt="School administration, attendance, class registers, fees, admissions, results, EduOS.")
    print(json.dumps({"text":" ".join(s.text.strip() for s in segments).strip()[:240]}))

if __name__ == "__main__" and "--worker" in sys.argv:
    worker()
