"""Headless FluidSynth bootstrap + offline renderer.

This machine has no system fluidsynth and no sudo, but `pygame` ships a bundled
`libfluidsynth.so` (plus its mangled-soname dependencies) under its `pygame.libs`
directory. We make pyFluidSynth use that library *without* installing anything:

  1. Preload every shared object in `pygame.libs` with RTLD_GLOBAL. auditwheel
     mangles both the soname and the NEEDED references (e.g. libasound becomes
     `libasound-d80805e8.so.2.0.0`), so loading each file by full path registers
     that exact soname in the process and satisfies libfluidsynth's NEEDED list
     -- no LD_LIBRARY_PATH needed.
  2. Monkeypatch ctypes.util.find_library('fluidsynth') to return the bundled
     libfluidsynth, then import pyfluidsynth.

Offline rendering uses Synth.get_samples (no audio driver / soundcard needed),
so it works headless and on this no-AVX2 CPU.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import glob
import os
import wave

import numpy as np

_PGLIBS = os.path.expanduser(
    "~/.local/lib/python3.12/site-packages/pygame.libs"
)


def _bootstrap_fluidsynth():
    libfs = None
    sos = sorted(glob.glob(os.path.join(_PGLIBS, "*.so*")))
    if not sos:
        raise RuntimeError(
            f"No bundled shared objects found in {_PGLIBS}. "
            "Is pygame installed in the user site?"
        )
    # Preload everything; retry to absorb inter-dependency ordering.
    pending = list(sos)
    for _ in range(len(pending) + 1):
        still = []
        for so in pending:
            try:
                ctypes.CDLL(so, mode=ctypes.RTLD_GLOBAL)
            except OSError:
                still.append(so)
        pending = still
        if not pending:
            break
    for so in sos:
        if "libfluidsynth" in os.path.basename(so):
            libfs = so
            break
    if libfs is None:
        raise RuntimeError("libfluidsynth not found among pygame bundled libs.")

    _orig = ctypes.util.find_library

    def _patched(name):
        if name == "fluidsynth":
            return libfs
        return _orig(name)

    ctypes.util.find_library = _patched
    import fluidsynth  # noqa: E402  (import after patch on purpose)

    ctypes.util.find_library = _orig
    return fluidsynth


fluidsynth = _bootstrap_fluidsynth()

SAMPLE_RATE = 44100


def _apply_reverb(fs, room=0.65, damping=0.35, width=0.9, level=0.55):
    """Turn on FluidSynth's built-in reverb (hall ambience). This alone removes
    most of the 'dry/mechanical' feel — real instruments are heard in a room."""
    try:
        fs.set_reverb(roomsize=room, damping=damping, width=width, level=level)
    except (AttributeError, TypeError):
        for name, val in (("synth.reverb.active", 1),
                          ("synth.reverb.room-size", room),
                          ("synth.reverb.damping", damping),
                          ("synth.reverb.width", width),
                          ("synth.reverb.level", level)):
            try:
                fs.setting(name, val)
            except Exception:
                pass


def _string_cc_events(e, sample_rate, vib_depth=58):
    """Per-note expression for bowed strings: a CC11 bow swell (soft attack ->
    fuller -> slight release) and CC1 vibrato that is delayed then develops on
    held notes (real players don't vibrate from the very first instant, and short
    notes get little/none). Returns [(sample_idx, chan, cc, value), ...]."""
    ch = int(e.get("chan", 0))
    on, dur = float(e["t"]), float(e["dur"])
    ev = []
    # CC11 swell-in
    swell = min(0.30, dur * 0.45)
    for i in range(5):
        t = on + swell * i / 4
        ev.append((int(t * sample_rate), ch, 11, int(65 + (112 - 65) * i / 4)))
    # CC11 release fade over the tail of the note
    rel = min(0.25, dur * 0.35)
    for i in range(1, 4):
        t = on + dur - rel + rel * i / 3
        ev.append((int(t * sample_rate), ch, 11, int(112 - (112 - 72) * i / 3)))
    # CC1 vibrato: delayed onset, then ramp up (only on notes long enough)
    if dur > 0.25:
        delay = min(0.22, dur * 0.35)
        ramp = min(0.5, dur * 0.55)
        for i in range(5):
            t = on + delay + ramp * i / 4
            ev.append((int(t * sample_rate), ch, 1, int(vib_depth * i / 4)))
    else:
        ev.append((int(on * sample_rate), ch, 1, 0))
    return ev


def render_events_to_wav(events, soundfont, wav_path, gain=0.6,
                         program=0, sample_rate=SAMPLE_RATE, tail=2.0,
                         reverb=True, sustain=False, expressive=False,
                         vib_depth=58):
    """Render absolute-time MIDI-ish events to a stereo WAV offline.

    events: list of dicts with keys:
        t      -- onset in seconds (float)
        dur    -- duration in seconds (float)
        pitch  -- MIDI note number (int)
        vel    -- velocity 1..127 (int)
        chan   -- channel (int, default 0)

    reverb  -- add hall ambience (default on).
    sustain -- hold the damper pedal (CC64) for the whole piece; lets notes ring
               into each other (warmer, less choppy — good for piano/strings).
    """
    fs = fluidsynth.Synth(gain=gain, samplerate=float(sample_rate))
    sfid = fs.sfload(soundfont)
    # Select the piano program on every channel we might touch.
    channels = sorted({int(e.get("chan", 0)) for e in events}) or [0]
    for ch in channels:
        fs.program_select(ch, sfid, 0, program)
        if sustain:
            fs.cc(ch, 64, 127)        # damper pedal down
    if reverb:
        _apply_reverb(fs)

    # Build a sorted timeline. kind: 0=note-off, 1=note-on, 2=control-change.
    # Tuple = (sample_index, kind, chan, a, b) where for notes a=pitch b=vel,
    # for CC a=cc_number b=cc_value.
    timeline = []
    for e in events:
        on = int(round(e["t"] * sample_rate))
        off = int(round((e["t"] + e["dur"]) * sample_rate))
        off = max(off, on + 1)
        ch = int(e.get("chan", 0))
        timeline.append((on, 1, ch, int(e["pitch"]), int(max(1, min(127, e["vel"])))))
        timeline.append((off, 0, ch, int(e["pitch"]), 0))
        if expressive:
            for s_idx, cch, cc, val in _string_cc_events(e, sample_rate, vib_depth):
                timeline.append((max(0, s_idx), 2, cch, cc, max(0, min(127, val))))
    # note-offs before note-ons before CCs at the same sample index
    timeline.sort(key=lambda x: (x[0], x[1]))

    total = (max((s for s, *_ in timeline), default=0)
             + int(tail * sample_rate))
    out = np.empty((0,), dtype=np.int16)
    chunks = []
    cursor = 0
    for sample_idx, kind, ch, a, b in timeline:
        if sample_idx > cursor:
            chunks.append(fs.get_samples(sample_idx - cursor))
            cursor = sample_idx
        if kind == 1:
            fs.noteon(ch, a, b)
        elif kind == 0:
            fs.noteoff(ch, a)
        else:
            fs.cc(ch, a, b)
    if total > cursor:
        chunks.append(fs.get_samples(total - cursor))
    fs.delete()

    samples = np.concatenate(chunks) if chunks else out
    raw = fluidsynth.raw_audio_string(samples)
    os.makedirs(os.path.dirname(os.path.abspath(wav_path)), exist_ok=True)
    with wave.open(wav_path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(raw)
    return wav_path
