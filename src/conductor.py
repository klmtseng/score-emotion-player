"""Conductor Layer B — time-varying voice balance.

The static role-gain (one fixed lead + bass for the whole piece) makes large
ensembles sound flat. A real conductor shifts emphasis as the music unfolds: the
melody passes between instruments, the bass anchors, inner voices recede.

This module computes, per part, a **time-varying gain envelope** from the score:
in each short window it scores every part's *melodic salience* (pitch height +
rhythmic activity), gives the most salient part the lead, keeps the low parts as
foundation, and recedes the rest — then smooths so the "spotlight" glides rather
than jumps.

It outputs one gain curve per part (a numpy array over audio samples). `orchestra.py`
multiplies each stem by its curve. This same time-varying control surface is the
substrate the *user* conductor (sliders / gestures) will later write to.
"""
from __future__ import annotations

import numpy as np

LEAD_GAIN = 1.5
BASS_GAIN = 1.35
INNER_GAIN = 0.72
BASS_PITCH = 52        # parts whose overall mean pitch is below this are "foundation"


def _zscore(xs):
    a = np.asarray(xs, dtype=float)
    if a.size < 2 or a.std() < 1e-9:
        return np.zeros_like(a)
    return (a - a.mean()) / a.std()


def compute_gain_envelopes(parts, n_samples, samplerate,
                           window_sec=1.2, smooth_windows=3):
    """parts: [(instrument_name, notes)], notes = [(t, dur, pitch, vel), ...].
    Returns a list of float32 arrays (length n_samples), one gain curve per part."""
    P = len(parts)
    if P == 0:
        return []
    dur_sec = n_samples / samplerate
    n_win = max(1, int(np.ceil(dur_sec / window_sec)))

    # Foundation parts: globally low register (always anchored, even when not the lead).
    gmean = [sum(p for _, _, p, _ in notes) / max(1, len(notes)) for _, notes in parts]
    bass = {i for i, m in enumerate(gmean) if m < BASS_PITCH}
    if not bass:
        bass.add(int(np.argmin(gmean)))

    win_gain = np.full((P, n_win), INNER_GAIN, dtype=float)
    for w in range(n_win):
        w0, w1 = w * window_sec, (w + 1) * window_sec
        mean_pitch, activity, active = [], [], []
        for _, notes in parts:
            anotes = [n for n in notes if n[0] < w1 and n[0] + n[1] > w0]
            active.append(bool(anotes))
            if anotes:
                mean_pitch.append(sum(n[2] for n in anotes) / len(anotes))
                activity.append(sum(1 for n in anotes if w0 <= n[0] < w1))
            else:
                mean_pitch.append(-1e3)
                activity.append(0)
        zp, za = _zscore(mean_pitch), _zscore(activity)
        lead_score = [(0.7 * zp[i] + 0.3 * za[i]) if active[i] else -1e9
                      for i in range(P)]
        cand = [i for i in range(P) if active[i] and i not in bass]
        lead = max(cand, key=lambda i: lead_score[i]) if cand else None
        for i in range(P):
            if i in bass:
                win_gain[i, w] = BASS_GAIN + (0.15 if i == lead else 0.0)
            elif i == lead:
                win_gain[i, w] = LEAD_GAIN
            else:
                win_gain[i, w] = INNER_GAIN

    # Smooth across windows so the lead glides between instruments.
    if smooth_windows > 1 and n_win >= smooth_windows:
        k = np.ones(smooth_windows) / smooth_windows
        for i in range(P):
            win_gain[i] = np.convolve(win_gain[i], k, mode="same")

    centers = (np.arange(n_win) + 0.5) * window_sec
    t = np.arange(n_samples) / samplerate
    return [np.interp(t, centers, win_gain[i]).astype(np.float32) for i in range(P)]
