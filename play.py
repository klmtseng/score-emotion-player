#!/usr/bin/env python3
"""score-emotion-player — read a PDF/MusicXML score and perform it with emotion.

Examples:
    python3 play.py samples/demo.musicxml --from-musicxml --emotion sad
    python3 play.py score.pdf --emotion happy
    python3 play.py page1.png page2.png --emotion tender   # multi-image score
    python3 play.py photo.jpg --scanned --emotion calm      # phone photo / scan
    python3 play.py score.pdf --valence 0.6 --arousal -0.3   # raw V-A
    python3 play.py --list-emotions
"""
import argparse
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from config import OUT_DIR
import emotion as emo
from ingest import resolve_inputs_to_musicxml
from score_model import load_score_multi
from performance import render_performance
from render import render_all


def main():
    ap = argparse.ArgumentParser(description="Read a score and perform it with emotion.")
    ap.add_argument("input", nargs="*",
                    help="score input: a .musicxml/.mid, a .pdf, or one or more "
                         "images (png/jpg/jpeg/tif/bmp/webp/gif/ppm/pgm). "
                         "Multiple images are merged as consecutive pages.")
    ap.add_argument("--emotion", "-e", help="named preset (see --list-emotions)")
    ap.add_argument("--valence", type=float, help="raw valence in [-1,1] (overrides preset axis)")
    ap.add_argument("--arousal", type=float, help="raw arousal in [-1,1] (overrides preset axis)")
    ap.add_argument("--from-musicxml", action="store_true",
                    help="treat input as MusicXML/MIDI and skip OMR")
    ap.add_argument("--scanned", action="store_true",
                    help="preprocess input as a scanned/photographed score before OMR")
    ap.add_argument("--engine", default="oemer", choices=["oemer", "homr", "audiveris"],
                    help="OMR engine. homr (transformer) is much more accurate than "
                         "oemer on the benchmark; both run on this CPU.")
    ap.add_argument("--part", default="all", choices=["all", "piano"],
                    help="'piano' keeps only the keyboard accompaniment (drops the "
                         "soloist) — for viola/violin + piano accompaniment playback")
    ap.add_argument("--instrument", default="piano",
                    help="render timbre: piano/violin/viola/cello/flute/... (GM program)")
    ap.add_argument("--soundfont", default=None,
                    help="SoundFont: 'generaluser' (default, richer) / 'fluidr3', or a .sf2 path")
    ap.add_argument("--sustain", action="store_true",
                    help="hold the damper pedal — warmer, less choppy (piano/strings)")
    ap.add_argument("--no-reverb", action="store_true", help="disable hall reverb")
    ap.add_argument("--no-expressive", action="store_true",
                    help="disable bowed-string CC automation (vibrato/bow swell)")
    ap.add_argument("--out-dir", default=OUT_DIR)
    ap.add_argument("--keep-intermediates", action="store_true",
                    help="keep the intermediate WAV and a copy of the MusicXML")
    ap.add_argument("--list-emotions", action="store_true")
    args = ap.parse_args()

    if args.list_emotions:
        for e in emo.list_emotions():
            print(emo.summarize(emo.get_params(emotion=e)))
        return 0

    if not args.input:
        ap.error("an input score is required (or use --list-emotions)")
    if not args.emotion and args.valence is None and args.arousal is None:
        args.emotion = "neutral"

    params = emo.get_params(emotion=args.emotion,
                            valence=args.valence, arousal=args.arousal)

    os.makedirs(args.out_dir, exist_ok=True)
    work_dir = tempfile.mkdtemp(prefix="omr_")

    print(f"[1/4] resolving score: {', '.join(args.input)}")
    musicxml = resolve_inputs_to_musicxml(
        args.input, work_dir, from_musicxml=args.from_musicxml,
        scanned=args.scanned, engine=args.engine,
    )
    print(f"      -> {musicxml}")

    print("[2/4] parsing score markings")
    score = load_score_multi(musicxml, parts_mode=args.part)
    note_what = "piano-accompaniment notes" if args.part == "piano" else "notes"
    print(f"      {len(score.notes)} {note_what}, base bpm={score.context.bpm}")

    print(f"[3/4] applying expression: {emo.summarize(params)}")
    perf = render_performance(score, params)
    s = perf["stats"]
    print(f"      eff.bpm={s['effective_bpm']} mean_vel={s['mean_velocity']} "
          f"vel_spread={s['velocity_spread']} artic_ratio={s['mean_artic_ratio']} "
          f"dur={s['duration_sec']}s")

    base = os.path.splitext(os.path.basename(args.input[0]))[0]
    stem = os.path.join(args.out_dir, f"{base}_{params.name.replace('*','va')}")
    print("[4/4] rendering MIDI + MP3")
    from config import SOUNDFONTS
    import instruments
    sf = args.soundfont
    if sf in SOUNDFONTS:
        sf = SOUNDFONTS[sf]
    _inst = instruments.REGISTRY.get(args.instrument.lower())
    program = _inst.gm_program if _inst else 0
    expressive = False if args.no_expressive else None  # None = auto for strings
    out = render_all(perf["events"], stem, keep_wav=args.keep_intermediates,
                     soundfont=sf, reverb=not args.no_reverb, sustain=args.sustain,
                     program=program, expressive=expressive)
    print(f"  MIDI: {out['midi']}")
    print(f"  MP3 : {out['mp3']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
