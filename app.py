"""Producer Toolkit: a simple local Streamlit utility for producers."""

from __future__ import annotations

import io
import math
import platform
import subprocess
import tempfile
import wave
import zipfile
from pathlib import Path

import numpy as np
import streamlit as st

from producer_toolkit.audio_tools import (
    audio_duration_seconds,
    command_exists,
    run_demucs,
    stem_manifest,
)
from producer_toolkit.checklists import mix_checklist_markdown
from producer_toolkit.file_utils import AUDIO_EXTENSIONS, clean_name
from producer_toolkit.riff_key_finder import (
    DROP_D_TUNING,
    NOTE_NAMES,
    SCALE_PATTERNS,
    STANDARD_TUNING,
    analyze_notes,
    guitar_positions_for_notes,
    playable_next_notes,
    scale_notes,
)


st.set_page_config(page_title="Producer Toolkit", page_icon="PT", layout="wide")

def add_riff_finder_styles() -> None:
    """Add small local styles for the riff finder visual maps."""
    st.markdown(
        """
<style>
.rkf-piano {
    display: grid;
    grid-template-columns: repeat(12, minmax(48px, 1fr));
    gap: 8px;
    margin: 12px 0 20px;
}
.rkf-key, .rkf-fret {
    border: 1px solid #3b3f46;
    background: #161a20;
    color: #f4f6f8;
    text-align: center;
    border-radius: 6px;
    font-weight: 700;
}
.rkf-key {
    min-height: 74px;
    padding: 26px 4px 6px;
}
.rkf-fretboard {
    overflow-x: auto;
    border: 1px solid #30363d;
    border-radius: 8px;
    padding: 10px;
    background: #101418;
}
.rkf-string {
    display: grid;
    grid-template-columns: 36px repeat(16, 44px);
    gap: 4px;
    margin-bottom: 4px;
    align-items: center;
}
.rkf-string-label {
    color: #d5d8dc;
    font-weight: 800;
}
.rkf-fret {
    height: 32px;
    line-height: 32px;
    font-size: 12px;
}
.rkf-muted {
    opacity: 0.35;
}
.rkf-played {
    background:
        radial-gradient(circle at center, rgba(244, 246, 248, 0.34) 0 10%, transparent 11%),
        conic-gradient(from 35deg, #15803d 0 18%, #7e22ce 18% 36%, #15803d 36% 54%, #7e22ce 54% 72%, #15803d 72% 86%, #7e22ce 86% 100%);
    border-color: #a855f7;
    color: white;
}
.rkf-next {
    background: #0891b2;
    border-color: #22d3ee;
    color: white;
}
.rkf-key-note {
    background: #c2410c;
    border-color: #fb923c;
    color: white;
}
.rkf-root {
    background: #15803d;
    border-color: #22c55e;
    color: white;
}
.rkf-fret-numbers {
    display: grid;
    grid-template-columns: 36px repeat(16, 44px);
    gap: 4px;
    color: #aeb6c2;
    font-size: 12px;
    margin-bottom: 6px;
}
</style>
""",
        unsafe_allow_html=True,
    )


def show_tool_status() -> None:
    """Show whether required command-line tools are installed."""
    demucs_ok = command_exists("demucs")
    ffmpeg_ok = command_exists("ffmpeg")

    col1, col2 = st.columns(2)
    col1.metric("Demucs", "Ready" if demucs_ok else "Missing")
    col2.metric("ffmpeg", "Ready" if ffmpeg_ok else "Missing")

    if not demucs_ok:
        st.warning("Stem splitting needs Demucs installed. The README has setup steps.")
    if not ffmpeg_ok:
        st.warning(
            "ffmpeg is needed for stem splitting and for analyzing MP3, AIFF, AIF, "
            "and FLAC files. WAV analysis may still work without it."
        )


def folder_input(label: str, default: str = "") -> Path | None:
    """Use a text path input because Streamlit does not have a native folder picker."""
    value = st.text_input(label, value=default, placeholder="/Users/you/Music/Exports")
    if not value:
        return None
    return Path(value).expanduser()


