"""Conductor Layer A — phrase-aware expressive timing & dynamics.

Whereas Layer B (conductor.py) decides *who* is loudest moment to moment, Layer A
decides *how the time and overall dynamics flow*: the ensemble broadens (slows)
into phrase ends, gives a final ritardando, and swells/recedes across each phrase
— i.e. the orchestra breathes together.

Crucial for ensembles: the time-warp is a SINGLE shared curve applied to every
part's notes, so they stay locked together (independent rubato would desync them).
The same control surface (a tempo curve + a dynamics curve) is what the future
*user* conductor would drive directly.
"""
from __future__ import annotations

import numpy as np


def detect_phrase_ends(notes, bar, gap_ratio=0.5):
    """Phrase ends (in score-time seconds) from rests/gaps in a melodic part,
    plus the final note. notes = [(t, dur, pitch, vel), ...]."""
    if not notes:
        return [], 0.0
    ns = sorted(notes, key=lambda n: n[0])
    total = max(n[0] + n[1] for n in ns)
    ends = []
    for i in range(len(ns) - 1):
        gap = ns[i + 1][0] - (ns[i][0] + ns[i][1])
        if gap >= gap_ratio * bar:
            ends.append(ns[i][0] + ns[i][1])
    ends.append(total)
    return sorted({round(e, 3) for e in ends}), total


def time_warp_map(phrase_ends, total, bar, rubato=0.10, final_ritard=0.16, res=200):
    """Return (ts, perf): a score-time grid and the corresponding performed time.
    Tempo dips (broadens) within one bar before each phrase end, more at the end."""
    n = int(total * res) + 2
    ts = np.arange(n) / res
    tf = np.ones(n)
    if phrase_ends:
        final_end = max(phrase_ends)
        window = max(0.4, bar)
        for end in phrase_ends:
            depth = rubato + (final_ritard if abs(end - final_end) < 1e-6 else 0.0)
            m = (ts >= end - window) & (ts <= end)
            if m.any():
                close = 1.0 - (end - ts[m]) / window      # 0..1, 1 at the boundary
                tf[m] = np.minimum(tf[m], 1.0 - depth * close)
    tf = np.clip(tf, 0.45, 1.2)
    perf = np.cumsum(1.0 / tf) / res
    return ts, perf


def warp_notes(notes, ts, perf):
    """Map note (onset, dur) through the shared time-warp."""
    if not notes:
        return notes
    t = np.array([n[0] for n in notes])
    e = np.array([n[0] + n[1] for n in notes])
    t2 = np.interp(t, ts, perf)
    e2 = np.interp(e, ts, perf)
    return [(float(t2[i]), float(max(0.05, e2[i] - t2[i])), n[2], n[3])
            for i, n in enumerate(notes)]


def dynamic_envelope(phrase_ends_perf, n_samples, samplerate, depth=0.14):
    """Master dynamics curve (over performed time): a gentle arch per phrase —
    swell toward the phrase's high point, ease at its end."""
    env = np.full(n_samples, 1.0 - depth, dtype=np.float32)
    if not phrase_ends_perf:
        return env
    t = np.arange(n_samples) / samplerate
    starts = [0.0] + list(phrase_ends_perf[:-1])
    for s, e in zip(starts, phrase_ends_perf):
        if e <= s:
            continue
        m = (t >= s) & (t < e)
        if not m.any():
            continue
        x = (t[m] - s) / (e - s)
        arch = np.sin(np.pi * np.clip(x / 0.85, 0.0, 1.0))   # peak around 85% in
        env[m] = (1.0 - depth) + depth * arch
    return env
