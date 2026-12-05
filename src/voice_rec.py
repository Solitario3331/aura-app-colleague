"""Voice input for the Atlas app: record the microphone with Windows' own MCI (no extra packages) and turn the
speech into text with the local Whisper model (faster-whisper, GPU if it works, else CPU)."""
import ctypes
import threading

_ALIAS = "aurarec"
_LOCK = threading.Lock()
_STATE = {"on": False}
_MODEL = {}


def _mci(cmd: str) -> str:
    buf = ctypes.create_unicode_buffer(256)
    err = ctypes.windll.winmm.mciSendStringW(cmd, buf, 255, None)
    if err:
        msg = ctypes.create_unicode_buffer(256)
        ctypes.windll.winmm.mciGetErrorStringW(err, msg, 255)
        raise OSError(msg.value or "microphone error %d" % err)
    return buf.value


def start() -> None:
    with _LOCK:
        if _STATE["on"]:
            return
        try:
            _mci("close " + _ALIAS)
        except OSError:
            pass
        last = None
        for fmt in ("bitspersample 16 samplespersec 16000 channels 1 bytespersec 32000 alignment 2",
                    "bitspersample 16 samplespersec 44100 channels 2 bytespersec 176400 alignment 4", ""):
            _mci("open new type waveaudio alias " + _ALIAS)
            try:
                if fmt:  # all format values in ONE command, or Windows refuses the format
                    _mci("set %s %s" % (_ALIAS, fmt))
                _mci("record " + _ALIAS)
                _STATE["on"] = True
                return
            except OSError as exc:
                last = exc
                _mci("close " + _ALIAS)
        raise last


def stop(path: str) -> str:
    """Stops recording and saves a .wav file; returns its path."""
    with _LOCK:
        if not _STATE["on"]:
            raise OSError("not recording")
        _STATE["on"] = False
        try:
            _mci("stop " + _ALIAS)
            _mci('save %s "%s"' % (_ALIAS, path))
        finally:
            try:
                _mci("close " + _ALIAS)
            except OSError:
                pass
    return path


def level() -> int:
    """How loud the microphone is right now, 0-100 (0 when not recording or unknown)."""
    if not _STATE["on"]:
        return 0
    try:
        v = int(_mci("status %s level" % _ALIAS) or 0)
    except (OSError, ValueError):
        return 0
    return max(0, min(100, v * 100 // 128 if v <= 255 else v * 100 // 32768))


def cancel() -> None:
    with _LOCK:
        _STATE["on"] = False
        try:
            _mci("close " + _ALIAS)
        except OSError:
            pass


def _model():
    if "m" not in _MODEL:
        from faster_whisper import WhisperModel
        try:
            _MODEL["m"] = WhisperModel("small", device="cuda", compute_type="float16")
        except Exception:
            _MODEL["m"] = WhisperModel("small", device="cpu", compute_type="int8")
    return _MODEL["m"]


def _load_wav(path: str):
    """16 kHz mono float32 samples (read with the wave module; avoids PyAV, whose version can clash)."""
    import wave

    import numpy as np
    with wave.open(path, "rb") as w:
        rate, ch, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if width != 2:
        raise OSError("unexpected recording format")
    a = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    if rate != 16000 and len(a):
        n = int(len(a) * 16000 / rate)
        a = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a).astype(np.float32)
    return a


def _run(audio) -> str:
    segments, _info = _model().transcribe(audio, vad_filter=True, beam_size=5)
    return " ".join(s.text.strip() for s in segments).strip()


def transcribe(path: str) -> str:
    audio = _load_wav(path)
    try:
        return _run(audio)
    except RuntimeError as exc:  # GPU libraries missing (e.g. cublas64_12.dll): use the CPU from now on
        if not any(k in str(exc).lower() for k in ("cublas", "cudnn", "cuda", ".dll")):
            raise
        from faster_whisper import WhisperModel
        _MODEL["m"] = WhisperModel("small", device="cpu", compute_type="int8")
        return _run(audio)
