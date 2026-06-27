"""Render-engine interface: render one part's notes to a WAV, routing to the
right audio backend based on the instrument's declared engine.

This is the single dispatch point so callers (orchestra.py, and eventually
play.py) don't care whether an instrument is a sampled SSO instrument (sfizz) or
a SoundFont/GM instrument (FluidSynth). Adding a new engine = one branch here +
registry entries.

notes = [(t_sec, dur_sec, pitch, vel), ...]
"""
from __future__ import annotations

import instruments
from config import SOUNDFONT


def render_part_to_wav(notes, instrument_name: str, wav_path: str,
                       samplerate: int = 44100, reverb: bool = False) -> str:
    inst = instruments.REGISTRY.get(instrument_name)
    if inst is None:
        instrument_name = "strings"
        inst = instruments.REGISTRY[instrument_name]

    if inst.engine == "sfizz":
        import sfizz_path
        return sfizz_path.render_to_wav(notes, instrument_name, wav_path, samplerate)

    # FluidSynth / SoundFont path (e.g. piano). Per-part reverb off; the mix adds space.
    from synth import render_events_to_wav
    events = [{"t": t, "dur": d, "pitch": p, "vel": v, "chan": 0}
              for (t, d, p, v) in notes]
    render_events_to_wav(events, SOUNDFONT, wav_path, program=inst.gm_program,
                         sample_rate=samplerate, reverb=reverb)
    return wav_path
