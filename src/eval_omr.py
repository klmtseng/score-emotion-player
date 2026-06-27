"""Explicit, reproducible OMR error measurement.

There is no trainable "loss function" here (we are not training the recogniser).
Instead we compute standard OMR *error metrics* by comparing a recognised score
against a known ground-truth score. This only works when ground truth exists, so
the controlled-experiment design is:

    clean MusicXML (ground truth)
        -> render to an image (verovio)            [we control this]
        -> OMR engine -> predicted MusicXML        [the stage we measure]
        -> compare predicted vs ground truth       [the number we report]

Metrics reported (all in [0,1] unless noted), measuring stage ① image->symbols:

  * note_count_gt / note_count_omr / count_ratio
  * pitch_SER  : Symbol Error Rate on the onset-ordered pitch sequence
                 = Levenshtein(GT, OMR) / len(GT). Lower is better. This is the
                 in-order insertion/deletion/substitution rate -- our SER proxy.
  * pitch_F1   : order-independent multiset precision/recall/F1 over MIDI pitches
                 (how much of the right *content* survived, ignoring order/timing).
  * onset_note_F1 : note-level F1 matching on (pitch, onset) with a beat tolerance
                 (stricter: rewards getting pitch AND rhythmic position right).

We deliberately keep these simple and transparent rather than reimplementing
TEDn/MV2H; they correlate with manual-correction effort and are enough to compare
engines and preprocessing choices on the same page.
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(__file__))

from score_model import load_score, make_demo_score_musicxml


# ---------- core metric helpers ----------

def _levenshtein(a, b):
    """Edit distance between two sequences (lists)."""
    n, m = len(a), len(b)
    if n == 0:
        return m
    if m == 0:
        return n
    prev = list(range(m + 1))
    for i in range(1, n + 1):
        cur = [i] + [0] * m
        ai = a[i - 1]
        for j in range(1, m + 1):
            cost = 0 if ai == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
        prev = cur
    return prev[m]


def _pitch_sequence(score):
    return [n.pitch for n in sorted(score.notes, key=lambda n: (n.offset, n.pitch))]


def _multiset_f1(gt, omr):
    from collections import Counter
    cg, co = Counter(gt), Counter(omr)
    tp = sum((cg & co).values())
    p = tp / len(omr) if omr else 0.0
    r = tp / len(gt) if gt else 0.0
    f1 = 2 * p * r / (p + r) if (p + r) else 0.0
    return p, r, f1


def _onset_note_f1(gt_score, omr_score, onset_tol=0.5):
    """Greedy match notes by equal pitch and |onset_gt - onset_omr| <= tol.
    Onsets are normalised to each score's own timeline length so the two are
    comparable even if OMR invented a different total duration."""
    def norm(score):
        notes = sorted(score.notes, key=lambda n: (n.offset, n.pitch))
        total = max((n.offset for n in notes), default=1.0) or 1.0
        return [(n.pitch, n.offset / total) for n in notes], total
    g, _ = norm(gt_score)
    o, _ = norm(omr_score)
    used = [False] * len(o)
    tol = onset_tol / max(1.0, max((n.offset for n in gt_score.notes), default=1.0))
    tp = 0
    for gp, gon in g:
        best, bestd = -1, 1e9
        for j, (op, oon) in enumerate(o):
            if used[j] or op != gp:
                continue
            d = abs(gon - oon)
            if d <= tol and d < bestd:
                best, bestd = j, d
        if best >= 0:
            used[best] = True
            tp += 1
    p = tp / len(o) if o else 0.0
    r = tp / len(g) if g else 0.0
    f1 = 2 * p * r / (p + r) if (p + r) else 0.0
    return p, r, f1


def evaluate(gt_musicxml: str, omr_musicxml: str) -> dict:
    gt = load_score(gt_musicxml)
    omr = load_score(omr_musicxml)
    gseq, oseq = _pitch_sequence(gt), _pitch_sequence(omr)
    ser = _levenshtein(gseq, oseq) / max(1, len(gseq))
    mp, mr, mf1 = _multiset_f1(gseq, oseq)
    op, orr, of1 = _onset_note_f1(gt, omr)
    return {
        "note_count_gt": len(gseq),
        "note_count_omr": len(oseq),
        "count_ratio": round(len(oseq) / max(1, len(gseq)), 3),
        "pitch_SER": round(ser, 3),
        "pitch_precision": round(mp, 3),
        "pitch_recall": round(mr, 3),
        "pitch_F1": round(mf1, 3),
        "onset_note_F1": round(of1, 3),
    }


def print_report(metrics: dict, title: str = "OMR error report"):
    print(f"=== {title} ===")
    print(f"  notes: GT={metrics['note_count_gt']}  OMR={metrics['note_count_omr']}"
          f"  (ratio {metrics['count_ratio']})")
    print(f"  pitch SER (lower=better) : {metrics['pitch_SER']}")
    print(f"  pitch content F1         : {metrics['pitch_F1']}"
          f"  (P {metrics['pitch_precision']} / R {metrics['pitch_recall']})")
    print(f"  note F1 w/ onset (strict): {metrics['onset_note_F1']}")


# ---------- controlled experiment: GT -> image -> OMR -> compare ----------

def render_musicxml_to_image(musicxml: str, png_path: str, scale: int = 40) -> str:
    import verovio
    import cairosvg
    tk = verovio.toolkit()
    tk.setOptions({"pageHeight": 2970, "pageWidth": 2100, "scale": scale,
                   "adjustPageHeight": True})
    tk.loadFile(musicxml)
    svg = tk.renderToSVG(1)
    cairosvg.svg2png(bytestring=svg.encode(), write_to=png_path,
                     output_width=2100, background_color="white")
    return png_path


def run_experiment(gt_musicxml: str, engine: str = "oemer", scanned: bool = False,
                   work_dir: str = None) -> dict:
    """Render GT to an image, OMR it, and measure the error. Returns metrics."""
    from ingest import resolve_inputs_to_musicxml
    work_dir = work_dir or tempfile.mkdtemp(prefix="omreval_")
    img = os.path.join(work_dir, "render.png")
    render_musicxml_to_image(gt_musicxml, img)
    omr_xml = resolve_inputs_to_musicxml([img], work_dir, scanned=scanned, engine=engine)
    return evaluate(gt_musicxml, omr_xml)


def make_dense_piano_gt(path: str) -> str:
    """Synthesise a dense two-staff (grand-staff-like) piano score with ground
    truth: right-hand melody+chords in eighths/sixteenths with accidentals, plus a
    left-hand broken-chord accompaniment. This is a *hard* OMR case (polyphony,
    two staves, ledger lines, accidentals) — the realistic stress test that the
    single-line demo is not."""
    import music21 as m21
    sc = m21.stream.Score()

    rh = m21.stream.Part(); rh.partName = "Piano RH"
    rh.insert(0, m21.instrument.Piano())
    rh.insert(0, m21.tempo.MetronomeMark(number=96))
    rh.insert(0, m21.meter.TimeSignature("4/4"))
    rh.insert(0, m21.dynamics.Dynamic("mf"))
    # 4 bars, mix of chords (downbeats) and sixteenth runs
    rh_events = [
        (["C5", "E5"], 1.0), ("D5", 0.5), ("E5", 0.5), ("F5", 0.25), ("E5", 0.25),
        ("D5", 0.25), ("C5", 0.25),                                   # bar 1
        (["B4", "D5"], 1.0), ("C5", 0.5), ("A4", 0.5), ("G4", 1.0),   # bar 2
        ("F#4", 0.5), ("G4", 0.5), (["A4", "C5"], 1.0), ("B4", 0.5),
        ("D5", 0.5),                                                  # bar 3
        (["C5", "E5", "G5"], 2.0), (["G4", "C5"], 2.0),               # bar 4
    ]
    for pitches, dur in rh_events:
        if isinstance(pitches, list):
            rh.append(m21.chord.Chord(pitches, quarterLength=dur))
        else:
            rh.append(m21.note.Note(pitches, quarterLength=dur))

    lh = m21.stream.Part(); lh.partName = "Piano LH"
    lh.insert(0, m21.instrument.Piano())
    lh.insert(0, m21.clef.BassClef())
    # broken-chord (Alberti-ish) accompaniment in eighths, 4 bars
    lh_roots = [["C3", "G3", "E3", "G3"], ["G2", "G3", "B3", "G3"],
                ["A2", "E3", "A3", "E3"], ["C3", "G3", "E3", "C4"]]
    for bar in lh_roots:
        for p in bar:
            lh.append(m21.note.Note(p, quarterLength=0.5))

    sc.insert(0, rh)
    sc.insert(0, lh)
    sc.write("musicxml", fp=path)
    return path


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Measure OMR error against ground truth.")
    ap.add_argument("--gt", help="ground-truth MusicXML")
    ap.add_argument("--omr", help="recognised MusicXML to compare against --gt")
    ap.add_argument("--experiment", action="store_true",
                    help="render --gt to image, run OMR, then measure (needs OMR engine)")
    ap.add_argument("--engine", default="oemer")
    ap.add_argument("--scanned", action="store_true")
    ap.add_argument("--make-demo", metavar="PATH",
                    help="write the built-in single-line demo ground-truth and exit")
    ap.add_argument("--make-dense", metavar="PATH",
                    help="write the built-in DENSE two-staff piano ground-truth and exit")
    args = ap.parse_args()

    if args.make_demo:
        make_demo_score_musicxml(args.make_demo)
        print("wrote demo GT:", args.make_demo)
    elif args.make_dense:
        make_dense_piano_gt(args.make_dense)
        print("wrote dense piano GT:", args.make_dense)
    elif args.experiment:
        m = run_experiment(args.gt, engine=args.engine, scanned=args.scanned)
        print_report(m, f"{args.engine} on {os.path.basename(args.gt)}")
    elif args.gt and args.omr:
        print_report(evaluate(args.gt, args.omr),
                     f"{os.path.basename(args.omr)} vs {os.path.basename(args.gt)}")
    else:
        ap.error("use --make-demo, or --gt+--omr, or --gt+--experiment")
