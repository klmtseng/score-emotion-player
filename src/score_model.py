"""Parse MusicXML/MIDI into a flat internal Score the expressive engine can act on.

We use music21 for parsing because it exposes the score *markings* the KTH rules
need (dynamics, articulations, slurs, fermatas, tempo, metre) in one object model.

The internal representation is intentionally simple: a list of Note dataclasses in
score time (quarter-note "offset" units), plus a global ScoreContext. Everything the
performance engine needs is precomputed here (phrase membership, beat strength, etc.)
so performance.py is pure parameter math.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

import music21 as m21

# Dynamic marking -> nominal MIDI velocity (the *score-intended* loudness, before
# emotion scaling). Standard ~ppp..fff mapping used widely in MIDI rendering.
DYNAMIC_VELOCITY = {
    "ppp": 16, "pp": 33, "p": 49, "mp": 64,
    "mf": 80, "f": 96, "ff": 112, "fff": 126,
    "sf": 112, "sfz": 120, "fp": 96, "rf": 112, "rfz": 112,
}
DEFAULT_VELOCITY = 72  # mf-ish when no dynamic is written


@dataclass
class Note:
    offset: float          # onset in quarter lengths (score time)
    duration: float        # notated duration in quarter lengths
    pitch: int             # MIDI note number
    voice: int = 0
    # Score markings attached to / in force at this note:
    dynamic_vel: int = DEFAULT_VELOCITY   # from dynamics in force
    staccato: bool = False
    accent: bool = False
    tenuto: bool = False
    fermata: bool = False
    slur_start: bool = False
    slur_stop: bool = False
    beat_strength: float = 0.5            # 0..1, metric accent (downbeat = 1.0)
    phrase_id: int = 0                    # contiguous slur/phrase group index
    is_phrase_end: bool = False


@dataclass
class ScoreContext:
    bpm: float = 100.0                    # base tempo (quarter notes / min)
    quarter_per_bar: float = 4.0          # beats (quarter units) per measure
    title: str = "score"
    n_measures: int = 0


@dataclass
class Score:
    notes: List[Note] = field(default_factory=list)
    context: ScoreContext = field(default_factory=ScoreContext)

    @property
    def total_quarters(self) -> float:
        if not self.notes:
            return 0.0
        return max(n.offset + n.duration for n in self.notes)


def _base_velocity_for_dynamic(dyn: Optional[str]) -> int:
    if not dyn:
        return DEFAULT_VELOCITY
    return DYNAMIC_VELOCITY.get(dyn.lower(), DEFAULT_VELOCITY)


# Keywords used to recognise a solo (melody) part vs. the keyboard accompaniment.
_SOLO_KEYWORDS = ("violin", "viola", "cello", "violoncello", "flute", "oboe",
                  "clarinet", "voice", "vocal", "soprano", "alto", "tenor",
                  "trumpet", "solo", "vln", "vla", "小提", "中提", "大提", "獨奏",
                  "主旋", "melody")
_PIANO_KEYWORDS = ("piano", "keyboard", "klavier", "pf", "accomp", "鋼琴", "钢琴", "伴奏")


def _part_label(part) -> str:
    bits = [part.partName or "", part.partAbbreviation or ""]
    for instr in part.recurse().getElementsByClass(m21.instrument.Instrument):
        bits.append(instr.instrumentName or "")
    return " ".join(bits).lower()


def select_parts(s: "m21.stream.Score", mode: str = "all") -> "m21.stream.Score":
    """Return a score reduced to the requested parts.

    mode='all'    -> unchanged.
    mode='piano'  -> the keyboard accompaniment only, dropping the solo line.
        Strategy: if parts are labelled, keep piano-labelled parts and drop
        solo-labelled ones. If labels are missing/ambiguous (common in OMR
        output), fall back to dropping the TOP part (the soloist usually sits on
        the top staff) and keeping the rest; if there is only one part, keep it.
    """
    if mode == "all":
        return s
    parts = list(s.parts)
    if len(parts) <= 1:
        return s  # nothing to separate (e.g. a single merged OMR staff)

    labels = [_part_label(p) for p in parts]
    piano_idx = [i for i, l in enumerate(labels)
                 if any(k in l for k in _PIANO_KEYWORDS)]
    solo_idx = [i for i, l in enumerate(labels)
                if any(k in l for k in _SOLO_KEYWORDS)]

    if piano_idx:
        keep = piano_idx
    elif solo_idx:
        keep = [i for i in range(len(parts)) if i not in solo_idx]
    else:
        keep = list(range(1, len(parts)))  # drop the top staff (assumed solo)
    if not keep:
        keep = list(range(len(parts)))

    out = m21.stream.Score()
    if s.metadata:
        out.metadata = s.metadata
    # Carry score-level tempo / time signature so the kept part(s) keep the right
    # speed and metre (otherwise --part piano would default the tempo).
    for cls in (m21.tempo.MetronomeMark, m21.meter.TimeSignature):
        found = s.recurse().getElementsByClass(cls)
        if found:
            out.insert(0, found[0])
    for i in keep:
        out.insert(0, parts[i])
    return out


def load_score(path: str, parts_mode: str = "all") -> Score:
    """Load a MusicXML (.xml/.musicxml/.mxl) or MIDI (.mid) file into a Score.

    parts_mode='piano' keeps only the keyboard accompaniment (drops the soloist),
    for viola/violin + piano scores where you want just the piano to play along to.
    """
    s = m21.converter.parse(path)
    s = select_parts(s, parts_mode)
    return score_from_m21(s)


def concat_scores(scores: list) -> Score:
    """Concatenate several parsed Scores end-to-end (multi-page), shifting each
    page's notes by the cumulative duration of the pages before it. We merge at
    this internal level instead of re-exporting merged MusicXML, which avoids
    music21's fragile makeTies/makeRests on stitched OMR output."""
    scores = [s for s in scores if s.notes]
    if not scores:
        return Score()
    out = Score(context=scores[0].context)
    cum = 0.0
    for sc in scores:
        page_dur = sc.total_quarters
        for n in sc.notes:
            n.offset += cum
            out.notes.append(n)
        cum += page_dur
    out.notes.sort(key=lambda n: (n.offset, n.pitch))
    return out


