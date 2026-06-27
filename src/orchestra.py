"""Render a multi-track orchestral MIDI: map each track to an instrument (via the
registry), render every track through the engine dispatcher, and mix them.

Mixing carves out the orchestral "skeleton" — bass foundation and the lead/melody
line are brought forward, inner voices recede — plus constant-power seating pan and
a light hall ambience. Stems are summed one at a time and freed, so memory does not
grow with the number of parts.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import wave

import mido
import numpy as np

import instruments
import conductor
import expression
import emotion as emo
from render_engine import render_part_to_wav
from config import FFMPEG

SR = 44100


def _bar_seconds(midi_path):
    """Approximate bar length in seconds from the MIDI's tempo + time signature
    (for phrase-gap detection). Defaults to 2.0s if absent."""
    mid = mido.MidiFile(midi_path)
    tempo, num, den = 500000, 4, 4
    for tr in mid.tracks:
        for m in tr:
            if m.type == "set_tempo":
                tempo = m.tempo
            elif m.type == "time_signature":
                num, den = m.numerator, m.denominator
    sec_per_quarter = tempo / 1e6
    return max(0.5, sec_per_quarter * num * (4.0 / den))


def _track_instrument(track) -> str | None:
    prog = next((m.program for m in track if m.type == "program_change"), None)
    if prog is not None:
        return instruments.from_gm_program(prog)
    name = " ".join(m.name for m in track if m.type == "track_name")
    by_name = instruments.from_track_name(name)
    if by_name:
        return by_name
    return None


def _track_notes(mid, track):
    """Notes for one track with correct absolute times. Merge the control track
    (carries set_tempo) with this track, or timing would default to 120 BPM."""
    single = mido.MidiFile(ticks_per_beat=mid.ticks_per_beat)
    ctrl = mid.tracks[0]
    if track is not ctrl:
        single.tracks.append(ctrl)
    single.tracks.append(track)
    t = 0.0
    ongoing, notes = {}, []
    for msg in single:
        t += msg.time
        if msg.type == "note_on" and msg.velocity > 0:
            ongoing[msg.note] = (t, msg.velocity)
        elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
            if msg.note in ongoing:
                st, v = ongoing.pop(msg.note)
                notes.append((st, max(0.05, t - st), msg.note, v))
    return notes


def _tracks_to_notes(midi_path):
    mid = mido.MidiFile(midi_path)
    out = []
    for tr in mid.tracks:
        notes = _track_notes(mid, tr)
        if notes:
            out.append((_track_instrument(tr) or "strings", notes))
    return out


def _mean_pitch(notes):
    return sum(p for _, _, p, _ in notes) / max(1, len(notes))


def _read_wav_float(path):
    w = wave.open(path, "rb")
    n, ch = w.getnframes(), w.getnchannels()
    d = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768.0
    w.close()
    if ch == 1:
        d = np.repeat(d, 2)
    return d.reshape(-1, 2)


def render_orchestra(midi_path: str, out_stem: str, samplerate: int = SR,
                     verbose: bool = True, expressive: bool = True,
                     rubato: float = 0.10, emotion: str = None) -> dict:
    """Render a multi-track MIDI: map tracks to instruments, then render_parts."""
    parts = _tracks_to_notes(midi_path)
    if not parts:
        raise ValueError("No sounding tracks found in MIDI.")
    return render_parts(parts, out_stem, _bar_seconds(midi_path), samplerate,
                        verbose, expressive, rubato, emotion)


def render_parts(parts, out_stem: str, bar_sec: float, samplerate: int = SR,
                 verbose: bool = True, expressive: bool = True,
                 rubato: float = 0.10, emotion: str = None) -> dict:
    """Render a list of (instrument_name, notes) parts through the conductor +
    engines + mix. `notes` = [(t_sec, dur_sec, pitch, vel), ...]. Shared by the
    MIDI path (render_orchestra) and the score path (score_to_orchestra)."""
    if not parts:
        raise ValueError("No parts to render.")
    means = [_mean_pitch(notes) for _, notes in parts]   # for the log

    # Conductor Layer A: one SHARED phrase-aware time-warp applied to every part
    # (so the ensemble breathes together without desyncing) + a master dynamics arc.
    # An emotion preset drives HOW MUCH: rubato, final ritardando, overall tempo and
    # dynamic-arc depth all come from the same ExpressionParams as the solo engine.
    dyn_env = None
    rub, final_ritard, tempo_scale, dyn_depth = rubato, 0.16, 1.0, 0.14
    if emotion:
        ep = emo.get_params(emotion=emotion)
        rub, final_ritard, tempo_scale = ep.rubato_depth, ep.final_ritard, ep.tempo_scale
        dyn_depth = float(min(0.24, max(0.08, 0.06 + 0.10 * ep.dyn_range_scale)))
        if verbose:
            print(f"  conductor emotion: {emo.summarize(ep)}")
    if expressive:
        mel_i = int(np.argmax(means))                    # melody = highest part
        phrase_ends, _pt = expression.detect_phrase_ends(parts[mel_i][1], bar_sec)
        score_total = max(max(t + d for t, d, _, _ in notes) for _, notes in parts)
        ts, perf = expression.time_warp_map(phrase_ends, score_total, bar_sec,
                                            rubato=rub, final_ritard=final_ritard)
        perf = perf / tempo_scale                         # emotion's overall tempo
        parts = [(inst, expression.warp_notes(notes, ts, perf)) for inst, notes in parts]
        phrase_ends_perf = [float(x) for x in np.interp(phrase_ends, ts, perf)]

    # total length from the (possibly warped) notes; allocate the mix once
    total_sec = max(max(t + d for t, d, _, _ in notes) for _, notes in parts) + 2.0
    length = int(total_sec * samplerate)
    mix = np.zeros((length, 2), dtype=np.float32)
    if expressive:
        dyn_env = expression.dynamic_envelope(phrase_ends_perf, length, samplerate,
                                              depth=dyn_depth)

    # Conductor Layer B: time-varying gain per part (the lead moves; bass anchors).
    envelopes = conductor.compute_gain_envelopes(parts, length, samplerate)

    work = tempfile.mkdtemp(prefix="orch_")
    used = []
    for i, (inst, notes) in enumerate(parts):
        if inst not in instruments.REGISTRY:
            inst = "strings"
        wav = os.path.join(work, f"part{i}.wav")
        render_part_to_wav(notes, inst, wav, samplerate)
        stem = _read_wav_float(wav)
        os.remove(wav)

        pan = instruments.REGISTRY[inst].pan
        ang = (pan + 1.0) * 0.25 * np.pi          # constant-power pan
        lg, rg = float(np.cos(ang)), float(np.sin(ang))
        mono = stem.mean(axis=1)
        n = min(mono.shape[0], length)
        env = envelopes[i][:n]
        mix[:n, 0] += mono[:n] * lg * env
        mix[:n, 1] += mono[:n] * rg * env
        used.append((inst, len(notes)))
        if verbose:
            e = envelopes[i]
            lead_share = float((e >= 1.49).mean())   # time spent at full lead gain
            print(f"  part {i}: {inst:11s} notes={len(notes):4d} pitch~{means[i]:4.0f} "
                  f"pan{pan:+.2f} gain {e.min():.2f}–{e.max():.2f} lead~{lead_share*100:3.0f}%")
        del stem, mono, env

    if dyn_env is not None:                       # Layer A master dynamics arc
        mix *= dyn_env[:, None]

    peak = float(np.abs(mix).max()) or 1.0
    mix_i16 = ((mix / peak) * 0.97 * 32767).astype(np.int16)

    mix_wav = out_stem + ".wav"
    mp3 = out_stem + ".mp3"
    os.makedirs(os.path.dirname(os.path.abspath(out_stem)), exist_ok=True)
    with wave.open(mix_wav, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(samplerate)
        w.writeframes(mix_i16.tobytes())
    af = ("aecho=0.85:0.88:55|75|95:0.28|0.18|0.11,"
          "loudnorm=I=-15:TP=-1.5:LRA=11")
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", mix_wav,
                    "-af", af, "-codec:a", "libmp3lame", "-q:a", "3", mp3], check=True)
    os.remove(mix_wav)
    return {"mp3": mp3, "parts": used}


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Render a multi-track orchestral MIDI via the registry + engines.")
    ap.add_argument("midi")
    ap.add_argument("-o", "--out-stem", default="out/orchestra")
    ap.add_argument("--emotion", "-e", default=None,
                    help="emotion preset driving the conductor's rubato/dynamics/tempo")
    args = ap.parse_args()
    r = render_orchestra(args.midi, args.out_stem, emotion=args.emotion)
    print("parts:", r["parts"])
    print("->", r["mp3"])
