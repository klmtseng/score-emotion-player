"""Single instrument registry — the one source of truth for every instrument.

Replaces the dicts that used to live scattered across config.py (GM programs),
sfizz_path.py (SFZ paths) and orchestra.py (GM->name, pan). Anything that needs to
know about an instrument reads it from here, so adding/changing an instrument is a
data edit in one place.

Each Instrument declares:
  engine      -- "sfizz" (real samples via SSO) or "fluidsynth" (SoundFont/GM)
  family      -- strings | woodwinds | brass | keyboard | percussion
  gm_program  -- General MIDI program (for the fluidsynth path and as a nominal id)
  sfz         -- SFZ path relative to config.SSO_DIR (None for fluidsynth instruments)
  pan         -- constant-power pan position, -1 (left) .. +1 (right), seating-based
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Instrument:
    name: str
    engine: str
    family: str
    gm_program: int
    sfz: str = None
    pan: float = 0.0


_S = "Strings - Performance/"
_W = "Woodwinds - Performance/"
_B = "Brass - Performance/"
_P = "Percussion/"


def _sfz(name, family, gm, rel, pan):
    return Instrument(name, "sfizz", family, gm, rel, pan)


_LIST = [
    # --- keyboard (fluidsynth / SoundFont) ---
    Instrument("piano", "fluidsynth", "keyboard", 0, None, 0.0),
    # --- strings (solo) ---
    _sfz("violin",     "strings", 40, _S + "Violin Solo 1 Sustain.sfz", -0.55),
    _sfz("violin2",    "strings", 40, _S + "Violin Solo 2 Sustain.sfz", -0.30),
    _sfz("viola",      "strings", 41, _S + "Viola Solo Sustain.sfz",     0.15),
    _sfz("cello",      "strings", 42, _S + "Cello Solo Sustain.sfz",     0.42),
    _sfz("bass",       "strings", 43, _S + "Bass Solo Sustain.sfz",      0.52),
    _sfz("contrabass", "strings", 43, _S + "Bass Solo Sustain.sfz",      0.52),
    # --- strings (section) ---
    _sfz("violins",  "strings", 48, _S + "1st Violins Sustain.sfz", -0.55),
    _sfz("violins2", "strings", 48, _S + "2nd Violins Sustain.sfz", -0.30),
    _sfz("violas",   "strings", 48, _S + "Violas Sustain.sfz",       0.15),
    _sfz("celli",    "strings", 48, _S + "Celli Sustain.sfz",        0.42),
    _sfz("basses",   "strings", 48, _S + "Basses Sustain.sfz",       0.52),
    _sfz("strings",  "strings", 48, _S + "All Strings Sustain.sfz",  0.00),
    # --- woodwinds (solo) ---
    _sfz("flute",         "woodwinds", 73, _W + "Flute Solo 1 Sustain.sfz",     -0.12),
    _sfz("flute2",        "woodwinds", 73, _W + "Flute Solo 2 Sustain.sfz",     -0.12),
    _sfz("alto_flute",    "woodwinds", 73, _W + "Alto Flute Solo Sustain.sfz",  -0.12),
    _sfz("piccolo",       "woodwinds", 72, _W + "Piccolo Solo Sustain.sfz",     -0.12),
    _sfz("oboe",          "woodwinds", 68, _W + "Oboe Solo Sustain.sfz",         0.00),
    _sfz("cor_anglais",   "woodwinds", 69, _W + "Cor Anglais Solo Sustain.sfz",  0.00),
    _sfz("english_horn",  "woodwinds", 69, _W + "Cor Anglais Solo Sustain.sfz",  0.00),
    _sfz("clarinet",      "woodwinds", 71, _W + "Clarinet Solo Sustain.sfz",     0.12),
    _sfz("bass_clarinet", "woodwinds", 71, _W + "Bass Clarinet Solo Sustain.sfz",0.12),
    _sfz("bassoon",       "woodwinds", 70, _W + "Bassoon Solo Sustain.sfz",      0.18),
    _sfz("contrabassoon", "woodwinds", 70, _W + "Contrabassoon Solo Sustain.sfz",0.18),
    # --- woodwinds (section) ---
    _sfz("flutes",    "woodwinds", 73, _W + "Flutes Sustain.sfz",        -0.12),
    _sfz("oboes",     "woodwinds", 68, _W + "Oboes Sustain.sfz",          0.00),
    _sfz("clarinets", "woodwinds", 71, _W + "Clarinets Sustain.sfz",      0.12),
    _sfz("bassoons",  "woodwinds", 70, _W + "Bassoons Sustain.sfz",       0.18),
    _sfz("woodwinds", "woodwinds", 73, _W + "All Woodwinds Sustain.sfz",  0.00),
    # --- brass (solo) ---
    _sfz("trumpet",       "brass", 56, _B + "Trumpet Solo Sustain.sfz",       -0.18),
    _sfz("horn",          "brass", 60, _B + "Horn Solo Sustain.sfz",           0.28),
    _sfz("trombone",      "brass", 57, _B + "Tenor Trombone Solo Sustain.sfz", 0.32),
    _sfz("bass_trombone", "brass", 57, _B + "Bass Trombone Solo Sustain.sfz",  0.32),
    _sfz("tuba",          "brass", 58, _B + "Tuba Sustain.sfz",                0.38),
    # --- brass (section) ---
    _sfz("trumpets",  "brass", 56, _B + "Trumpets Sustain.sfz",  -0.18),
    _sfz("horns",     "brass", 60, _B + "Horns Sustain.sfz",      0.28),
    _sfz("trombones", "brass", 57, _B + "Trombones Sustain.sfz",  0.32),
    _sfz("brass",     "brass", 61, _B + "All Brass Sustain.sfz",  0.10),
    # --- harp & tuned percussion ---
    _sfz("harp",         "strings",    46, "Concert Harp.sfz",       -0.35),
    _sfz("celeste",      "percussion",  8, _P + "Celeste.sfz",        0.00),
    _sfz("glockenspiel", "percussion",  9, _P + "Glockenspiel.sfz",   0.00),
    _sfz("marimba",      "percussion", 12, _P + "Marimba Hits.sfz",   0.00),
    _sfz("chimes",       "percussion", 14, _P + "Chimes.sfz",         0.00),
    _sfz("crotales",     "percussion", 11, _P + "Crotales.sfz",       0.00),
]

REGISTRY = {ins.name: ins for ins in _LIST}

# GM program -> canonical instrument name, for mapping imported MIDI tracks.
# (Several instruments can share a GM program; this picks one canonical voice.)
GM_TO_NAME = {
    0: "piano",
    40: "violin", 41: "viola", 42: "cello", 43: "contrabass",
    44: "strings", 45: "strings", 48: "strings", 49: "strings", 50: "strings",
    51: "strings", 46: "harp",
    56: "trumpet", 57: "trombone", 58: "tuba", 60: "horn",
    61: "brass", 62: "brass", 63: "brass",
    68: "oboe", 69: "cor_anglais", 70: "bassoon", 71: "clarinet",
    72: "piccolo", 73: "flute", 74: "flute", 75: "flute",
    8: "celeste", 9: "glockenspiel", 11: "marimba", 12: "marimba", 14: "chimes",
}

# Keyword fallback (track names) -> instrument.
NAME_KEYWORDS = [
    ("piccolo", "piccolo"), ("flute", "flute"), ("oboe", "oboe"),
    ("clarinet", "clarinet"), ("bassoon", "bassoon"), ("horn", "horn"),
    ("trumpet", "trumpet"), ("trombone", "trombone"), ("tuba", "tuba"),
    ("harp", "harp"), ("violin", "violin"), ("viola", "viola"),
    ("cello", "cello"), ("celli", "celli"), ("continuo", "cello"),
    ("bass", "bass"), ("string", "strings"), ("piano", "piano"),
]


def get(name: str) -> Instrument:
    return REGISTRY[name]


def names() -> list:
    return list(REGISTRY.keys())


def sfizz_instruments() -> dict:
    """name -> sfz relative path, for the sfizz engine."""
    return {n: i.sfz for n, i in REGISTRY.items() if i.engine == "sfizz"}


def from_gm_program(prog: int, default: str = "strings") -> str:
    return GM_TO_NAME.get(prog, default)


def from_track_name(name: str):
    low = (name or "").lower()
    for kw, inst in NAME_KEYWORDS:
        if kw in low:
            return inst
    return None
