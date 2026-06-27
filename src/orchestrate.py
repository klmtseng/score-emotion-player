"""Generate an ORCHESTRAL arrangement around a bare melody (our own arrangement —
copyright-clean). Melody → key/chord detection (reused from accompany.py) → parts
spread across the orchestra → a multi-track MIDI that orchestra.py renders with the
conductor layer.

Default scoring (lyrical/Romantic): melody on solo violin, a sustained string pad
(violas), cello + contrabass foundation, and harp arpeggios for colour. Each part
is a track with a GM program so orchestra.py maps it via the instrument registry.
"""
from __future__ import annotations

import math
import os
import random
import sys

import mido
import music21 as m21

sys.path.insert(0, os.path.dirname(__file__))
from accompany import _diatonic_triads, _pick_chord, _voice

PPQ = 480
_RNG = random.Random(7)


def _dyn_arc(t, total, phrase=8.0):
    """Smooth 'breathing' dynamic factor (~0.78..1.0): overlapping slow swells so
    the texture rises and falls instead of sitting at one flat level."""
    a = 0.5 + 0.5 * math.sin(2 * math.pi * t / (phrase * 1.0) - math.pi / 2)
    b = 0.5 + 0.5 * math.sin(2 * math.pi * t / (phrase * 2.7))
    arch = 0.85 + 0.15 * (0.6 * a + 0.4 * b)
    return arch


def _humanise(vel, t, total, depth=0.06):
    v = vel * _dyn_arc(t, total) * (1.0 + _RNG.gauss(0.0, depth))
    return int(max(1, min(127, v)))


def _melody_info(path):
    s = m21.converter.parse(path)
    mel = s.parts[0] if s.parts else s
    flat = mel.flatten().notes
    tslist = s.recurse().getElementsByClass(m21.meter.TimeSignature)
    ts = tslist[0] if tslist else m21.meter.TimeSignature("4/4")
    bar = float(ts.barDuration.quarterLength)
    mm = s.recurse().getElementsByClass(m21.tempo.MetronomeMark)
    bpm = float(mm[0].number) if (mm and mm[0].number) else 100.0
    try:
        key = s.analyze("key")
    except Exception:
        key = m21.key.Key("C")
    notes = []
    for n in flat:
        vel = int(n.volume.velocity) if (n.volume and n.volume.velocity) else 80
        for p in (n.pitches if n.isChord else [n.pitch]):
            notes.append((float(n.offset), float(n.quarterLength), int(p.midi), vel))
    return notes, key, bar, bpm


def _track(mid, program, notes):
    tr = mido.MidiTrack(); mid.tracks.append(tr)
    tr.append(mido.Message("program_change", program=program, time=0))
    ev = []
    for (o, d, p, v) in notes:
        on = int(round(o * PPQ)); off = max(on + 1, int(round((o + d) * PPQ)))
        ev.append((on, 1, p, v)); ev.append((off, 0, p, 0))
    ev.sort(key=lambda e: (e[0], e[1]))
    prev = 0
    for tick, kind, p, v in ev:
        tr.append(mido.Message("note_on" if kind else "note_off",
                               note=p, velocity=v, time=tick - prev))
        prev = tick


def orchestrate(melody_path: str, out_midi: str) -> str:
    mel, key, bar, bpm = _melody_info(melody_path)
    if not mel:
        raise ValueError("No melody notes found.")
    triads = _diatonic_triads(key)
    total = max(o + d for o, d, _, _ in mel)
    nbars = int(total // bar) + 1
    beat = 1.0 if bar >= 1.0 else bar          # quarter-note pulse

    violas, cello, cbass, harp = [], [], [], []
    for b in range(nbars):
        t0 = b * bar
        pcs = [p % 12 for (o, d, p, v) in mel if t0 <= o < t0 + bar]
        root, triad = _pick_chord(pcs, triads)

        # string pad: held triad, but velocities breathe (not a flat block)
        for p in triad:
            violas.append((t0, bar, _voice(p, 3).midi, _humanise(56, t0, total)))

        # bass: a gentle pulse on each beat (root/fifth alternation) instead of a
        # single static whole-bar note — gives the texture life.
        fifth = triad[2]
        beats = max(1, int(round(bar / beat)))
        for k in range(beats):
            bt = t0 + k * beat
            note = root if k % 2 == 0 else fifth
            cello.append((bt, beat * 0.95, _voice(note, 3).midi, _humanise(66, bt, total)))
        cbass.append((t0, bar, _voice(root, 2).midi, _humanise(72, t0, total)))

        # harp: arpeggio whose direction + top octave VARY per bar (kills the
        # machine-gun feel), in light sixteenths.
        up = (b % 2 == 0)
        top_oct = 4 if (b % 3) else 5
        chord_v = [_voice(root, 3).midi, _voice(triad[1], 3).midi,
                   _voice(triad[2], 3).midi, _voice(root, top_oct).midi]
        if not up:
            chord_v = list(reversed(chord_v))
        step = 0.25 if bar >= 1.5 else 0.5
        pos, i = 0.0, 0
        while pos < bar - 1e-6:
            harp.append((t0 + pos, step * 1.1, chord_v[i % len(chord_v)],
                         _humanise(50, t0 + pos, total)))
            pos += step; i += 1

    mid = mido.MidiFile(ticks_per_beat=PPQ)
    tempo_tr = mido.MidiTrack(); mid.tracks.append(tempo_tr)
    tempo_tr.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm), time=0))
    # Melody dynamics: shape by the MUSIC, not a clock. The source melody here is
    # dead flat, so a periodic swell would sound mechanical. Instead, follow the
    # contour (higher notes a touch louder) and stress downbeats — structure-aware,
    # plus light humanisation. (True phrase rubato is Layer A / the emotion engine.)
    mean_p = sum(p for _, _, p, _ in mel) / len(mel)
    mel_h = []
    for (o, d, p, v) in mel:
        on_beat = abs((o % bar)) < 1e-6
        shaped = v + 0.5 * (p - mean_p) + (7 if on_beat else 0)
        shaped *= 1.0 + _RNG.gauss(0, 0.03)
        mel_h.append((o, d, p, int(max(1, min(127, shaped)))))
    _track(mid, 40, mel_h)                                  # melody -> violin
    _track(mid, 41, violas)                                 # viola pad
    _track(mid, 46, harp)                                   # harp
    _track(mid, 42, cello)                                  # cello
    _track(mid, 43, cbass)                                  # contrabass

    os.makedirs(os.path.dirname(os.path.abspath(out_midi)), exist_ok=True)
    mid.save(out_midi)
    return out_midi


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Orchestrate a melody into a multi-track MIDI.")
    ap.add_argument("melody")
    ap.add_argument("-o", "--out", default="out/orchestrated.mid")
    args = ap.parse_args()
    path = orchestrate(args.melody, args.out)
    print("wrote", path)
