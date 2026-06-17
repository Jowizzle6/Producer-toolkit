"""Shared file helpers for Producer Toolkit.

These functions keep file operations safe: originals are not deleted, and
existing files or folders are never overwritten.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path


AUDIO_EXTENSIONS = {".wav", ".mp3", ".aiff", ".aif", ".flac"}


def clean_name(value: str, fallback: str = "Untitled") -> str:
    """Return a filesystem-friendly name while keeping it readable."""
    cleaned = re.sub(r"[^\w\s.-]", "", value or "").strip()
    cleaned = re.sub(r"\s+", "_", cleaned)
    return cleaned or fallback


def unique_path(path: Path) -> Path:
    """Return path if free, otherwise add _02, _03, etc."""
    path = Path(path)
    if not path.exists():
        return path

    parent = path.parent
    stem = path.stem
    suffix = path.suffix
    number = 2

    while True:
        candidate = parent / f"{stem}_{number:02d}{suffix}"
        if not candidate.exists():
            return candidate
        number += 1


def ensure_unique_folder(parent: Path, folder_name: str) -> Path:
    """Create and return a folder, numbering it if needed."""
    target = unique_path(Path(parent) / clean_name(folder_name))
    target.mkdir(parents=True, exist_ok=False)
    return target


def safe_copy_file(source: Path, destination: Path) -> Path:
    """Copy a file to destination, choosing a numbered name if needed."""
    destination = unique_path(Path(destination))
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    return destination


def list_audio_files(folder: Path) -> list[Path]:
    """Return supported audio files in a folder."""
    folder = Path(folder)
    if not folder.exists() or not folder.is_dir():
        return []

    return sorted(
        path for path in folder.iterdir()
        if path.is_file() and path.suffix.lower() in AUDIO_EXTENSIONS
    )


def categorize_audio_file(path: Path) -> str:
    """Guess a production category from a stem filename."""
    name = path.stem.lower()
    categories = {
        "Drums": ["drum", "kick", "snare", "tom", "cymbal", "oh", "room"],
        "Bass": ["bass", "sub"],
        "Guitars": ["gtr", "guitar", "rhythm", "lead", "riff"],
        "Vocals": ["vox", "vocal", "voice", "scream", "clean"],
        "Synths": ["synth", "pad", "keys", "piano", "arp"],
        "FX": ["fx", "riser", "impact", "noise", "ambience", "ambient"],
        "References": ["ref", "reference"],
    }

    for category, hints in categories.items():
        if any(hint in name for hint in hints):
            return category
    return "Unknown"
