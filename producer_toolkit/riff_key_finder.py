"""Music theory, fretboard, and rough riff transcription helpers."""

from __future__ import annotations

import math
from collections import Counter
from pathlib import Path

import numpy as np

from .key_tempo import load_audio_for_analysis


NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
NOTE_ALIASES = {
    "DB": "C#",
    "EB": "D#",
    "GB": "F#",
    "AB": "G#",
    "BB": "A#",
}
STANDARD_TUNING = ["E", "A", "D", "G", "B", "E"]
DROP_D_TUNING = ["D", "A", "D", "G", "B", "E"]
STRING_LABELS_LOW_TO_HIGH = ["E", "A", "D", "G", "B", "e"]
TAB_TUNING_PROFILES = {
    "6-string Standard": {
        "notes": ["E", "A", "D", "G", "B", "E"],
        "labels": ["E", "A", "D", "G", "B", "e"],
        "open_midis": [40, 45, 50, 55, 59, 64],
    },
    "6-string Drop D": {
        "notes": ["D", "A", "D", "G", "B", "E"],
        "labels": ["D", "A", "D", "G", "B", "e"],
        "open_midis": [38, 45, 50, 55, 59, 64],
    },
    "7-string Standard": {
        "notes": ["B", "E", "A", "D", "G", "B", "E"],
        "labels": ["B", "E", "A", "D", "G", "B", "e"],
        "open_midis": [35, 40, 45, 50, 55, 59, 64],
    },
}

SCALE_PATTERNS = {
    "major": [0, 2, 4, 5, 7, 9, 11],
    "natural minor": [0, 2, 3, 5, 7, 8, 10],
    "harmonic minor": [0, 2, 3, 5, 7, 8, 11],
    "minor pentatonic": [0, 3, 5, 7, 10],
    "major pentatonic": [0, 2, 4, 7, 9],
    "blues": [0, 3, 5, 6, 7, 10],
    "dorian": [0, 2, 3, 5, 7, 9, 10],
    "phrygian": [0, 1, 3, 5, 7, 8, 10],
    "mixolydian": [0, 2, 4, 5, 7, 9, 10],
}
CHORD_TONE_INTERVALS = {0, 3, 4, 7, 10, 11}


def note_to_pitch_class(note: str) -> int:
    """Convert note text such as C#, Db, or A to a pitch class."""
    cleaned = note.strip().upper().replace("♯", "#").replace("♭", "B")
    cleaned = NOTE_ALIASES.get(cleaned, cleaned)
    if cleaned not in NOTE_NAMES:
        raise ValueError(f"{note!r} is not a supported note name.")
    return NOTE_NAMES.index(cleaned)


def pitch_class_to_note(pitch_class: int) -> str:
    """Return a sharp-based note name for a pitch class."""
    return NOTE_NAMES[pitch_class % 12]


def midi_to_note_name(midi_note: int) -> str:
    """Return note name with octave for display."""
    octave = midi_note // 12 - 1
    return f"{pitch_class_to_note(midi_note)}{octave}"


def tuning_to_midi(tuning: list[str]) -> list[int]:
    """Convert low-to-high guitar tuning names to MIDI note numbers."""
    base_octaves = [2, 2, 3, 3, 3, 4]
    if len(tuning) != 6:
        raise ValueError("A guitar tuning must have exactly six notes.")
    return [12 * (octave + 1) + note_to_pitch_class(note) for note, octave in zip(tuning, base_octaves)]


def scale_notes(root: int, scale_name: str) -> set[int]:
    """Return pitch classes in a scale."""
    return {(root + interval) % 12 for interval in SCALE_PATTERNS[scale_name]}


