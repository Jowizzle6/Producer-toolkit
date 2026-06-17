"""Markdown generators for project and mix checklists."""

from __future__ import annotations


COMMON_CHECKLIST = {
    "Session prep": [
        "Name tracks clearly and group related parts",
        "Color-code drums, bass, guitars, vocals, synths, FX, and references",
        "Check sample rate, bit depth, BPM, key, and tuning notes",
        "Place reference tracks on a muted/reference-safe channel",
    ],
    "Gain staging": [
        "Trim loud clips before plugins",
        "Leave headroom on every bus",
        "Check mix bus is not clipping",
    ],
    "Drums": [
        "Balance kick, snare, shells, cymbals, rooms, and parallel compression",
        "Check phase between close mics, overheads, and rooms",
        "Automate fills and transitions if they disappear",
    ],
    "Bass": [
        "Separate low-end weight from midrange growl or definition",
        "Check kick and bass relationship on small speakers",
        "Control uneven notes with automation or compression",
    ],
    "Guitars": [
        "High-pass only as much as needed",
        "Check double-tracked parts for width and phase",
        "Tame harsh upper mids without dulling the attack",
    ],
    "Vocals": [
        "Edit breaths and noise without making the performance feel unnatural",
        "Check intelligibility at low volume",
        "Use automation before relying only on compression",
    ],
    "Synths": [
        "Carve space around vocals, guitars, and cymbals",
        "Balance width against mono compatibility",
        "Automate filters, swells, and movement for arrangement impact",
    ],
    "FX and ambience": [
        "Set reverb and delay returns intentionally",
        "Check dark atmospheric layers do not mask the groove",
        "Automate throws, impacts, and transitions",
    ],
    "Automation": [
        "Ride lead elements through each section",
        "Lift choruses or heavy sections with subtle bus moves",
        "Mute unused noise before and after regions",
    ],
    "Reference tracks": [
        "Level-match references before comparing",
        "Compare low end, vocal level, snare weight, and brightness",
        "Take breaks before making final reference decisions",
    ],
    "Master bus": [
        "Check processing is helping rather than only making it louder",
        "Bypass master processing occasionally",
        "Leave export headroom if sending to mastering",
    ],
    "Export settings": [
        "Confirm sample rate and bit depth",
        "Export WAV for archive and MP3 only for quick sharing",
        "Name exports with version numbers",
    ],
    "Final listening checks": [
        "Listen quietly",
        "Listen in headphones",
        "Listen on small speakers or a car system",
        "Check intro, transitions, ending, and silence tails",
    ],
}


GENRE_EXTRAS = {
    "Metal": {
        "Drums": ["Check kick/snare consistency during blast beats and fast double-kick parts"],
        "Guitars": ["Keep palm mutes tight and centered without swallowing the bass"],
        "Vocals": ["Balance screams, cleans, doubles, and gang vocals"],
    },
    "Rock": {
        "Drums": ["Preserve natural punch and room energy"],
        "Guitars": ["Keep guitars wide but leave a strong center for vocal and snare"],
    },
    "Ambient": {
        "FX and ambience": ["Check long tails for mud and buildup"],
        "Automation": ["Use movement to keep sparse sections alive"],
    },
    "Electronic": {
        "Bass": ["Check sub level on meters and headphones"],
        "Synths": ["Make lead, pad, arp, and bass roles clear"],
        "Master bus": ["Check limiter behavior on kick and bass hits"],
    },
    "Pop": {
        "Vocals": ["Make the lead vocal feel finished before final bus decisions"],
        "Automation": ["Highlight hooks, ad libs, and section lifts"],
    },
    "Hybrid": {
        "Session prep": ["Mark acoustic, heavy, electronic, and atmospheric anchor tracks"],
        "Reference tracks": ["Use references for each side of the hybrid sound"],
    },
}


def mix_checklist_markdown(style: str = "Hybrid") -> str:
    """Build a Markdown checklist for the selected production style."""
    style = style if style in GENRE_EXTRAS else "Hybrid"
    lines = [f"# {style} Mix Checklist", ""]

    for section, items in COMMON_CHECKLIST.items():
        lines.append(f"## {section}")
        combined = list(items)
        combined.extend(GENRE_EXTRAS.get(style, {}).get(section, []))
        for item in combined:
            lines.append(f"- [ ] {item}")
        lines.append("")

    return "\n".join(lines).strip() + "\n"


def project_mix_checklist_markdown() -> str:
    """Default checklist for darker rock, metal, ambient, and electronic sessions."""
    return mix_checklist_markdown("Hybrid")


def revision_log_markdown() -> str:
    """Create a starter mix revision log."""
    return """# Revision Log

| Version | Date | Notes | What Changed |
| --- | --- | --- | --- |
| v1 |  | First rough mix |  |
| v2 |  |  |  |
| v3 |  |  |  |
"""
