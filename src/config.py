"""Shared paths and constants. Reuses tooling already on this machine."""
import os

AI_MAC = os.path.expanduser("~/Desktop/AI_MAC")
PROJECT = os.path.expanduser("~/Desktop/AI_MAC/Projects/score-emotion-player")

# SoundFonts. GeneralUser GS (S. Christian Collins, freely licensed) is the default
# — richer, multi-velocity samples, much less mechanical than the tiny FluidR3 GM.
_SF_DIR = os.path.join(AI_MAC, "tools/audio/soundfonts")
SOUNDFONTS = {
    "generaluser": os.path.join(_SF_DIR, "GeneralUser-GS.sf2"),
    "fluidr3": os.path.join(_SF_DIR, "FluidR3_GM.sf2"),
    # Salamander Grand (Yamaha C5, 16 velocity layers, CC-BY 3.0 — A. Holm).
    # Piano-only, ~1.3GB; the most realistic piano timbre available here.
    "salamander": os.path.join(
        _SF_DIR, "SalamanderGrandPiano-SF2-V3+20200602",
        "SalamanderGrandPiano-V3+20200602.sf2"),
}
SOUNDFONT = SOUNDFONTS["generaluser"] if os.path.exists(SOUNDFONTS["generaluser"]) \
    else SOUNDFONTS["fluidr3"]
FFMPEG = os.path.join(AI_MAC, "tools/ffmpeg/ffmpeg")

# Audiveris 5.6.0 (Java 21) batch launcher, built locally via gradlew installDist.
AUDIVERIS = os.path.join(AI_MAC, "tools/audiveris/app/build/install/app/bin/Audiveris")

# sfizz (offline SFZ renderer, built from source) + Sonatina Symphonic Orchestra (CC0).
SFIZZ_BIN = os.path.join(AI_MAC, "tools/sfizz-1.2.3/build/library/bin/sfizz_render")
SSO_DIR = os.path.join(AI_MAC, "tools/audio/sso/Sonatina Symphonic Orchestra")

OUT_DIR = os.path.join(PROJECT, "out")
SAMPLES_DIR = os.path.join(PROJECT, "samples")
PRESETS = os.path.join(PROJECT, "presets", "emotions.yaml")

SAMPLE_RATE = 44100
# General MIDI program 0 = Acoustic Grand Piano (piano-first scope).
PIANO_PROGRAM = 0
# Instrument definitions (GM program, engine, SFZ, pan, ...) live in the single
# registry: src/instruments.py. config holds only paths + render constants.