def analyze_notes(notes: list[int]) -> dict[str, object]:
    """Find likely keys and scales from entered pitch classes."""
    pitch_classes = [note % 12 for note in notes]
    unique_notes = set(pitch_classes)
    if not unique_notes:
        return {"best": None, "candidates": [], "entered_notes": []}

    note_counts = Counter(pitch_classes)
    candidates: list[dict[str, object]] = []
    for root in range(12):
        for scale_name in SCALE_PATTERNS:
            scale = scale_notes(root, scale_name)
            matched = unique_notes & scale
            missed = unique_notes - scale
            root_weight = note_counts[root] * 0.12
            score = (len(matched) / len(unique_notes)) + root_weight - (len(missed) * 0.1)
            candidates.append(
                {
                    "key": f"{pitch_class_to_note(root)} {scale_name}",
                    "root": root,
                    "scale": scale_name,
                    "score": round(score, 3),
                    "matches": len(matched),
                    "total": len(unique_notes),
                    "outside_notes": [pitch_class_to_note(note) for note in sorted(missed)],
                }
            )

    candidates.sort(key=lambda item: (item["score"], item["matches"]), reverse=True)
    return {
        "best": candidates[0],
        "candidates": candidates[:6],
        "entered_notes": [pitch_class_to_note(note) for note in sorted(unique_notes)],
    }


def fretboard_positions(tuning: list[str], max_fret: int = 15) -> list[dict[str, object]]:
    """Return all note positions for a six-string guitar."""
    open_midis = tuning_to_midi(tuning)
    positions: list[dict[str, object]] = []
    for string_index, open_midi in enumerate(open_midis):
        for fret in range(max_fret + 1):
            midi_note = open_midi + fret
            positions.append(
                {
                    "string_index": string_index,
                    "string_label": STRING_LABELS_LOW_TO_HIGH[string_index],
                    "fret": fret,
                    "midi": midi_note,
                    "pitch_class": midi_note % 12,
                    "note": pitch_class_to_note(midi_note),
                }
            )
    return positions


def playable_next_notes(
    notes: list[int],
    key_result: dict[str, object],
    tuning: list[str],
    radius: int = 6,
    max_fret: int = 15,
) -> list[dict[str, object]]:
    """Suggest next guitar positions near the most recent played note."""
    best = key_result.get("best")
    if not best:
        return []

    root = int(best["root"])
    scale_name = str(best["scale"])
    allowed_notes = scale_notes(root, scale_name)
    played = set(note % 12 for note in notes)
    positions = fretboard_positions(tuning, max_fret)
    played_positions = [pos for pos in positions if pos["pitch_class"] in played]

    if played_positions:
        center_fret = int(round(sum(int(pos["fret"]) for pos in played_positions) / len(played_positions)))
    else:
        center_fret = 5

    low_fret = max(0, center_fret - radius)
    high_fret = min(max_fret, center_fret + radius)
    suggestions = [
        pos for pos in positions
        if low_fret <= int(pos["fret"]) <= high_fret and pos["pitch_class"] in allowed_notes
    ]

    def sort_key(position: dict[str, object]) -> tuple[int, int, int]:
        interval = (int(position["pitch_class"]) - root) % 12
        chord_priority = 0 if interval in CHORD_TONE_INTERVALS else 1
        fret_distance = abs(int(position["fret"]) - center_fret)
        string_penalty = abs(int(position["string_index"]) - 2)
        return chord_priority, fret_distance, string_penalty

    suggestions.sort(key=sort_key)
    return suggestions[:28]


def guitar_positions_for_notes(notes: list[int], tuning: list[str], max_fret: int = 15) -> list[dict[str, object]]:
    """Find fretboard positions that match played pitch classes."""
    played = set(note % 12 for note in notes)
    return [pos for pos in fretboard_positions(tuning, max_fret) if pos["pitch_class"] in played]


