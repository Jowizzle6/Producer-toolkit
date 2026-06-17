"""Simple local key and tempo detection.

The detector is intentionally lightweight. It uses ffmpeg for decoding when
available, then estimates tempo from audio energy pulses and key from pitch
class energy. Results should be treated as helpful starting points, not final
music-theory truth.
"""

from __future__ import annotations

import math
import subprocess
import wave
from pathlib import Path

import numpy as np

from .audio_tools import command_exists


NOTE_NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
MAJOR_PROFILE = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR_PROFILE = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def _decode_with_ffmpeg(source: Path, destination: Path, sample_rate: int) -> Path:
    """Decode any ffmpeg-supported audio file to mono 16-bit WAV."""
    command = [
        "ffmpeg",
        "-y",
        "-i",
        str(source),
        "-vn",
        "-ac",
        "1",
        "-ar",
        str(sample_rate),
        "-acodec",
        "pcm_s16le",
        str(destination),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "ffmpeg could not read this audio file.")
    return destination


def _read_wav_mono(path: Path) -> tuple[np.ndarray, int]:
    """Read a PCM WAV file into a mono floating-point NumPy array."""
    with wave.open(str(path), "rb") as wav_file:
        channels = wav_file.getnchannels()
        sample_rate = wav_file.getframerate()
        sample_width = wav_file.getsampwidth()
        frames = wav_file.readframes(wav_file.getnframes())

    if sample_width == 1:
        audio = np.frombuffer(frames, dtype=np.uint8).astype(np.float32)
        audio = (audio - 128.0) / 128.0
    elif sample_width == 2:
        audio = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    elif sample_width == 3:
        raw = np.frombuffer(frames, dtype=np.uint8).reshape(-1, 3)
        signed = (
            raw[:, 0].astype(np.int32)
            | (raw[:, 1].astype(np.int32) << 8)
            | (raw[:, 2].astype(np.int32) << 16)
        )
        signed = np.where(signed & 0x800000, signed - 0x1000000, signed)
        audio = signed.astype(np.float32) / 8388608.0
    elif sample_width == 4:
        audio = np.frombuffer(frames, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        raise RuntimeError("This WAV bit depth is not supported by the simple detector.")

    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1)

    return audio, sample_rate


def load_audio_for_analysis(source: Path, work_folder: Path, sample_rate: int = 22050) -> tuple[np.ndarray, int]:
    """Load audio for analysis, using ffmpeg when available."""
    if command_exists("ffmpeg"):
        wav_path = work_folder / "analysis.wav"
        _decode_with_ffmpeg(source, wav_path, sample_rate)
        return _read_wav_mono(wav_path)

    if source.suffix.lower() == ".wav":
        return _read_wav_mono(source)

    raise RuntimeError("ffmpeg is needed to analyze MP3, AIFF, AIF, and FLAC files.")


def estimate_tempo(audio: np.ndarray, sample_rate: int) -> tuple[float | None, float]:
    """Estimate BPM from short-term energy changes."""
    if audio.size < sample_rate * 3:
        return None, 0.0

    hop = 512
    frame = 1024
    usable = audio[: audio.size - (audio.size % hop)]
    if usable.size < frame:
        return None, 0.0

    starts = np.arange(0, usable.size - frame, hop)
    energy = np.array([np.sqrt(np.mean(usable[start : start + frame] ** 2)) for start in starts])
    onset = np.diff(energy, prepend=energy[0])
    onset = np.maximum(onset, 0.0)

    if np.max(onset) <= 0:
        return None, 0.0

    onset = onset - np.mean(onset)
    autocorr = np.correlate(onset, onset, mode="full")[len(onset) - 1 :]
    envelope_rate = sample_rate / hop
    min_lag = max(1, int(envelope_rate * 60 / 200))
    max_lag = min(len(autocorr) - 1, int(envelope_rate * 60 / 60))

    if max_lag <= min_lag:
        return None, 0.0

    search = autocorr[min_lag:max_lag]
    best_lag = int(np.argmax(search) + min_lag)
    bpm = 60 * envelope_rate / best_lag

    while bpm < 70:
        bpm *= 2
    while bpm > 180:
        bpm /= 2

    confidence = float(np.clip(search.max() / (autocorr[0] + 1e-9), 0.0, 1.0))
    return round(float(bpm), 1), round(confidence, 2)


def estimate_key(audio: np.ndarray, sample_rate: int) -> tuple[str | None, float]:
    """Estimate musical key with pitch-class energy and key profiles."""
    if audio.size < sample_rate:
        return None, 0.0

    frame = 4096
    hop = 2048
    if audio.size < frame:
        return None, 0.0

    window = np.hanning(frame)
    freqs = np.fft.rfftfreq(frame, 1 / sample_rate)
    usable_bins = np.where((freqs >= 80) & (freqs <= 5000))[0]
    chroma = np.zeros(12, dtype=np.float64)

    for start in range(0, audio.size - frame, hop):
        spectrum = np.abs(np.fft.rfft(audio[start : start + frame] * window))
        for bin_index in usable_bins:
            frequency = freqs[bin_index]
            midi_note = int(round(69 + 12 * math.log2(frequency / 440.0)))
            chroma[midi_note % 12] += spectrum[bin_index]

    if chroma.sum() <= 0:
        return None, 0.0

    chroma = chroma / (np.linalg.norm(chroma) + 1e-9)
    scores: list[tuple[float, str]] = []
    for root in range(12):
        major = np.roll(MAJOR_PROFILE, root)
        minor = np.roll(MINOR_PROFILE, root)
        major = major / np.linalg.norm(major)
        minor = minor / np.linalg.norm(minor)
        scores.append((float(np.dot(chroma, major)), f"{NOTE_NAMES[root]} major"))
        scores.append((float(np.dot(chroma, minor)), f"{NOTE_NAMES[root]} minor"))

    scores.sort(reverse=True)
    best_score, best_key = scores[0]
    second_score = scores[1][0]
    confidence = float(np.clip(best_score - second_score, 0.0, 1.0))
    return best_key, round(confidence, 2)


def analyze_key_and_tempo(source: Path, work_folder: Path) -> dict[str, float | str | None]:
    """Analyze a local audio file and return key, BPM, and confidence values."""
    audio, sample_rate = load_audio_for_analysis(source, work_folder)

    # Analyze at most the first five minutes to keep the local app responsive.
    max_samples = sample_rate * 60 * 5
    audio = audio[:max_samples]

    tempo, tempo_confidence = estimate_tempo(audio, sample_rate)
    key, key_confidence = estimate_key(audio, sample_rate)

    return {
        "tempo": tempo,
        "tempo_confidence": tempo_confidence,
        "key": key,
        "key_confidence": key_confidence,
    }
