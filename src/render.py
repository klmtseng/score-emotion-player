"""Render performed events to a MIDI file and to audio (WAV -> MP3).

MIDI is written with mido so the expressive timing/velocity is inspectable and
reusable in any DAW. Audio is rendered offline by src/synth.py (headless
FluidSynth via pygame's bundled lib), then encoded to MP3 with the bundled ffmpeg.
"""
from __future__ import annotations

import os
import subprocess
from typing import Dict, List

import mido

from config import SOUNDFONT, FFMPEG, PIANO_PROGRAM, SAMPLE_RATE
from synth import render_events_to_wav

MIDI_PPQ = 480


def events_to_midi(events: List[Dict], midi_path: str, program: int = PIANO_PROGRAM,
                   tempo_bpm: float = 120.0) -> str:
    """Write events (absolute seconds) to a type-0 MIDI file.

    We keep a fixed reference tempo and place note on/off at absolute ticks
    derived from seconds, so all expressive timing is baked into the tick
    positions (no tempo-map needed)."""
    mid = mido.MidiFile(ticks_per_beat=MIDI_PPQ)
    track = mido.MidiTrack()
    mid.tracks.append(track)

    tempo = mido.bpm2tempo(tempo_bpm)
    sec_per_tick = (tempo / 1_000_000.0) / MIDI_PPQ
    track.append(mido.MetaMessage("set_tempo", tempo=tempo, time=0))
    track.append(mido.Message("program_change", program=program, channel=0, time=0))

    # Build absolute-tick on/off list, then delta-encode.
    msgs = []
    for e in events:
        on_tick = int(round(e["t"] / sec_per_tick))
        off_tick = int(round((e["t"] + e["dur"]) / sec_per_tick))
        off_tick = max(off_tick, on_tick + 1)
        ch = int(e.get("chan", 0))
        msgs.append((on_tick, "note_on", ch, int(e["pitch"]), int(e["vel"])))
        msgs.append((off_tick, "note_off", ch, int(e["pitch"]), 0))
    msgs.sort(key=lambda m: (m[0], 0 if m[1] == "note_off" else 1))

    prev = 0
    for tick, kind, ch, pitch, vel in msgs:
        delta = tick - prev
        prev = tick
        track.append(mido.Message(kind, channel=ch, note=pitch,
                                  velocity=vel, time=delta))

    os.makedirs(os.path.dirname(os.path.abspath(midi_path)), exist_ok=True)
    mid.save(midi_path)
    return midi_path


def wav_to_mp3(wav_path: str, mp3_path: str) -> str:
    subprocess.run(
        [FFMPEG, "-y", "-loglevel", "error", "-i", wav_path,
         "-codec:a", "libmp3lame", "-q:a", "3", mp3_path],
        check=True,
    )
    return mp3_path


def render_all(events: List[Dict], out_stem: str, keep_wav: bool = False,
               soundfont: str = None, reverb: bool = True,
               sustain: bool = False, program: int = PIANO_PROGRAM,
               expressive: bool = None) -> Dict[str, str]:
    """events -> {midi, wav?, mp3}. out_stem is a path without extension.

    expressive: add bowed-string CC automation (vibrato + bow swell). Defaults to
    on for the bowed-string GM programs (40-43) and off otherwise."""
    if expressive is None:
        expressive = program in (40, 41, 42, 43)
    midi_path = out_stem + ".mid"
    wav_path = out_stem + ".wav"
    mp3_path = out_stem + ".mp3"

    events_to_midi(events, midi_path, program=program)
    render_events_to_wav(events, soundfont or SOUNDFONT, wav_path,
                         sample_rate=SAMPLE_RATE, reverb=reverb, sustain=sustain,
                         program=program, expressive=expressive)
    wav_to_mp3(wav_path, mp3_path)

    result = {"midi": midi_path, "mp3": mp3_path}
    if keep_wav:
        result["wav"] = wav_path
    else:
        try:
            os.remove(wav_path)
        except OSError:
            pass
    return result