def load_score_multi(paths, parts_mode: str = "all") -> Score:
    """Load one path or a list of page paths into a single Score."""
    if isinstance(paths, str):
        return load_score(paths, parts_mode)
    if len(paths) == 1:
        return load_score(paths[0], parts_mode)
    return concat_scores([load_score(p, parts_mode) for p in paths])


def score_from_m21(s: "m21.stream.Score") -> Score:
    ctx = ScoreContext()

    # Tempo
    mm = s.recurse().getElementsByClass(m21.tempo.MetronomeMark)
    for t in mm:
        if t.number:
            ctx.bpm = float(t.number)
            break

    # Time signature -> quarters per bar
    ts_iter = s.recurse().getElementsByClass(m21.meter.TimeSignature)
    for ts in ts_iter:
        ctx.quarter_per_bar = float(ts.barDuration.quarterLength)
        break

    md = s.metadata
    if md and md.title:
        ctx.title = md.title

    # Flatten with dynamics/spanners in context. .flatten() preserves offsets.
    flat = s.flatten()

    # Build a timeline of dynamic changes (offset -> velocity).
    dyn_changes = []
    for d in flat.getElementsByClass(m21.dynamics.Dynamic):
        dyn_changes.append((float(d.offset), _base_velocity_for_dynamic(d.value)))
    dyn_changes.sort()

    def velocity_at(offset: float) -> int:
        vel = DEFAULT_VELOCITY
        for off, v in dyn_changes:
            if off <= offset + 1e-6:
                vel = v
            else:
                break
        return vel

    # Slurs: map each note id to slur start/stop and a phrase group.
    slur_starts = set()
    slur_stops = set()
    note_to_phrase = {}
    phrase_counter = 0
    for sp in flat.spanners:
        if isinstance(sp, m21.spanner.Slur):
            elems = sp.getSpannedElements()
            if not elems:
                continue
            phrase_counter += 1
            for i, el in enumerate(elems):
                note_to_phrase[id(el)] = phrase_counter
            slur_starts.add(id(elems[0]))
            slur_stops.add(id(elems[-1]))

    notes: List[Note] = []
    measures = flat.getElementsByClass(m21.stream.Measure)
    ctx.n_measures = len(measures)

    for el in flat.notes:  # Note and Chord
        pitches = el.pitches if el.isChord else [el.pitch]
        offset = float(el.offset)
        dur = float(el.quarterLength)
        if dur <= 0:
            continue
        artic = {type(a).__name__.lower() for a in el.articulations}
        has_fermata = any(isinstance(e, m21.expressions.Fermata)
                          for e in el.expressions)
        # beat strength: music21 gives 1.0 on the downbeat, lower elsewhere
        try:
            bs = float(el.beatStrength) if el.beatStrength is not None else 0.5
        except m21.base.Music21Exception:
            bs = 0.5
        if bs != bs:  # NaN (e.g. OMR output without proper measure/metre context)
            bs = 0.5
        base_vel = velocity_at(offset)
        for p in pitches:
            notes.append(Note(
                offset=offset,
                duration=dur,
                pitch=int(p.midi),
                voice=int(getattr(el, "voice", 0) or 0),
                dynamic_vel=base_vel,
                staccato="staccato" in artic,
                accent="accent" in artic or "strongaccent" in artic,
                tenuto="tenuto" in artic,
                fermata=has_fermata,
                slur_start=id(el) in slur_starts,
                slur_stop=id(el) in slur_stops,
                beat_strength=bs,
                phrase_id=note_to_phrase.get(id(el), 0),
            ))

    notes.sort(key=lambda n: (n.offset, n.pitch))
    _mark_phrase_ends(notes, ctx)
    return Score(notes=notes, context=ctx)


