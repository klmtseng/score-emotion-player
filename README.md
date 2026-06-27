# score-emotion-player

**Turn a musical score into an *expressively performed* audio render — on commodity,
CPU-only, headless hardware.** Upload a PDF / image / MusicXML / MIDI; the system reads it
(Optical Music Recognition), then *performs* it with emotion — shaping tempo, dynamics,
articulation, and ensemble balance from a rule-based model instead of playing flat MIDI.

> **Honest framing.** This is a working engineering case study, **not** a novelty-claiming
> paper. It does one thing well (expressive, emotion-shaped playback) and is candid about a
> ceiling it hits (free sampled strings stay somewhat mechanical — a *recorded-material* limit,
> not a code limit). Full write-up: **[`TECHNICAL_REPORT.md`](TECHNICAL_REPORT.md)** and the
> arXiv-style **[`paper/report.pdf`](paper/report.pdf)**.

## What it does

```
score (pdf / image / MusicXML / MIDI)
   │  OMR (oemer | homr | Audiveris)            ← reads the notes
   ▼
internal Score  ──►  emotion engine (Valence-Arousal → KTH / Bresin-Friberg rules)
   │                                             ← decides how to play it
   ▼
expressive events  ──►  FluidSynth (piano/GM)  or  sfizz + 43-instrument orchestra
   │                                             ← + a 2-layer emotion-driven "conductor"
   ▼
MP3 + MIDI
```

- **Emotion, measurably.** The same score under different emotions produces *statistically*
  different tempo / dynamics / articulation (e.g. *sad* = slower, softer, more legato).
- **Three OMR engines**, with an accuracy harness (`src/eval_omr.py`): homr for clean single
  lines, **Audiveris** for dense printed piano.
- **Orchestra + conductor.** 43 sampled instruments; a two-layer conductor gives shared phrase
  rubato and time-varying voice balance so the ensemble breathes together.
- **Auto-accompaniment & auto-orchestration** from a bare melody.

## Hear it — `examples/`

Public-domain demo renders (Bach, Mozart) backing the report's figures, with an index in
[`examples/MANIFEST.md`](examples/MANIFEST.md). Notable A/B pairs:

- `demo_happy.mp3` / `demo_sad.mp3` / `demo_tense.mp3` — the same phrase, three emotions.
- `brandenburg1_MIX2.mp3` (static) vs `brandenburg1_CONDUCTOR.mp3` (conductor on).
- `vln_SSO.mp3` vs `vln_VPO.mp3` — two free libraries, the same ceiling.
- `vln_RAVE_input.mp3` vs `vln_RAVE_output.mp3` — neural timbre-transfer makes it *worse*.

## Install & run

The machine target is deliberately humble: **no GPU, no AVX2, no sudo, no venv.**

```bash
# 1. Python deps (user site — no venv/root needed on the dev machine)
pip install --user --break-system-packages -r requirements.txt

# 2. Large sample libraries are NOT bundled (size + licence). Fetch them:
bash scripts/setup_assets.sh        # prints/automates the downloads; see NOTICE.md

# 3. Run — expressive piano playback from a clean MusicXML
python3 play.py samples/demo.musicxml --from-musicxml --emotion sad

# OMR a printed score (best engine for dense print) → expressive render
python3 play.py score.pdf --engine audiveris --emotion tender

# multi-track orchestral render with the conductor
python3 src/orchestra.py samples/orchestra/score-1.mid --emotion tender -o out/orchestra
```

More commands in [`ARCHITECTURE.md`](ARCHITECTURE.md) §10. Architecture map: `ARCHITECTURE.md`;
chronological build log: `PROGRESS.md`; rules & gotchas: `CLAUDE.md`.

## Licensing — please read

This repository is MIT-licensed **for its code only**. It does **not** redistribute the sample
libraries, OMR engines, or any copyrighted music. Every licence and attribution is recorded in
**[`NOTICE.md`](NOTICE.md)** — including the required **Salamander Grand Piano (CC-BY 3.0,
Alexander Holm)** credit, the **Sonatina SSO (CC0)** and other sample-library terms, the OMR
engines' licences, and a list of copyrighted material that was encountered during development and
deliberately **excluded** from this repo. All included scores and demo audio derive from
**public-domain** compositions (Bach, Mozart) via the Mutopia Project.

> Project policy: render and publish audio from **public-domain compositions only**; check the
> copyright status of any supplied score before generating or sharing audio.

## Status

Paused at an honest ceiling: free samples + headless + this CPU reach a mechanical-timbre limit
set by the recorded material, not the code. Crossing it needs out-of-box resources (commercial
sample libraries in a DAW, or a GPU for neural synthesis). The `render_engine` dispatcher is
built to slot those in without changing the rest of the pipeline. See `TECHNICAL_REPORT.md` §5–6.

---

*A note on the PDF:* `paper/report.pdf` is built headlessly from `paper/report.md` via
`python3 paper/build_pdf.py` (python-markdown → WeasyPrint; no LaTeX required). A true arXiv
LaTeX submission would run `pandoc paper/report.md -o report.tex` on a LaTeX-equipped machine.