def default_export_folder() -> str:
    """Return a sensible export folder for local macOS or hosted Streamlit."""
    if platform.system() == "Darwin":
        return str(Path.home() / "Music" / "Producer Toolkit Exports")
    return str(Path(tempfile.gettempdir()) / "producer-toolkit-exports")


def is_hosted_app() -> bool:
    """Treat non-macOS environments as hosted for this macOS-focused app."""
    return platform.system() != "Darwin"


def open_folder_button(folder: Path) -> None:
    """Open a folder in Finder when the app is running locally on macOS."""
    if platform.system() != "Darwin":
        return
    if st.button("Open Output Folder"):
        subprocess.run(["open", str(folder)], check=False)


def zip_folder(folder: Path) -> bytes:
    """Return a ZIP archive of a folder for browser download."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
        for file_path in sorted(folder.rglob("*")):
            if file_path.is_file():
                zip_file.write(file_path, file_path.relative_to(folder))
    return buffer.getvalue()


def format_duration(seconds: float | None) -> str:
    """Format an optional duration as minutes and seconds."""
    if seconds is None:
        return "Unknown"
    minutes, remaining_seconds = divmod(seconds, 60)
    return f"{int(minutes)}:{remaining_seconds:04.1f}"


def format_megabytes(size_bytes: int) -> str:
    """Format bytes for a simple stem completion report."""
    return f"{size_bytes / (1024 * 1024):.1f} MB"


def save_uploaded_audio(uploaded_file, temp_dir: str) -> Path:
    """Save an uploaded Streamlit file to a temporary local path."""
    input_path = Path(temp_dir) / uploaded_file.name
    input_path.write_bytes(uploaded_file.getbuffer())
    return input_path


def current_riff_notes() -> list[int]:
    """Return the current riff note pitch classes from session state."""
    return [int(note) for note in st.session_state.get("riff_notes", [])]


def parse_manual_notes(value: str) -> list[int]:
    """Parse comma or space separated note names."""
    from producer_toolkit.riff_key_finder import note_to_pitch_class

    notes: list[int] = []
    for raw_note in value.replace(",", " ").split():
        notes.append(note_to_pitch_class(raw_note))
    return notes


def parse_tab_number_rows(row_values: dict[int, str], tuning: list[str]) -> list[int]:
    """Parse number-only guitar tab rows into pitch classes."""
    from producer_toolkit.riff_key_finder import tuning_to_midi

    open_midis = tuning_to_midi(tuning)
    notes: list[int] = []
    for string_index in reversed(range(6)):
        value = row_values.get(string_index, "")
        number = ""
        for character in value:
            if character.isdigit():
                number += character
            elif number:
                notes.append((open_midis[string_index] + int(number)) % 12)
                number = ""
        if number:
            notes.append((open_midis[string_index] + int(number)) % 12)
    return notes


def parse_tuning_notes(value: str) -> list[str]:
    """Parse and validate six tuning notes."""
    from producer_toolkit.riff_key_finder import note_to_pitch_class

    notes = value.replace(",", " ").split()
    if len(notes) != 6:
        raise ValueError("Enter exactly six tuning notes, low to high.")
    for note in notes:
        note_to_pitch_class(note)
    return notes


def tuning_from_label(label: str, custom_tuning: list[str] | None = None) -> list[str]:
    """Resolve selected tuning label to note names low-to-high."""
    if label == "Drop D":
        return DROP_D_TUNING
    if label == "Custom" and custom_tuning:
        return custom_tuning
    if label == "Standard":
        return STANDARD_TUNING
    return STANDARD_TUNING


def render_piano(
    notes: list[int],
    next_notes: list[dict[str, object]],
    root: int | None,
    key_notes: set[int] | None = None,
) -> None:
    """Render a 12-note piano-style note map."""
    played = set(note % 12 for note in notes)
    suggested = set(int(note["pitch_class"]) for note in next_notes)
    key_notes = key_notes or set()
    cells = []
    for index, note_name in enumerate(NOTE_NAMES):
        classes = ["rkf-key"]
        if index in played:
            classes.append("rkf-played")
        elif root is not None and index == root:
            classes.append("rkf-root")
        elif index in suggested:
            classes.append("rkf-next")
        elif index in key_notes:
            classes.append("rkf-key-note")
        else:
            classes.append("rkf-muted")
        cells.append(f'<div class="{" ".join(classes)}">{note_name}</div>')
    st.markdown(f'<div class="rkf-piano">{"".join(cells)}</div>', unsafe_allow_html=True)


def render_fretboard(
    notes: list[int],
    next_notes: list[dict[str, object]],
    tuning: list[str],
    root: int | None,
    key_notes: set[int] | None = None,
) -> None:
    """Render played, root, and suggested notes on a guitar neck."""
    played_positions = guitar_positions_for_notes(notes, tuning)
    played = {(int(pos["string_index"]), int(pos["fret"])) for pos in played_positions}
    suggested = {(int(pos["string_index"]), int(pos["fret"])) for pos in next_notes}
    key_notes = key_notes or set()
    note_by_position = {
        (int(pos["string_index"]), int(pos["fret"])): str(pos["note"])
        for pos in guitar_positions_for_notes(list(range(12)), tuning)
    }

    header = '<div class="rkf-fret-numbers"><div></div>' + "".join(f"<div>{fret}</div>" for fret in range(16)) + "</div>"
    rows = [header]
    for string_index in reversed(range(6)):
        label = "e" if string_index == 5 else ["E", "A", "D", "G", "B", "e"][string_index]
        cells = [f'<div class="rkf-string-label">{label}</div>']
        for fret in range(16):
            note_name = note_by_position[(string_index, fret)]
            pitch_class = NOTE_NAMES.index(note_name)
            classes = ["rkf-fret"]
            if (string_index, fret) in played:
                classes.append("rkf-played")
            elif root is not None and pitch_class == root:
                classes.append("rkf-root")
            elif (string_index, fret) in suggested:
                classes.append("rkf-next")
            elif pitch_class in key_notes:
                classes.append("rkf-key-note")
            else:
                classes.append("rkf-muted")
            cells.append(f'<div class="{" ".join(classes)}">{note_name}</div>')
        rows.append(f'<div class="rkf-string">{"".join(cells)}</div>')
    st.markdown(f'<div class="rkf-fretboard">{"".join(rows)}</div>', unsafe_allow_html=True)


def render_scale_fretboard(tuning: list[str], root: int, key_notes: set[int], start_fret: int, fret_count: int = 6) -> None:
    """Render a playable scale window on the guitar neck."""
    end_fret = start_fret + fret_count
    note_by_position = {
        (int(pos["string_index"]), int(pos["fret"])): str(pos["note"])
        for pos in guitar_positions_for_notes(list(range(12)), tuning, max_fret=end_fret)
    }
    header = '<div class="rkf-fret-numbers"><div></div>' + "".join(
        f"<div>{fret}</div>" for fret in range(start_fret, end_fret + 1)
    ) + "</div>"
    rows = [header]
    string_labels = ["E", "A", "D", "G", "B", "e"]
    for string_index in reversed(range(6)):
        cells = [f'<div class="rkf-string-label">{string_labels[string_index]}</div>']
        for fret in range(start_fret, end_fret + 1):
            note_name = note_by_position[(string_index, fret)]
            pitch_class = NOTE_NAMES.index(note_name)
            classes = ["rkf-fret"]
            if pitch_class == root:
                classes.append("rkf-root")
            elif pitch_class in key_notes:
                classes.append("rkf-key-note")
            else:
                classes.append("rkf-muted")
            cells.append(f'<div class="{" ".join(classes)}">{note_name}</div>')
        rows.append(f'<div class="rkf-string">{"".join(cells)}</div>')
    st.markdown(f'<div class="rkf-fretboard">{"".join(rows)}</div>', unsafe_allow_html=True)


def pitch_class_frequency(pitch_class: int, octave: int = 4) -> float:
    """Return a playable preview frequency for a pitch class."""
    midi_note = 12 * (octave + 1) + pitch_class
    return 440.0 * (2 ** ((midi_note - 69) / 12))


def make_note_audio(pitch_classes: list[int], seconds_per_note: float = 0.45, sample_rate: int = 22050) -> bytes:
    """Create a small WAV preview for one or more pitch classes."""
    chunks = []
    for pitch_class in pitch_classes:
        frequency = pitch_class_frequency(pitch_class)
        duration = np.linspace(0, seconds_per_note, int(sample_rate * seconds_per_note), endpoint=False)
        envelope = np.linspace(1.0, 0.25, duration.size)
        wave_data = 0.28 * np.sin(2 * math.pi * frequency * duration) * envelope
        chunks.append(wave_data)
        chunks.append(np.zeros(int(sample_rate * 0.04)))
    audio = np.concatenate(chunks) if chunks else np.zeros(sample_rate // 10)
    pcm = np.int16(np.clip(audio, -1.0, 1.0) * 32767)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(pcm.tobytes())
    return buffer.getvalue()


def page_stem_splitter() -> None:
    """Stem Splitter page."""
    st.title("Stem Splitter")
    st.write("Split a local audio file into stems using Demucs. Originals are left untouched.")
    show_tool_status()

    if is_hosted_app():
        st.info(
            "This deployed app runs on a remote Streamlit server. After splitting, "
            "use Download Stems as ZIP to save the files to your Mac."
        )

    uploaded_file = st.file_uploader(
        "Drop or choose an audio file",
        type=["mp3", "wav", "aiff", "aif", "flac"],
    )
    if is_hosted_app():
        output_folder = Path(default_export_folder())
    else:
        output_folder = folder_input(
            "Output folder",
            default_export_folder(),
        )
    mode = st.radio(
        "Separation mode",
        ["2 stems: vocals and instrumental", "4 stems: vocals, drums, bass, and other"],
    )

    if st.button("Split Stems", type="primary"):
        if uploaded_file is None:
            st.error("Choose an audio file first.")
            return
        if output_folder is None:
            st.error("Choose an output folder.")
            return
        if Path(uploaded_file.name).suffix.lower() not in AUDIO_EXTENSIONS:
            st.error("Please use MP3, WAV, AIFF, AIF, or FLAC.")
            return

        for state_key in (
            "stem_zip_data",
            "stem_zip_name",
            "stem_output_path",
            "stem_downloads",
            "stem_manifest",
            "stem_source_duration",
        ):
            st.session_state.pop(state_key, None)

        output_folder.mkdir(parents=True, exist_ok=True)
        song_name = clean_name(Path(uploaded_file.name).stem, "Split_Stems")

        with tempfile.TemporaryDirectory(prefix="producer_toolkit_upload_") as temp_dir:
            input_path = save_uploaded_audio(uploaded_file, temp_dir)

            with st.status("Splitting stems with Demucs. This can take a while...", expanded=True) as status:
                try:
                    status.write("Preparing local audio file...")
                    source_duration = audio_duration_seconds(input_path)
                    status.write("Running Demucs...")
                    result_folder = run_demucs(input_path, output_folder, song_name, mode)
                    manifest = stem_manifest(result_folder, mode)
                    stem_downloads = {
                        str(item["name"]): Path(item["path"]).read_bytes()
                        for item in manifest
                    }
                    st.session_state["stem_zip_data"] = zip_folder(result_folder)
                    st.session_state["stem_zip_name"] = f"{result_folder.name}.zip"
                    st.session_state["stem_output_path"] = str(result_folder)
                    st.session_state["stem_downloads"] = stem_downloads
                    st.session_state["stem_manifest"] = [
                        {
                            "name": item["name"],
                            "size_bytes": item["size_bytes"],
                            "duration_seconds": item["duration_seconds"],
                        }
                        for item in manifest
                    ]
                    st.session_state["stem_source_duration"] = source_duration
                    status.update(
                        label=f"Stem split complete: {len(manifest)} of {len(manifest)} stems ready.",
                        state="complete",
                    )
                except RuntimeError as error:
                    status.update(label="Stem split stopped.", state="error")
                    st.error(str(error))
                    st.info("Check the setup steps in README.md, then try again.")

    zip_data = st.session_state.get("stem_zip_data")
    zip_name = st.session_state.get("stem_zip_name")
    if zip_data and zip_name:
        manifest = st.session_state.get("stem_manifest", [])
        source_duration = st.session_state.get("stem_source_duration")
        st.success(f"Complete: {len(manifest)} of {len(manifest)} stems are ready.")

        if manifest:
            st.dataframe(
                [
                    {
                        "Stem": item["name"],
                        "Duration": format_duration(item["duration_seconds"]),
                        "Size": format_megabytes(int(item["size_bytes"])),
                        "Full song": (
                            "Yes"
                            if source_duration is None
                            or item["duration_seconds"] is None
                            or abs(float(item["duration_seconds"]) - float(source_duration)) < 1.0
                            else "Check"
                        ),
                    }
                    for item in manifest
                ],
                hide_index=True,
                use_container_width=True,
            )

        stem_downloads = st.session_state.get("stem_downloads", {})
        if stem_downloads:
            st.subheader("Download Individual Stems")
            columns = st.columns(len(stem_downloads))
            for column, (stem_name, stem_data) in zip(columns, stem_downloads.items()):
                column.download_button(
                    f"Download {stem_name}",
                    data=stem_data,
                    file_name=stem_name,
                    mime="audio/wav",
                    on_click="ignore",
                    use_container_width=True,
                )

        st.subheader("Download Everything")
        st.download_button(
            "Download Stems as ZIP",
            data=zip_data,
            file_name=str(zip_name),
            mime="application/zip",
            type="primary",
            on_click="ignore",
        )
        if is_hosted_app():
            st.caption("The ZIP will be saved by your browser, usually in your Mac Downloads folder.")
        else:
            output_path = Path(str(st.session_state.get("stem_output_path", "")))
            st.code(str(output_path))
            open_folder_button(output_path)


def page_riff_key_finder() -> None:
    """Riff key finder and next-note coach."""
    add_riff_finder_styles()
    st.title("Riff Key Finder")
    st.write("Enter a riff from piano notes, guitar tab, or a rough audio transcription, then see the key and playable next-note options.")

    if "riff_notes" not in st.session_state:
        st.session_state.riff_notes = []
    entry_tab, next_tab = st.tabs(["Enter Riff", "What's Next"])

    with entry_tab:
        st.subheader("Tuning")
        tuning_label = st.radio("Guitar tuning", ["Standard", "Drop D", "Custom"], horizontal=True)
        custom_tuning_notes: list[str] | None = None
        if tuning_label == "Custom":
            custom_tuning_value = st.text_input("Custom tuning notes, low to high", placeholder="D G C F A D")
            if custom_tuning_value:
                try:
                    custom_tuning_notes = parse_tuning_notes(custom_tuning_value)
                except ValueError as error:
                    st.error(str(error))
        tuning = tuning_from_label(tuning_label, custom_tuning_notes)
        st.caption(f"Active tuning, low to high: {' '.join(tuning)}")

        st.subheader("Piano Buttons")
        columns = st.columns(12)
        for index, note_name in enumerate(NOTE_NAMES):
            if columns[index].button(note_name, key=f"piano_{note_name}"):
                st.session_state.riff_notes.append(index)
                st.rerun()

        manual_notes = st.text_input("Or type notes", placeholder="A C D E G")
        col1, col2, col3 = st.columns([1, 1, 1])
        if col1.button("Add Typed Notes"):
            try:
                st.session_state.riff_notes.extend(parse_manual_notes(manual_notes))
                st.rerun()
            except ValueError as error:
                st.error(str(error))
        if col2.button("Undo Last Note"):
            if st.session_state.riff_notes:
                st.session_state.riff_notes.pop()
                st.rerun()
        if col3.button("Clear Riff"):
            st.session_state.riff_notes = []
            st.rerun()

        st.subheader("Guitar Tab Numbers")
        st.caption("Type only fret numbers. Spaces, commas, or dashes are fine.")
        tab_custom_tuning_notes: list[str] | None = None
        tab_custom_tuning_value = st.text_input(
            "Custom tab tuning notes, low to high",
            placeholder="D G C F A D",
        )
        if tab_custom_tuning_value:
            try:
                tab_custom_tuning_notes = parse_tuning_notes(tab_custom_tuning_value)
            except ValueError as error:
                st.error(str(error))
        tab_tuning_label = st.radio(
            "Guitar tab tuning",
            ["Standard (EADGBE)", "Drop D (DADGBE)", "Custom"],
            horizontal=True,
        )
        if tab_tuning_label == "Custom":
            tab_tuning = tab_custom_tuning_notes or STANDARD_TUNING
        elif tab_tuning_label.startswith("Drop D"):
            tab_tuning = DROP_D_TUNING
        else:
            tab_tuning = STANDARD_TUNING
        st.caption(f"Tab tuning, low to high: {' '.join(tab_tuning)}")
        tab_row_values: dict[int, str] = {}
        string_labels = [f"Low {tab_tuning[0]}", *tab_tuning[1:5], tab_tuning[5].lower()]
        for string_index in reversed(range(6)):
            tab_row_values[string_index] = st.text_input(
                string_labels[string_index],
                key=f"tab_number_row_{string_index}",
                placeholder="5 7 8",
            )
        if st.button("Add Tab Numbers"):
            if tab_tuning_label == "Custom" and tab_custom_tuning_notes is None:
                st.error("Enter a valid custom tab tuning first.")
            else:
                parsed_notes = parse_tab_number_rows(tab_row_values, tab_tuning)
                if parsed_notes:
                    st.session_state.riff_notes.extend(parsed_notes)
                    st.rerun()
                st.warning("Add at least one fret number first.")

        notes = current_riff_notes()
        st.write("Current riff notes:", " ".join(NOTE_NAMES[note] for note in notes) or "No notes yet.")
        result = analyze_notes(notes)
        if result["best"]:
            best = result["best"]
            st.success(f"Likely key: {best['key']} ({best['matches']} / {best['total']} notes match)")
            also_possible = [
                str(candidate["key"])
                for candidate in result["candidates"][1:]
                if candidate["matches"] == candidate["total"]
            ]
            if also_possible:
                st.info(f"Could also be: {', '.join(also_possible[:4])}")
            st.dataframe(result["candidates"], width="stretch", hide_index=True)

            scale_links = " | ".join(
                f'<a href="#scale-explorer">{candidate["key"]}</a>'
                for candidate in result["candidates"]
            )
            st.markdown(f"Scale links: {scale_links}", unsafe_allow_html=True)
            st.markdown('<h3 id="scale-explorer">Scale Explorer</h3>', unsafe_allow_html=True)

            candidate_labels = [str(candidate["key"]) for candidate in result["candidates"]]
            selected_scale_label = st.selectbox("Selected scale", candidate_labels)
            selected_candidate = next(
                candidate for candidate in result["candidates"]
                if str(candidate["key"]) == selected_scale_label
            )
            selected_root = int(selected_candidate["root"])
            selected_scale = str(selected_candidate["scale"])
            selected_key_notes = scale_notes(selected_root, selected_scale)
            ordered_scale_notes = [
                (selected_root + interval) % 12
                for interval in SCALE_PATTERNS[selected_scale]
            ]

            st.write("Notes:", " ".join(NOTE_NAMES[note] for note in ordered_scale_notes))
            st.audio(make_note_audio(ordered_scale_notes), format="audio/wav")

            preview_columns = st.columns(len(ordered_scale_notes))
            for column, note in zip(preview_columns, ordered_scale_notes):
                column.caption(NOTE_NAMES[note])
                column.audio(make_note_audio([note]), format="audio/wav")

            scale_start_fret = st.slider("Scale window start fret", min_value=0, max_value=10, value=3)
            render_scale_fretboard(tuning, selected_root, selected_key_notes, scale_start_fret)

    with next_tab:
        st.subheader("What's Next")
        st.caption(f"Using tuning: {' '.join(tuning)}")
        st.write("Select notes to build the chart.")
        chart_columns = st.columns(12)
        for index, note_name in enumerate(NOTE_NAMES):
            if chart_columns[index].button(note_name, key=f"next_note_{note_name}"):
                st.session_state.riff_notes.append(index)
                st.rerun()

        chart_col1, chart_col2 = st.columns([1, 1])
        if chart_col1.button("Undo Chart Note"):
            if st.session_state.riff_notes:
                st.session_state.riff_notes.pop()
                st.rerun()
        if chart_col2.button("Clear Chart Notes"):
            st.session_state.riff_notes = []
            st.rerun()

        notes = current_riff_notes()
        st.write("Selected notes:", " ".join(NOTE_NAMES[note] for note in notes) or "No notes yet.")
        result = analyze_notes(notes)
        if not result["best"]:
            st.info("Select notes above, then this page will show selected notes with a green/purple swirl, unselected root notes in green, playable next notes in cyan, and key notes in orange.")
        else:
            best = result["best"]
            root = int(best["root"])
            key_note_set = scale_notes(root, str(best["scale"]))
            radius = st.slider("Playable fret radius", min_value=3, max_value=6, value=6)
            suggestions = playable_next_notes(notes, result, tuning, radius=radius)
            st.metric("Likely Key", str(best["key"]))
            st.caption(
                "Selected notes have a green/purple swirl. Unselected root notes are green. Cyan notes are playable nearby options. "
                "Orange notes are in the detected key/scale."
            )

            render_piano(notes, suggestions, root, key_note_set)
            render_fretboard(notes, suggestions, tuning, root, key_note_set)

            suggestion_names = []
            seen = set()
            for suggestion in suggestions:
                note_name = str(suggestion["note"])
                if note_name not in seen:
                    suggestion_names.append(note_name)
                    seen.add(note_name)
            st.write("Try next:", ", ".join(suggestion_names[:8]))


def page_mix_checklist() -> None:
    """Mix Checklist Generator page."""
    st.title("Mix Checklist Generator")
    style = st.selectbox(
        "What kind of song are you working on?",
        ["Metal", "Rock", "Ambient", "Electronic", "Pop", "Hybrid"],
    )
    markdown = mix_checklist_markdown(style)
    st.download_button(
        "Download Markdown Checklist",
        markdown,
        file_name=f"{style}_Mix_Checklist.md",
    )
    st.markdown(markdown)


def page_settings_help() -> None:
    """Settings and help page."""
    st.title("Settings / Help")
    st.write("Producer Toolkit can run locally on your Mac or as a Streamlit app.")
    show_tool_status()
    st.markdown(
        """
### Quick Start
1. Install Homebrew.
2. Install ffmpeg with Homebrew.
3. Create a Python virtual environment.
4. Install the requirements.
5. Run `streamlit run app.py`.

Full details are in `README.md`.

### Streamlit Deployment
This project includes `packages.txt` for ffmpeg and `.streamlit/config.toml`
for hosted Streamlit settings. On a hosted app, use the ZIP download button
after splitting stems because server folders are not directly visible.
"""
    )


PAGES = {
    "Stem Splitter": page_stem_splitter,
    "Riff Key Finder": page_riff_key_finder,
    "Mix Checklist Generator": page_mix_checklist,
    "Settings / Help": page_settings_help,
}


st.sidebar.title("Producer Toolkit")
selected_page = st.sidebar.radio("Pages", list(PAGES.keys()))
PAGES[selected_page]()