def _mark_phrase_ends(notes: List[Note], ctx: ScoreContext) -> None:
    """Mark phrase-final notes. Prefer slur stops; otherwise fall back to the
    note before a rest-sized gap or a barline-aligned long note. This drives the
    KTH phrase-arch ritardando in performance.py."""
    if not notes:
        return
    for i, n in enumerate(notes):
        if n.slur_stop:
            n.is_phrase_end = True
    # Always treat the very last note as a phrase end (final ritardando).
    notes[-1].is_phrase_end = True
    # Heuristic phrase ends at large gaps when no slurs were present.
    if not any(n.phrase_id for n in notes):
        for i in range(len(notes) - 1):
            gap = notes[i + 1].offset - (notes[i].offset + notes[i].duration)
            if gap >= ctx.quarter_per_bar * 0.5:
                notes[i].is_phrase_end = True


# ---- Test-score generation (engine-independent verification, no OMR needed) ----

def make_demo_score_musicxml(path: str) -> str:
    """Write a small, marking-rich piano demo to MusicXML so the whole pipeline
    can be exercised without OMR. Contains dynamics, slurs, staccato, a fermata."""
    s = m21.stream.Score()
    part = m21.stream.Part()
    part.insert(0, m21.instrument.Piano())
    part.insert(0, m21.tempo.MetronomeMark(number=100))
    part.insert(0, m21.meter.TimeSignature("4/4"))

    # A simple 4-bar melody (C major) with expressive markings.
    pitches = ["C4", "E4", "G4", "C5",  "B4", "A4", "G4", "F4",
               "E4", "G4", "C5", "E5",  "D5", "C5", "B4", "C5"]
    durs =    [1, 1, 1, 1,  0.5, 0.5, 0.5, 0.5,  1, 1, 1, 1,  1, 1, 1, 1]
    m = m21.stream.Measure(number=1)
    m.append(m21.dynamics.Dynamic("mp"))
    count_in_measure = 0.0
    measure_no = 1
    for i, (pn, d) in enumerate(zip(pitches, durs)):
        n = m21.note.Note(pn, quarterLength=d)
        if i == 4:
            m.append(m21.dynamics.Dynamic("f"))
        if i in (5, 6):
            n.articulations.append(m21.articulations.Staccato())
        if i == len(pitches) - 1:
            n.expressions.append(m21.expressions.Fermata())
        m.append(n)
        count_in_measure += d
        if count_in_measure >= 4.0 and i != len(pitches) - 1:
            part.append(m)
            measure_no += 1
            m = m21.stream.Measure(number=measure_no)
            count_in_measure = 0.0
    part.append(m)

    # Add slurs over the first and third bars to define phrases.
    notes_flat = list(part.recurse().notes)
    if len(notes_flat) >= 8:
        part.insert(0, m21.spanner.Slur(notes_flat[0], notes_flat[3]))
        part.insert(0, m21.spanner.Slur(notes_flat[8], notes_flat[11]))

    s.insert(0, part)
    s.write("musicxml", fp=path)
    return path


if __name__ == "__main__":
    import sys
    p = sys.argv[1] if len(sys.argv) > 1 else "samples/demo.musicxml"
    make_demo_score_musicxml(p)
    sc = load_score(p)
    print(f"wrote+parsed {p}: {len(sc.notes)} notes, bpm={sc.context.bpm}, "
          f"{sc.context.n_measures} measures, {sc.total_quarters} quarters")
    ph = sum(1 for n in sc.notes if n.is_phrase_end)
    st = sum(1 for n in sc.notes if n.staccato)
    fe = sum(1 for n in sc.notes if n.fermata)
    print(f"  phrase-ends={ph} staccato={st} fermata={fe}")
