"""Generate a simple piano accompaniment under a given melody.

This is our OWN harmonisation (algorithmic, copyright-clean) — useful when we have
a melody line but no accompaniment, e.g. a student soloist who wants a piano part
to play along to. Output is a 2-part MusicXML: the melody (as the soloist part) +
a generated Piano accompaniment. Feed it to play.py:

    python3 play.py acc.musicxml --from-musicxml --part piano --emotion sad

`--part piano` plays just the accompaniment (soloist plays live); `--part all`
plays both (melody as a guide).

Method (intentionally simple and robust):
  1. Detect key (music21 Krumhansl) and metre.
  2. Per bar, pick the diatonic triad whose chord tones best cover the melody
     pitch-classes in that bar (with a mild I/IV/V preference).
  3. Lay a gentle "oom-pah" pattern: bass root on the downbeat, triad chords on the
     remaining beats, kept in a register below the melody so it doesn't clash.
"""
from __future__ import annotations

import os
import sys

import music21 as m21

sys.path.insert(0, os.path.dirname(__file__))


def _diatonic_triads(key: "m21.key.Key"):
    """Return list of (degree_index, root_pitch, set_of_chord_pitchclasses, [triad pitches])."""
    sc = key.getScale()
    triads = []
    for deg in range(1, 8):
        try:
            root = sc.pitchFromDegree(deg)
            third = sc.pitchFromDegree(deg + 2)
            fifth = sc.pitchFromDegree(deg + 4)
        except Exception:
            continue
        pcs = {root.pitchClass, third.pitchClass, fifth.pitchClass}
        triads.append((deg - 1, root, pcs, [root, third, fifth]))
    return triads


def _pick_chord(melody_pcs, triads):
    best, best_score = None, -1.0
    for idx, root, pcs, triad in triads:
        cover = sum(1 for pc in melody_pcs if pc in pcs)
        bonus = 0.6 if idx in (0, 3, 4) else 0.0   # prefer I, IV, V
        score = cover + bonus
        if score > best_score:
            best_score, best = score, (root, triad)
    return best


def _voice(pitch_obj, octave):
    p = m21.pitch.Pitch(pitch_obj.name)
    p.octave = octave
    return p


STYLES = ("oompah", "arpeggio", "block", "sparse")


def _emit_bar(piano, t0, bar_len, root, triad, style):
    """Write one bar of accompaniment for the given chord, in the chosen style.
    Everything sits in octaves 2-3, below a typical melody, so it won't clash."""
    r2 = _voice(root, 2)
    triad3 = [_voice(p, 3) for p in triad]

    if style == "block":                     # sustained pad: bass + held triad
        piano.insert(t0, m21.note.Note(r2, quarterLength=bar_len))
        piano.insert(t0, m21.chord.Chord(triad3, quarterLength=bar_len))
        return
    if style == "sparse":                    # minimal: bass, then one mid chord
        half = bar_len / 2 if bar_len >= 1.0 else bar_len
        piano.insert(t0, m21.note.Note(r2, quarterLength=half))
        if bar_len > half:
            piano.insert(t0 + half, m21.chord.Chord(triad3, quarterLength=bar_len - half))
        return
    if style == "arpeggio":                  # flowing broken chord in eighths
        seq = [r2, _voice(triad[0], 3), _voice(triad[1], 3), _voice(triad[2], 3)]
        step, i, pos = 0.5, 0, 0.0
        while pos < bar_len - 1e-6:
            dur = min(step, bar_len - pos)
            piano.insert(t0 + pos, m21.note.Note(seq[i % len(seq)], quarterLength=dur))
            i += 1
            pos += step
        return
    # default "oompah": bass on the downbeat, triad on the other beats
    pos, first = 0.0, True
    while pos < bar_len - 1e-6:
        dur = min(1.0, bar_len - pos)
        if first:
            piano.insert(t0 + pos, m21.note.Note(r2, quarterLength=dur))
            first = False
        else:
            piano.insert(t0 + pos, m21.chord.Chord(triad3, quarterLength=dur))
        pos += 1.0
    if first:
        piano.insert(t0, m21.note.Note(r2, quarterLength=bar_len))


def generate_accompaniment(melody_path: str, out_path: str,
                           melody_name: str = "Melody", style: str = "arpeggio") -> str:
    s = m21.converter.parse(melody_path)
    mel_part = s.parts[0] if s.parts else s
    mel_flat = mel_part.flatten().notes
    if not mel_flat:
        raise ValueError("No melody notes found in input.")

    tslist = s.recurse().getElementsByClass(m21.meter.TimeSignature)
    ts = tslist[0] if tslist else m21.meter.TimeSignature("4/4")
    bar_len = float(ts.barDuration.quarterLength)

    mmlist = s.recurse().getElementsByClass(m21.tempo.MetronomeMark)
    bpm = float(mmlist[0].number) if (mmlist and mmlist[0].number) else 100.0

    try:
        key = s.analyze("key")
    except Exception:
        key = m21.key.Key("C")
    triads = _diatonic_triads(key)
    if not triads:
        key = m21.key.Key("C")
        triads = _diatonic_triads(key)

    total = float(mel_flat.highestTime)
    n_bars = int(total // bar_len) + 1

    piano = m21.stream.Part()
    piano.partName = "Piano"
    piano.insert(0, m21.instrument.Piano())
    piano.insert(0, m21.clef.BassClef())
    piano.insert(0, ts)

    for b in range(n_bars):
        t0 = b * bar_len
        # melody pitch classes in this bar
        pcs = []
        for n in mel_flat:
            off = float(n.offset)
            if t0 <= off < t0 + bar_len:
                for p in (n.pitches if n.isChord else [n.pitch]):
                    pcs.append(p.pitchClass)
        root, triad = _pick_chord(pcs, triads)
        _emit_bar(piano, t0, bar_len, root, triad, style)

    # Assemble: soloist melody part (relabelled) + piano accompaniment
    out = m21.stream.Score()
    solo = mel_part
    try:
        solo.partName = melody_name
        for instr in solo.recurse().getElementsByClass(m21.instrument.Instrument):
            solo.remove(instr)
        solo.insert(0, m21.instrument.Violin())
    except Exception:
        pass
    out.insert(0, m21.tempo.MetronomeMark(number=bpm))
    out.insert(0, solo)
    out.insert(0, piano)
    out.write("musicxml", fp=out_path)
    return out_path, str(key), bpm, n_bars


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Generate a simple piano accompaniment under a melody.")
    ap.add_argument("melody", help="melody MIDI/MusicXML")
    ap.add_argument("-o", "--out", default="out/accompaniment.musicxml")
    ap.add_argument("--style", default="arpeggio", choices=STYLES,
                    help="accompaniment pattern (default arpeggio = flowing broken chords)")
    args = ap.parse_args()
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    path, key, bpm, bars = generate_accompaniment(args.melody, args.out, style=args.style)
    print(f"wrote {path}\n  detected key: {key} | bpm {bpm} | {bars} bars | style {args.style}")
