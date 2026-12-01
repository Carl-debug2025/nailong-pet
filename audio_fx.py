import os
import tempfile
import wave
from pathlib import Path
from typing import Any, Optional, Tuple


def _wsola_time_stretch(signal, tempo_rate: float, sr: int):
    """Change playback tempo without altering pitch using WSOLA."""
    import numpy as np

    if abs(tempo_rate - 1.0) < 1e-3:
        return signal

    n = len(signal)
    win_len = max(512, int(round(sr * 0.046)))
    if win_len % 2 == 1:
        win_len += 1
    syn_hop = win_len // 2
    search_radius = max(32, win_len // 8)
    window = np.hanning(win_len).astype(np.float32)

    out_len = max(win_len, int(round(n / tempo_rate)))
    out = np.zeros(out_len + win_len, dtype=np.float32)
    norm = np.zeros(out_len + win_len, dtype=np.float32)

    first = signal[:win_len]
    out[: len(first)] += first * window[: len(first)]
    norm[: len(first)] += window[: len(first)]

    in_pos = 0.0
    out_pos = syn_hop
    ana_hop = syn_hop * tempo_rate

    while out_pos + win_len < out_len:
        in_pos += ana_hop
        ideal = int(round(in_pos))
        if ideal + win_len >= n:
            break

        lo = max(0, ideal - search_radius)
        hi = min(n - win_len, ideal + search_radius)
        best_idx = ideal

        if hi > lo:
            ref = out[out_pos : out_pos + syn_hop]
            best_score = -1e30
            for cand in range(lo, hi + 1, 2):
                seg = signal[cand : cand + syn_hop]
                score = float(np.dot(ref, seg))
                if score > best_score:
                    best_score = score
                    best_idx = cand

        frame = signal[best_idx : best_idx + win_len]
        out[out_pos : out_pos + win_len] += frame * window
        norm[out_pos : out_pos + win_len] += window
        out_pos += syn_hop

    valid = norm > 1e-4
    out[valid] /= norm[valid]
    return out[:out_pos]


def _resample_linear(signal, factor: float):
    """Resample by factor (>1 raises pitch and shortens duration)."""
    import numpy as np

    if abs(factor - 1.0) < 1e-3 or len(signal) < 2:
        return signal
    new_len = max(1, int(round(len(signal) / factor)))
    x_old = np.arange(len(signal), dtype=np.float32)
    x_new = np.linspace(0, len(signal) - 1, new_len, dtype=np.float32)
    return np.interp(x_new, x_old, signal).astype(np.float32)


class AudioFxProcessor:
    """Lazy-loading speed/pitch WAV processor (zero numpy RAM at idle)."""

    def __init__(self, source_wav: Path) -> None:
        self._source_wav = source_wav
        self._sr: int = 22050
        self._samples: Any = None
        self._cache_key: Optional[Tuple[float, int]] = None
        self._temp_files: list[Path] = []
        self._current_path: Optional[Path] = None

    def _ensure_loaded(self) -> bool:
        if self._samples is not None:
            return True
        if not self._source_wav.exists():
            return False
        import numpy as np

        with wave.open(str(self._source_wav), "rb") as wf:
            self._sr = wf.getframerate()
            channels = wf.getnchannels()
            raw = wf.readframes(wf.getnframes())
        data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        if channels > 1:
            data = data.reshape(-1, channels).mean(axis=1)
        self._samples = data
        return True

    def get_audio_path(self, speed: float, pitch_semitones: int) -> Path:
        speed = max(0.5, min(2.0, round(speed, 2)))
        pitch_semitones = max(-12, min(12, int(pitch_semitones)))

        if abs(speed - 1.0) < 1e-3 and pitch_semitones == 0:
            return self._source_wav

        key = (speed, pitch_semitones)
        if self._cache_key == key and self._current_path and self._current_path.exists():
            return self._current_path

        if not self._ensure_loaded():
            return self._source_wav

        import numpy as np

        pitch_factor = 2.0 ** (pitch_semitones / 12.0)
        tempo_rate = speed / pitch_factor
        stretched = _wsola_time_stretch(self._samples, tempo_rate, self._sr)
        processed = _resample_linear(stretched, pitch_factor)

        peak = float(np.max(np.abs(processed))) if len(processed) else 0.0
        if peak > 0.98:
            processed = processed * (0.98 / peak)
        pcm16 = np.clip(processed * 32767.0, -32768, 32767).astype(np.int16)

        fd, tmp_name = tempfile.mkstemp(prefix="nailong_fx_", suffix=".wav")
        os.close(fd)
        out_path = Path(tmp_name)
        with wave.open(str(out_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(self._sr)
            wf.writeframes(pcm16.tobytes())

        self._cleanup_old_temp_files(keep=out_path)
        self._temp_files.append(out_path)
        self._cache_key = key
        self._current_path = out_path
        return out_path

    def _cleanup_old_temp_files(self, keep: Optional[Path] = None) -> None:
        remaining = []
        for p in self._temp_files:
            if keep is not None and p == keep:
                remaining.append(p)
                continue
            try:
                if p.exists():
                    p.unlink()
            except OSError:
                remaining.append(p)
        self._temp_files = remaining

    def cleanup(self) -> None:
        self._cleanup_old_temp_files(keep=None)
        self._samples = None
