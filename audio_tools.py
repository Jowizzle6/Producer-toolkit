"""Audio processing helpers that wrap ffmpeg and Demucs."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from .file_utils import clean_name, ensure_unique_folder, safe_copy_file


def command_exists(command: str) -> bool:
    """Check whether a command-line tool is available."""
    return shutil.which(command) is not None


def convert_to_wav_with_ffmpeg(source: Path, destination: Path) -> Path:
    """Convert an audio file to WAV using ffmpeg."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    command = [
        "ffmpeg",
        "-y",
        "-i",
        str(source),
        "-vn",
        "-acodec",
        "pcm_s16le",
        str(destination),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "ffmpeg could not convert this file.")
    return destination


def audio_duration_seconds(path: Path) -> float | None:
    """Return audio duration using ffprobe when available."""
    if not command_exists("ffprobe"):
        return None

    command = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(path),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        return None

    try:
        return float(result.stdout.strip())
    except ValueError:
        return None


def stem_manifest(folder: Path, mode: str) -> list[dict[str, object]]:
    """Validate expected stems and return display/download metadata."""
    expected_names = (
        ["vocals.wav", "no_vocals.wav"]
        if mode.startswith("2 stems")
        else ["vocals.wav", "drums.wav", "bass.wav", "other.wav"]
    )
    missing = [name for name in expected_names if not (folder / name).is_file()]
    if missing:
        raise RuntimeError(
            "Demucs did not create every expected stem. Missing: "
            + ", ".join(missing)
        )

    manifest = []
    for name in expected_names:
        path = folder / name
        manifest.append(
            {
                "name": name,
                "path": path,
                "size_bytes": path.stat().st_size,
                "duration_seconds": audio_duration_seconds(path),
            }
        )
    return manifest


def run_demucs(input_file: Path, output_parent: Path, song_name: str, mode: str) -> Path:
    """Run Demucs and copy WAV stems into a clean final folder."""
    if not command_exists("demucs"):
        raise RuntimeError("Demucs is not installed or is not available in Terminal.")

    if not command_exists("ffmpeg"):
        raise RuntimeError("ffmpeg is not installed or is not available in Terminal.")

    final_folder = ensure_unique_folder(output_parent, song_name)

    with tempfile.TemporaryDirectory(prefix="producer_toolkit_demucs_") as temp_dir:
        temp_path = Path(temp_dir)
        demucs_input = Path(input_file)

        # Demucs can read common formats, but converting AIFF/AIF first avoids
        # many macOS codec surprises.
        if input_file.suffix.lower() in {".aiff", ".aif"}:
            demucs_input = convert_to_wav_with_ffmpeg(
                input_file,
                temp_path / f"{clean_name(input_file.stem)}.wav",
            )

        command = [
            "demucs",
            "--jobs",
            "1",
            "--out",
            str(temp_path),
            "--filename",
            "{stem}.{ext}",
        ]
        if mode.startswith("2 stems"):
            command.extend(["--two-stems", "vocals"])
        command.append(str(demucs_input))

        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or "Demucs could not split this file.")

        wav_files = sorted(temp_path.rglob("*.wav"))
        if not wav_files:
            raise RuntimeError("Demucs finished, but no WAV stem files were found.")

        for wav_file in wav_files:
            safe_copy_file(wav_file, final_folder / wav_file.name)

    stem_manifest(final_folder, mode)
    return final_folder
