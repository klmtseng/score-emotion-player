"""Apply ExpressionParams to a Score, producing absolute-time performed events.

This is the KTH-style rule application. Each rule maps a score feature to a
deviation from "deadpan" (mechanical) playback:

  * tempo        : global tempo_scale on the base BPM.
  * phrase arch  : ritardando approaching phrase ends; extra on the final phrase
                   (KTH phrasing / final-ritard rules).
  * articulation : per-note sounding duration shortened/lengthened (legato..staccato),
                   modulated by staccato/tenuto/slur markings.
  * dynamics     : score dynamic -> velocity, scaled for emotional contrast,
                   plus metric accents and marked accents (attack).
  * fermata      : lengthen the held note and delay what follows.
  * performance noise : small gaussian micro-timing jitter (KTH noise rule).

Output: list of event dicts {t, dur, pitch, vel, chan} in seconds, plus a stats
dict so we can *measure* that two emotions differ (the acceptance criterion).
"""
from __future__ import annotations

import random
from typing import Dict, List

from emotion import ExpressionParams
from score_model import Score, Note

STACCATO_FACTOR = 0.5
TENUTO_FACTOR = 1.0
SLUR_LEGATO_FACTOR = 1.08     # slight overlap inside a slur
FERMATA_FACTOR = 1.9
MIN_DUR_SEC = 0.05
DYN_REF = 64.0                # velocity pivot for dynamic-range scaling (mf)


def _next_phrase_end_offsets(score: Score):
    """For each unique score offset, distance (in quarters) to the next phrase end,
    and whether that phrase end is the final one."""
    ends = [n.offset + n.duration for n in score.notes if n.is_phrase_end]
    ends = sorted(set(ends))
    final_end = max(ends) if ends else None
    return ends, final_end


def render_performance(score: Score, params: ExpressionParams,
                       seed: int = None) -> Dict:
    notes = score.notes
    if not notes:
        return {"events": [], "stats": {}}

    if seed is None:
        seed = abs(hash(params.name)) % (2 ** 31)
    rng = random.Random(seed)

    ctx = score.context
    spq = 60.0 / (ctx.bpm * params.tempo_scale)   # seconds per quarter (global tempo)
    window = max(1.0, ctx.quarter_per_bar)        # ritardando ramp window, in quarters

    phrase_ends, final_end = _next_phrase_end_offsets(score)

    def tempo_factor_at(offset: float) -> float:
        """<1 slows the music down. Ritardando as we approach a phrase end."""
        if not phrase_ends:
            return 1.0
        nxt = next((e for e in phrase_ends if e >= offset - 1e-6), None)
        if nxt is None:
            return 1.0
        dist = nxt - offset
        if dist > window:
            return 1.0
        closeness = 1.0 - dist / window               # 0..1, 1 at the boundary
        depth = params.rubato_depth
        if final_end is not None and abs(nxt - final_end) < 1e-6:
            depth += params.final_ritard               # extra slowdown at the very end
        return max(0.35, 1.0 - depth * closeness)

    # Group notes by onset offset to integrate time once per distinct onset.
    offsets = sorted(set(n.offset for n in notes))
    onset_sec_at: Dict[float, float] = {}
    t = 0.0
    for i, off in enumerate(offsets):
        onset_sec_at[off] = t
        if i + 1 < len(offsets):
            delta_q = offsets[i + 1] - off
            tf = tempo_factor_at(off)
            seg = delta_q * spq / tf
            # Fermata at this onset holds the music, delaying the next onset.
            if any(n.fermata for n in notes if abs(n.offset - off) < 1e-6):
                hold = max(n.duration for n in notes
                           if abs(n.offset - off) < 1e-6) * spq * (FERMATA_FACTOR - 1.0)
                seg += hold
            t += seg

    events: List[Dict] = []
    vels, durs_ratio = [], []
    for n in notes:
        onset = onset_sec_at[n.offset]
        # micro-timing jitter (keep the first onset anchored near 0)
        if n.offset > 0:
            onset += rng.gauss(0.0, params.timing_noise_sd)
        onset = max(0.0, onset)

        # ---- duration / articulation ----
        art = params.articulation
        if n.staccato:
            art *= STACCATO_FACTOR
        elif n.tenuto:
            art = max(art, TENUTO_FACTOR)
        # inside a slur (not the slur's last note) -> more legato
        if n.phrase_id and not n.slur_stop:
            art *= SLUR_LEGATO_FACTOR
        notated_sec = n.duration * spq
        dur = max(MIN_DUR_SEC, notated_sec * art)
        if n.fermata:
            dur = notated_sec * FERMATA_FACTOR

        # ---- velocity / dynamics / attack ----
        dev = n.dynamic_vel - DYN_REF
        vel = DYN_REF + dev * params.dyn_range_scale + params.dyn_offset
        # metric accent: downbeats louder (beat_strength 1.0 -> +accent_boost)
        vel += params.accent_boost * (n.beat_strength - 0.5) * 2.0
        if n.accent:
            vel += params.accent_boost
        # gentle phrase taper: phrase-final notes a touch softer
        if n.is_phrase_end:
            vel -= 6.0
        # humanise: no real player hits two notes at exactly the same loudness
        vel += rng.gauss(0.0, 3.5)
        vel = int(round(max(1, min(127, vel))))

        events.append({"t": onset, "dur": dur, "pitch": n.pitch,
                       "vel": vel, "chan": 0})
        vels.append(vel)
        durs_ratio.append(dur / max(1e-6, n.duration * spq))

    events.sort(key=lambda e: e["t"])
    total_sec = max(e["t"] + e["dur"] for e in events)
    eff_bpm = ctx.bpm * params.tempo_scale
    stats = {
        "emotion": params.name,
        "n_notes": len(events),
        "duration_sec": round(total_sec, 2),
        "effective_bpm": round(eff_bpm, 1),
        "mean_velocity": round(sum(vels) / len(vels), 1),
        "velocity_spread": round(_std(vels), 1),
        "mean_artic_ratio": round(sum(durs_ratio) / len(durs_ratio), 3),
    }
    return {"events": events, "stats": stats}


def _std(xs):
    if len(xs) < 2:
        return 0.0
    m = sum(xs) / len(xs)
    return (sum((x - m) ** 2 for x in xs) / (len(xs) - 1)) ** 0.5