def estimate_dominant_midi_notes(source: Path, work_folder: Path, max_seconds: int = 45) -> list[int]:
    """Estimate a monophonic melody line as MIDI notes from an audio file."""
    audio, sample_rate = load_audio_for_analysis(source, work_folder, sample_rate=16000)
    audio = audio[: sample_rate * max_seconds]
    if audio.size < sample_rate // 2:
        return []

    frame_size = 2048
    hop = 1024
    min_frequency = 70
    max_frequency = 1000
    min_lag = int(sample_rate / max_frequency)
    max_lag = int(sample_rate / min_frequency)
    window = np.hanning(frame_size)
    midi_notes: list[int] = []

    for start in range(0, audio.size - frame_size, hop):
        frame = audio[start : start + frame_size]
        if float(np.sqrt(np.mean(frame ** 2))) < 0.015:
            continue

        frame = (frame - np.mean(frame)) * window
        autocorr = np.correlate(frame, frame, mode="full")[frame_size - 1 :]
        if autocorr[0] <= 1e-9:
            continue

        search = autocorr[min_lag:max_lag]
        if search.size == 0:
            continue
        lag = int(np.argmax(search) + min_lag)
        confidence = autocorr[lag] / (autocorr[0] + 1e-9)
        if confidence < 0.25:
            continue

        frequency = sample_rate / lag
        midi = int(round(69 + 12 * math.log2(frequency / 440.0)))
        if 40 <= midi <= 84:
            midi_notes.append(midi)

    if not midi_notes:
        return []

    compressed: list[int] = []
    for midi in midi_notes:
        if not compressed or midi != compressed[-1]:
            compressed.append(midi)
    return compressed[:64]


def estimate_timed_midi_events(
    source: Path,
    work_folder: Path,
    max_seconds: int = 480,
    sensitivity: float = 0.22,
) -> list[dict[str, float | int]]:
    """Estimate timed guitar-range pitch events for a longer song tab draft."""
    audio, sample_rate = load_audio_for_analysis(source, work_folder, sample_rate=16000)
    audio = audio[: sample_rate * max_seconds]
    if audio.size < sample_rate // 2:
        return []

    frame_size = 4096
    hop = 2048
    min_frequency = 58
    max_frequency = 1175
    freqs = np.fft.rfftfreq(frame_size, 1 / sample_rate)
    guitar_bins = np.where((freqs >= min_frequency) & (freqs <= max_frequency))[0]
    window = np.hanning(frame_size)
    raw_events: list[dict[str, float | int]] = []

    for start in range(0, audio.size - frame_size, hop):
        frame = audio[start : start + frame_size]
        energy = float(np.sqrt(np.mean(frame ** 2)))
        if energy < 0.012:
            continue

        frame = (frame - np.mean(frame)) * window
        spectrum = np.abs(np.fft.rfft(frame))
        guitar_spectrum = spectrum[guitar_bins]
        if guitar_spectrum.size == 0 or float(np.max(guitar_spectrum)) <= 0:
            continue

        # Favor guitar fundamentals over bass/sub energy and very bright synth/vocal peaks.
        bin_order = np.argsort(guitar_spectrum)[-8:]
        chroma_scores: dict[int, float] = {}
        for local_bin in bin_order:
            bin_index = int(guitar_bins[int(local_bin)])
            frequency = freqs[bin_index]
            if frequency <= 0:
                continue
            midi = int(round(69 + 12 * math.log2(frequency / 440.0)))
            if 35 <= midi <= 84:
                band_weight = 1.0
                if midi < 40:
                    band_weight = 0.45
                elif midi > 76:
                    band_weight = 0.65
                chroma_scores[midi] = chroma_scores.get(midi, 0.0) + float(spectrum[bin_index]) * band_weight

        if not chroma_scores:
            continue

        midi, midi_score = max(chroma_scores.items(), key=lambda item: item[1])
        confidence = float(midi_score / (np.sum(guitar_spectrum) + 1e-9))
        if confidence < sensitivity * 0.08:
            continue
        if 35 <= midi <= 84:
            time = start / sample_rate
            raw_events.append(
                {
                    "start": round(time, 3),
                    "end": round(time + frame_size / sample_rate, 3),
                    "midi": midi,
                    "confidence": round(float(np.clip(confidence * 8, 0.0, 1.0)), 3),
                    "energy": round(energy, 4),
                }
            )

    if not raw_events:
        return []

    merged: list[dict[str, float | int]] = []
    for event in raw_events:
        if (
            merged
            and int(event["midi"]) == int(merged[-1]["midi"])
            and float(event["start"]) - float(merged[-1]["end"]) <= 0.18
        ):
            merged[-1]["end"] = event["end"]
            merged[-1]["confidence"] = round(
                max(float(merged[-1]["confidence"]), float(event["confidence"])), 3
            )
            merged[-1]["energy"] = round(max(float(merged[-1]["energy"]), float(event["energy"])), 4)
        else:
            merged.append(dict(event))

    return merged[:1800]


