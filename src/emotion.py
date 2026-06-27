"""Emotion -> expressive performance parameters.

The control surface the user picks (a named preset OR raw valence/arousal) is
reduced to a single `ExpressionParams` struct. performance.py consumes only this
struct, so the mapping research lives entirely here.

Grounding: the parameter directions and rough magnitudes follow Bresin & Friberg
(2011) "Emotion rendering in music: Range and characteristic values of seven
musical variables" and the KTH rule system (Friberg, Bresin, Sundberg 2006). We
implement the variables that one GM piano timbre can express:

    tempo, sound level (dynamics), articulation, phrasing (rubato), attack.

Two variables from their set are intentionally NOT manipulated in v1 because they
would change the *identity* of the piece on a single-timbre piano: register
(transposition) and timbre (instrument/brightness). Documented as a parking-lot item.

Axes (each in [-1, 1]):
    valence  -- negative = sad/tense, positive = happy/tender
    arousal  -- negative = calm/slow, positive = excited/fast
"""
from __future__ import annotations

import os
from dataclasses import dataclass

import yaml

from config import PRESETS


@dataclass
class ExpressionParams:
    valence: float
    arousal: float
    name: str = "custom"

    # --- derived performance controls ---
    tempo_scale: float = 1.0      # multiply base BPM
    dyn_offset: float = 0.0       # add to every note's velocity
    dyn_range_scale: float = 1.0  # scale velocity deviation from the mean (contrast)
    articulation: float = 0.85    # duration multiplier: 1.0 legato .. ~0.5 staccato
    accent_boost: float = 6.0     # extra velocity on accented / strong-beat notes
    timing_noise_sd: float = 0.010   # micro-timing jitter, seconds (KTH perf. noise)
    rubato_depth: float = 0.12    # phrase-arch tempo modulation depth (0..~0.3)
    final_ritard: float = 0.15    # extra slowdown on the final phrase (0..~0.3)


def _clamp(x, lo, hi):
    return max(lo, min(hi, x))


def params_from_va(valence: float, arousal: float, name: str = "custom") -> ExpressionParams:
    """Pure Valence-Arousal -> ExpressionParams derivation (no overrides).

    Arousal mainly drives energy (tempo, loudness, dynamic contrast, attack,
    shortness of articulation). Valence mainly shades articulation toward legato
    when negative and adds rubato/ritardando to negative-low-arousal (sad) moods.
    """
    v = _clamp(valence, -1.0, 1.0)
    a = _clamp(arousal, -1.0, 1.0)

    p = ExpressionParams(valence=v, arousal=a, name=name)

    # Tempo: faster with arousal. ~0.65x .. ~1.40x.
    p.tempo_scale = _clamp(1.0 + 0.38 * a, 0.6, 1.45)

    # Loudness: louder with arousal; a touch louder for positive valence.
    p.dyn_offset = 22.0 * a + 4.0 * v

    # Dynamic contrast widens with arousal (excited playing is more "shaped").
    p.dyn_range_scale = _clamp(1.0 + 0.55 * a, 0.5, 1.7)

    # Articulation: high arousal -> shorter (staccato/marcato); low arousal and
    # negative valence -> legato. art ~ 0.55 (excited) .. ~1.0 (calm/sad).
    p.articulation = _clamp(0.80 - 0.24 * a - 0.06 * (-v), 0.45, 1.02)

    # Attack sharpness: accents punch more at high arousal.
    p.accent_boost = _clamp(6.0 + 8.0 * max(0.0, a), 2.0, 16.0)

    # Micro-timing jitter: a bit more at high arousal (agitation), small overall.
    p.timing_noise_sd = _clamp(0.008 + 0.006 * max(0.0, a), 0.004, 0.020)

    # Rubato + final ritardando: expressive slow moods (low arousal, esp. sad)
    # bend time more.
    p.rubato_depth = _clamp(0.12 - 0.06 * a + 0.04 * (-v), 0.04, 0.30)
    p.final_ritard = _clamp(0.15 - 0.09 * a + 0.05 * (-v), 0.05, 0.32)

    return p


def _load_presets() -> dict:
    if not os.path.exists(PRESETS):
        return {}
    with open(PRESETS) as f:
        return yaml.safe_load(f) or {}


def list_emotions() -> list:
    return sorted(_load_presets().keys())


def get_params(emotion: str = None, valence: float = None,
               arousal: float = None) -> ExpressionParams:
    """Resolve the user's choice into ExpressionParams.

    Priority: explicit valence/arousal floats (pure derivation) override a named
    preset's coordinates; a named preset additionally applies its curated overrides.
    """
    presets = _load_presets()
    name = "custom"
    base_v, base_a = 0.0, 0.0
    overrides = {}

    if emotion:
        key = emotion.lower()
        if key not in presets:
            raise ValueError(
                f"Unknown emotion '{emotion}'. Known: {', '.join(sorted(presets))}"
            )
        spec = presets[key]
        base_v = float(spec.get("valence", 0.0))
        base_a = float(spec.get("arousal", 0.0))
        overrides = dict(spec.get("overrides", {}) or {})
        name = key

    if valence is not None:
        base_v = float(valence)
        name = "custom" if not emotion else f"{emotion}*"
    if arousal is not None:
        base_a = float(arousal)
        name = "custom" if not emotion else f"{emotion}*"

    p = params_from_va(base_v, base_a, name=name)

    # Curated per-emotion overrides (only when a raw axis wasn't forced).
    for k, val in overrides.items():
        if hasattr(p, k):
            setattr(p, k, float(val))
    return p


def summarize(p: ExpressionParams) -> str:
    return (f"[{p.name}] V={p.valence:+.2f} A={p.arousal:+.2f} | "
            f"tempo×{p.tempo_scale:.2f} dyn{p.dyn_offset:+.0f}(range×{p.dyn_range_scale:.2f}) "
            f"artic={p.articulation:.2f} rubato={p.rubato_depth:.2f} "
            f"ritard={p.final_ritard:.2f} jitter={p.timing_noise_sd*1000:.0f}ms")


if __name__ == "__main__":
    for e in list_emotions():
        print(summarize(get_params(emotion=e)))
