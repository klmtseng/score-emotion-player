"""Multi-part score (MusicXML, e.g. from OMR of a full score) → orchestra render.

Parses one or more MusicXML pages, maps each part to an instrument (by part name,
else by a known top-to-bottom layout template), concatenates the pages in order,
and hands the parts to orchestra.render_parts (conductor + engines + mix).

This is the "scan a full score and play it" path: image → OMR (Audiveris) →
MusicXML → here → orchestral audio.
"""
from __future__ import annotations

import os
import random

import music21 as m21

import instruments
import orchestra

_RNG = random.Random(11)


def _shape_velocities(notes, bar_sec):
    """OMR gives flat velocities (mechanical). Shape them by MUSICAL structure —
    follow each part's contour (higher notes a touch louder) + stress downbeats +
    light humanisation. This also drives sfizz's CC1 (bow pressure) so the bowing
    stops sounding uniform."""
    if not notes:
        return notes
    mean_p = sum(p for _, _, p, _ in notes) / len(notes)
    out = []
    for (t, d, p, v) in notes:
        on_beat = (t % bar_sec) < 0.09 * bar_sec
        shaped = v + 0.5 * (p - mean_p) + (8 if on_beat else 0) + _RNG.gauss(0, 4.0)
        out.append((t, d, p, int(max(1, min(127, shaped)))))
    return out

# Top-to-bottom staff layout (one entry per staff). Three distinct violin timbres
# so Vln 1/2/3 stay separate parts and don't collapse into one.
DEFAULT_LAYOUT = ["violin", "violin2", "violins", "viola", "cello", "contrabass"]


def score_parts(musicxml_paths, layout=None, bpm=76.0):
    """Return (parts, bar_sec). Each STAFF position is kept as its own part (so a
    score with 3 violins yields 3 parts), concatenated across pages by staff index.
    Uses a fixed `bpm` (OMR tempo marks are unreliable) for note timing."""
    layout = layout or DEFAULT_LAYOUT
    spq = 60.0 / bpm
    by_staff = {}           # staff index -> notes
    cum_sec = 0.0
    bar_sec = 2.0
    for path in musicxml_paths:
        s = m21.converter.parse(path)
        ts = s.recurse().getElementsByClass(m21.meter.TimeSignature)
        if ts:
            bar_sec = float(ts[0].barDuration.quarterLength) * spq
        page_end_q = 0.0
        for pi, part in enumerate(s.parts):
            for n in part.flatten().notes:
                off, dur = float(n.offset), float(n.quarterLength)
                if dur <= 0:
                    continue
                page_end_q = max(page_end_q, off + dur)
                vel = int(n.volume.velocity) if (n.volume and n.volume.velocity) else 80
                for p in (n.pitches if n.isChord else [n.pitch]):
                    by_staff.setdefault(pi, []).append(
                        (cum_sec + off * spq, dur * spq, int(p.midi), vel))
        cum_sec += page_end_q * spq
    parts = []
    for idx in sorted(by_staff):
        inst = layout[idx] if idx < len(layout) else "strings"
        parts.append((inst, _shape_velocities(by_staff[idx], bar_sec)))
    return parts, bar_sec


def render_score(musicxml_paths, out_stem, emotion=None, layout=None,
                 bpm=76.0, **kw):
    parts, bar_sec = score_parts(musicxml_paths, layout=layout, bpm=bpm)
    if not parts:
        raise ValueError("No notes parsed from the score.")
    return orchestra.render_parts(parts, out_stem, bar_sec, emotion=emotion, **kw)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Render a multi-part MusicXML score as an orchestra.")
    ap.add_argument("musicxml", nargs="+", help="MusicXML page(s), in order")
    ap.add_argument("-o", "--out-stem", default="out/score_orchestra")
    ap.add_argument("--emotion", "-e", default=None)
    args = ap.parse_args()
    r = render_score(args.musicxml, args.out_stem, emotion=args.emotion)
    print("parts:", r["parts"])
    print("->", r["mp3"])