def estimate_guitar_chords(
    source: Path,
    work_folder: Path,
    max_seconds: int = 480,
    segment_seconds: float = 3.0,
) -> list[dict[str, object]]:
    """Estimate guitar-focused chord changes from midrange harmonic content."""
    audio, sample_rate = load_audio_for_analysis(source, work_folder, sample_rate=16000)
    audio = audio[: sample_rate * max_seconds]
    segment_size = int(sample_rate * segment_seconds)
    if audio.size < segment_size:
        return []

    chord_patterns = {
        "": [0, 4, 7],
        "m": [0, 3, 7],
        "5": [0, 7],
        "sus2": [0, 2, 7],
        "sus4": [0, 5, 7],
    }
    freqs = np.fft.rfftfreq(segment_size, 1 / sample_rate)
    guitar_bins = np.where((freqs >= 82) & (freqs <= 1600))[0]
    window = np.hanning(segment_size)
    raw_chords: list[dict[str, object]] = []

    for start in range(0, audio.size - segment_size, segment_size):
        segment = audio[start : start + segment_size]
        if float(np.sqrt(np.mean(segment ** 2))) < 0.01:
            continue
        spectrum = np.abs(np.fft.rfft(segment * window))
        chroma = np.zeros(12, dtype=np.float64)
        for bin_index in guitar_bins:
            frequency = freqs[bin_index]
            if frequency <= 0:
                continue
            midi_note = int(round(69 + 12 * math.log2(frequency / 440.0)))
            chroma[midi_note % 12] += spectrum[bin_index]
        if chroma.sum() <= 0:
            continue

        chroma = chroma / (np.max(chroma) + 1e-9)
        candidates: list[tuple[float, str, int]] = []
        for root in range(12):
            for suffix, intervals in chord_patterns.items():
                chord_tones = [(root + interval) % 12 for interval in intervals]
                tone_score = float(np.mean(chroma[chord_tones]))
                outside_notes = [note for note in range(12) if note not in chord_tones]
                noise_penalty = float(np.mean(chroma[outside_notes])) * 0.35
                candidates.append((tone_score - noise_penalty, f"{pitch_class_to_note(root)}{suffix}", root))

        candidates.sort(reverse=True)
        score, chord_name, root = candidates[0]
        if score < 0.18:
            continue
        raw_chords.append(
            {
                "start": round(start / sample_rate, 2),
                "end": round((start + segment_size) / sample_rate, 2),
                "chord": chord_name,
                "root": root,
                "confidence": round(float(np.clip(score, 0.0, 1.0)), 2),
            }
        )

    merged: list[dict[str, object]] = []
    for chord in raw_chords:
        if merged and chord["chord"] == merged[-1]["chord"]:
            merged[-1]["end"] = chord["end"]
            merged[-1]["confidence"] = max(float(merged[-1]["confidence"]), float(chord["confidence"]))
        else:
            merged.append(dict(chord))
    return merged[:160]


def summarize_main_riffs(
    events: list[dict[str, float | int]],
    profile: dict[str, object],
    phrase_length: int = 8,
) -> list[dict[str, object]]:
    """Find repeated guitar-like pitch/fret shapes as main riff candidates."""
    if len(events) < phrase_length:
        return []

    phrases: dict[tuple[int, ...], dict[str, object]] = {}
    for start_index in range(0, len(events) - phrase_length + 1, max(1, phrase_length // 2)):
        chunk = events[start_index : start_index + phrase_length]
        midi_notes = [int(event["midi"]) for event in chunk]
        base = midi_notes[0]
        contour = tuple(note - base for note in midi_notes)
        if max(abs(value) for value in contour) > 24:
            continue
        entry = phrases.setdefault(
            contour,
            {
                "count": 0,
                "first_start": float(chunk[0]["start"]),
                "notes": midi_notes,
            },
        )
        entry["count"] = int(entry["count"]) + 1

    ranked = sorted(phrases.values(), key=lambda item: (int(item["count"]), -float(item["first_start"])), reverse=True)
    summaries: list[dict[str, object]] = []
    for item in ranked[:4]:
        previous: tuple[int, int] | None = None
        tokens = []
        for midi_note in item["notes"]:
            position = choose_profile_position(int(midi_note), profile, previous)
            if position is None:
                continue
            tokens.append(f"{profile['labels'][position[0]]}{position[1]}")
            previous = position
        minutes, seconds = divmod(int(float(item["first_start"])), 60)
        summaries.append(
            {
                "time": f"{minutes:02d}:{seconds:02d}",
                "repeats": int(item["count"]),
                "shape": " ".join(tokens),
            }
        )
    return summaries


def choose_profile_position(
    midi_note: int,
    profile: dict[str, object],
    previous: tuple[int, int] | None,
) -> tuple[int, int] | None:
    """Choose a playable position for a MIDI note in a 6- or 7-string profile."""
    open_midis = [int(value) for value in profile["open_midis"]]
    candidates: list[tuple[int, int]] = []
    for string_index, open_midi in enumerate(open_midis):
        fret = midi_note - open_midi
        if 0 <= fret <= 24:
            candidates.append((string_index, fret))
    if not candidates:
        return None

    if previous is None:
        return min(candidates, key=lambda item: (abs(item[1] - 5), item[0]))

    previous_string, previous_fret = previous
    return min(
        candidates,
        key=lambda item: (
            abs(item[1] - previous_fret),
            abs(item[0] - previous_string),
            item[1] > 17,
            item[1],
        ),
    )


def infer_tab_profile(events: list[dict[str, float | int]]) -> tuple[str, dict[str, object], float]:
    """Choose the most plausible 6- or 7-string tuning profile for detected events."""
    if not events:
        return "6-string Standard", TAB_TUNING_PROFILES["6-string Standard"], 0.0

    best_name = "6-string Standard"
    best_profile = TAB_TUNING_PROFILES[best_name]
    best_score = -999.0
    for name, profile in TAB_TUNING_PROFILES.items():
        previous: tuple[int, int] | None = None
        playable = 0
        fret_total = 0
        jump_total = 0
        for event in events:
            position = choose_profile_position(int(event["midi"]), profile, previous)
            if position is None:
                continue
            playable += 1
            fret_total += position[1]
            if previous is not None:
                jump_total += abs(position[1] - previous[1]) + abs(position[0] - previous[0])
            previous = position

        if playable == 0:
            continue
        coverage = playable / len(events)
        average_fret = fret_total / playable
        average_jump = jump_total / max(playable - 1, 1)
        score = (coverage * 100) - (average_fret * 0.7) - (average_jump * 1.1)
        if min(int(event["midi"]) for event in events) < 38 and "7-string" in name:
            score += 8
        if score > best_score:
            best_name = name
            best_profile = profile
            best_score = score

    confidence = float(np.clip((best_score + 20) / 100, 0.0, 1.0))
    return best_name, best_profile, round(confidence, 2)


def _technique_marker(
    previous_event: dict[str, float | int] | None,
    event: dict[str, float | int],
    previous_position: tuple[int, int] | None,
    position: tuple[int, int],
) -> str:
    """Guess a tab technique marker from motion and timing."""
    if previous_event is None or previous_position is None:
        return ""

    semitone_delta = int(event["midi"]) - int(previous_event["midi"])
    gap = float(event["start"]) - float(previous_event["end"])
    same_string = position[0] == previous_position[0]
    fret_delta = position[1] - previous_position[1]

    if position[1] >= 12 and abs(position[0] - previous_position[0]) >= 2 and gap < 0.25:
        return "t"
    if same_string and 1 <= fret_delta <= 4 and gap < 0.18:
        return "h"
    if same_string and -4 <= fret_delta <= -1 and gap < 0.18:
        return "p"
    if same_string and abs(fret_delta) >= 3:
        return "/" if fret_delta > 0 else "\\"
    if same_string and semitone_delta in {1, 2} and gap < 0.3:
        return "b"
    return ""


def format_professional_tab(
    events: list[dict[str, float | int]],
    profile: dict[str, object],
    chords: list[dict[str, object]] | None = None,
    main_riffs: list[dict[str, object]] | None = None,
    section_seconds: int = 30,
    events_per_line: int = 28,
) -> str:
    """Render timed pitch events as a sectioned, professional-looking tab draft."""
    if not events:
        return "No stable guitar line was detected."

    labels = [str(label) for label in profile["labels"]]
    open_notes = [str(note) for note in profile["notes"]]
    lines: list[str] = [
        "Professional Tab Draft",
        f"Tuning: {' '.join(open_notes)}",
        "Legend: h hammer-on | p pull-off | / slide up | \\ slide down | b bend | t tap | PM palm mute candidate",
        "Focus: guitar-range riffs and chord movement. Bass/sub and synth-range material are de-emphasized.",
        "Note: This is a learning draft from a full mix. Check dense chords, doubled guitars, and fast details by ear.",
        "",
    ]
    if chords:
        lines.append("Chord Map")
        for chord in chords[:32]:
            start_minutes, start_seconds = divmod(int(float(chord["start"])), 60)
            end_minutes, end_seconds = divmod(int(float(chord["end"])), 60)
            lines.append(
                f"{start_minutes:02d}:{start_seconds:02d}-{end_minutes:02d}:{end_seconds:02d}  "
                f"{chord['chord']}  conf {chord['confidence']}"
            )
        lines.append("")

    if main_riffs:
        lines.append("Main Riff Candidates")
        for index, riff in enumerate(main_riffs, start=1):
            lines.append(f"{index}. {riff['time']}  repeats {riff['repeats']}  {riff['shape']}")
        lines.append("")

    event_index = 0
    previous_event: dict[str, float | int] | None = None
    previous_position: tuple[int, int] | None = None
    while event_index < len(events):
        section_start = int(float(events[event_index]["start"]) // section_seconds * section_seconds)
        section_events = [
            event for event in events[event_index:]
            if section_start <= float(event["start"]) < section_start + section_seconds
        ]
        if not section_events:
            event_index += 1
            continue

        minutes, seconds = divmod(section_start, 60)
        lines.append(f"[Section {minutes:02d}:{seconds:02d}]")

        chunk_start = 0
        while chunk_start < len(section_events):
            chunk = section_events[chunk_start : chunk_start + events_per_line]
            slots: list[list[str]] = []
            for local_index, event in enumerate(chunk):
                position = choose_profile_position(int(event["midi"]), profile, previous_position)
                width = 4
                column = ["-" * width for _ in labels]
                if position is not None:
                    marker = _technique_marker(previous_event, event, previous_position, position)
                    token = f"{marker}{position[1]}"
                    duration = float(event["end"]) - float(event["start"])
                    if duration < 0.12 and not marker:
                        token = f"{position[1]}x"
                    if local_index % 8 == 0 and local_index != 0:
                        token = "|" + token
                    column[position[0]] = token.ljust(width, "-")[:width]
                    previous_position = position
                slots.append(column)
                previous_event = event

            for string_index in reversed(range(len(labels))):
                label = labels[string_index].rjust(2)
                body = "".join(slot[string_index] for slot in slots)
                lines.append(f"{label}|{body}|")

            dense_low_notes = sum(
                1 for event in chunk
                if int(event["midi"]) <= int(profile["open_midis"][1]) + 2
                and float(event["end"]) - float(event["start"]) < 0.18
            )
            if dense_low_notes >= max(4, len(chunk) // 3):
                lines.append("PM " + "-" * min(80, len(chunk) * 4))
            lines.append("")
            chunk_start += events_per_line

        event_index += len(section_events)

    return "\n".join(lines).strip()


def transcribe_full_song_tab(
    source: Path,
    work_folder: Path,
    max_seconds: int = 480,
    tuning_choice: str = "Auto detect",
    sensitivity: float = 0.22,
) -> dict[str, object]:
    """Create a full-song guitar tab draft from a mixed audio file."""
    events = estimate_timed_midi_events(source, work_folder, max_seconds=max_seconds, sensitivity=sensitivity)
    if tuning_choice == "Auto detect":
        profile_name, profile, profile_confidence = infer_tab_profile(events)
    else:
        profile_name = tuning_choice
        profile = TAB_TUNING_PROFILES.get(profile_name, TAB_TUNING_PROFILES["6-string Standard"])
        profile_confidence = 1.0

    chords = estimate_guitar_chords(source, work_folder, max_seconds=max_seconds)
    main_riffs = summarize_main_riffs(events, profile)
    tab_text = format_professional_tab(events, profile, chords=chords, main_riffs=main_riffs)
    pitch_classes = [int(event["midi"]) % 12 for event in events]
    for chord in chords:
        pitch_classes.append(int(chord["root"]))
    return {
        "events": events,
        "chords": chords,
        "main_riffs": main_riffs,
        "pitch_classes": pitch_classes,
        "profile_name": profile_name,
        "profile_confidence": profile_confidence,
        "tab": tab_text,
        "event_count": len(events),
        "chord_count": len(chords),
        "riff_count": len(main_riffs),
    }


def choose_guitar_position(midi_note: int, tuning: list[str], previous: tuple[int, int] | None) -> tuple[int, int] | None:
    """Choose a playable string and fret for a MIDI note."""
    candidates: list[tuple[int, int]] = []
    for string_index, open_midi in enumerate(tuning_to_midi(tuning)):
        fret = midi_note - open_midi
        if 0 <= fret <= 18:
            candidates.append((string_index, fret))
    if not candidates:
        return None

    if previous is None:
        return min(candidates, key=lambda item: (abs(item[1] - 5), item[0]))

    previous_string, previous_fret = previous
    return min(candidates, key=lambda item: (abs(item[1] - previous_fret), abs(item[0] - previous_string), item[1]))


def notes_to_ascii_tab(midi_notes: list[int], tuning: list[str]) -> str:
    """Turn estimated MIDI notes into a simple six-line guitar tab."""
    slots: list[list[str]] = []
    previous: tuple[int, int] | None = None
    for midi_note in midi_notes:
        position = choose_guitar_position(midi_note, tuning, previous)
        if position is None:
            continue
        previous = position
        string_index, fret = position
        width = max(2, len(str(fret)) + 1)
        column = ["-" * width for _ in range(6)]
        column[string_index] = str(fret).ljust(width, "-")
        slots.append(column)

    if not slots:
        return ""

    lines = []
    for string_index in reversed(range(6)):
        label = STRING_LABELS_LOW_TO_HIGH[string_index]
        body = "".join(slot[string_index] for slot in slots)
        lines.append(f"{label}|{body}|")
    return "\n".join(lines)
