# Expressive Score-to-Audio on Commodity CPU Hardware: A Reproducible Case Study, Including Its Ceiling

**A technical report / engineering case study.** klmtseng, 2026.

> **Framing — read this first.** This is an honest engineering case study, **not** a
> novelty-claiming research paper. It documents a working system that turns a musical
> score into an *expressively performed* audio render, the design decisions behind it,
> the measurements that back those decisions, and — importantly — a **negative result**:
> the quality ceiling we hit and *why* it is a data problem, not a code problem. Every
> quantitative claim below ties to a script in this repo so it can be reproduced.

---

## Abstract

We built a local, headless, CPU-only pipeline that ingests a musical score (PDF, image,
MusicXML, or MIDI), recognises it (Optical Music Recognition, OMR), and *performs* it with
emotional expression — shaping tempo, dynamics, articulation, and ensemble balance from a
rule-based model rather than playing flat quantised MIDI. The expressive engine is grounded
in the **KTH rule system** and **Bresin & Friberg's** mapping of emotion to musical variables
over a Valence–Arousal plane; the system extends to a 43-instrument sampled orchestra driven
by a two-layer "conductor." We report measured results for (i) emotional differentiation
(same score, different emotions → statistically distinct performances), (ii) OMR accuracy
across three engines on simple and dense scores, and (iii) a systematic attempt to cross the
"organic-feel" timbre ceiling using articulation modelling and two neural approaches
(MIDI-DDSP, RAVE). The headline negative finding: on free sample libraries and commodity CPU
hardware, sampled-string realism is bounded by the **recorded material** — number of velocity
layers, absence of true legato transitions, no real players — and not by the performance model,
the synthesis code, or the sample rate. We document the system honestly as an *expressive
sketch / sight-reading / practice-accompaniment* tool, and identify exactly what out-of-box
resources (commercial libraries, or a GPU for neural synthesis) would be required to go further.

---

## 1. Introduction and goal

The original goal was concrete: upload a PDF score, have the computer read it, and play it
back **musically** — not as a metronomic MIDI dump, but with the kind of tempo rubato and
dynamic shaping a human performer applies. A secondary, real-world motivation: providing a
child learning the viola with an expressive piano or ensemble *accompaniment* to practise
against.

Two hard constraints shaped every decision:

1. **Hardware.** The development machine is a 2012-era Intel i5-3210M (Ivy Bridge): **no AVX2,
   no FMA, no GPU**, 16 GB RAM. This rules out GPU-accelerated deep-learning performance models
   and makes heavy neural inference slow.
2. **Headless, zero-sudo, free.** The whole pipeline runs offline with no system audio server
   and (almost) no root, using only free/open assets.

Within those constraints the system grew well past the original brief: auto-accompaniment from
a bare melody, auto-orchestration, a 43-instrument sampled orchestra, scanning a full score into
an orchestral render, and a two-layer emotion-driven conductor. This report distils the
architecture (full map in [`ARCHITECTURE.md`](ARCHITECTURE.md)) and the chronological build log
([`PROGRESS.md`](PROGRESS.md)) into a self-contained account, with emphasis on what we *measured*
and where the approach *stops working*.

---

## 2. System

### 2.1 Pipeline

```
score (pdf / image / MusicXML / MIDI)
   │  ingest.py        OMR: oemer | homr | Audiveris   (pass-through for xml/mid)
   ▼
MusicXML / MIDI
   │  score_model.py   → internal Score (notes + dynamics / articulation / slurs / fermata)
   ▼
Score
   │  emotion.py       (Valence-Arousal → ExpressionParams)
   │  performance.py   (KTH / Bresin-Friberg rules → per-note onset, duration, velocity)
   ▼
events = [{t, dur, pitch, vel, chan}]      (absolute seconds; expression baked in)
   │
   ├── render.py + synth.py   → MIDI + FluidSynth (piano / GM SoundFont) → WAV → MP3
   └── sfizz_path.py          → MIDI w/ CC1 dynamics → sfizz + sampled orchestra → WAV → MP3
                                 (orchestra.py drives this per-track for multi-part scores)
```

`play.py` wires score → emotion → render. `accompany.py` (melody → accompaniment),
`orchestrate.py` (melody → orchestral arrangement), and `orchestra.py` (multi-track render)
are sibling entry points.

### 2.2 Instrument registry and engine dispatch

A single registry (`src/instruments.py`) is the source of truth for all 44 instruments:
`name → {engine, family, gm_program, sfz, pan}`. A dispatcher (`src/render_engine.py`,
`render_part_to_wav`) routes each part to **sfizz** (sampled libraries) or **FluidSynth**
(SoundFont/GM) by the instrument's `engine` field. This is the single place engines are
chosen, so a mixed piano-plus-sampled-strings score renders through one code path, and a
future commercial library or neural synth slots in here without touching callers.

### 2.3 Emotion engine

Emotion → performance parameters is **rule-based and deterministic**, deliberately *not* deep
learning (the hardware forbids it, and rules are inspectable). The mapping follows:

- the **KTH rule system / Director Musices** (Friberg, Bresin, Sundberg) for performance rules
  (phrase arches, final ritardando, metric and marked accents, articulation); and
- **Bresin & Friberg (2011)**, "Emotion rendering in music: range and characteristic values of
  seven musical variables," for the *values* — tempo, sound level, articulation, phrasing,
  register, timbre, attack — placed over **Russell's Valence–Arousal** plane.

`emotion.py` derives an `ExpressionParams` object (tempo scale, dynamic range, articulation
ratio, rubato depth, final-ritard amount, …) from either a named preset (7 presets in
`presets/emotions.yaml`) or continuous `--valence/--arousal`. `performance.py` applies these to
produce per-note `(onset_s, dur_s, vel)` and a statistics dict for objective A/B comparison.

**Acceptance is statistical, not subjective.** The same score under different emotions must
produce *measurably* different tempo / dynamics / articulation, summarised in §3.1.

---

## 3. Measurements

### 3.1 Emotional differentiation (the core claim)

Same input (`samples/demo.musicxml`, a 4-bar engraved phrase with dynamics, slurs, staccato,
and a fermata), three emotions, via `performance.py`'s statistics output:

| emotion | effective BPM | mean velocity | velocity spread | articulation ratio | duration |
|---|---|---|---|---|---|
| happy | 122.8 | 109.4 | 19.3 | 0.742 | 7.46 s |
| sad   | 77.2  | 62.3  | 10.8 | 0.917 | 12.63 s |
| tense | 130.4 | 109.3 | 20.3 | 0.625 | 7.13 s |

The directions match the intended phenomenology: **sad** = slow / soft / legato (high
articulation ratio = more sustained) / long; **happy** = fast / bright / lighter;
**tense** = fastest / most clipped (lowest articulation ratio) / widest dynamics / most jitter.
This is the "play it with emotion, measurably" result. *Reproduce:* render the demo under each
emotion and read the stats dict (see [`README.md`](README.md) run commands; audio in
`examples/demo_{happy,sad,tense}.mp3`).

### 3.2 OMR engine benchmark

OMR accuracy is measured explicitly (not as a training loss) by `src/eval_omr.py`: a
ground-truth MusicXML is rendered to an image, fed through an OMR engine, and the recognised
output is compared to ground truth, reporting pitch **SER** (symbol error rate, lower is
better), pitch multiset **F1**, and strict **note F1** (pitch *and* onset).

**Simple single-line score** (16-note demo):

| engine | notes | pitch SER ↓ | pitch F1 | strict note F1 |
|---|---|---|---|---|
| oemer | 10 | 0.50 | 0.62 | 0.00 |
| **homr** | **16** | **0.00** | **1.00** | **1.00** |

**Dense two-staff piano** (42-note ground truth):

| engine | notes (recall) | pitch SER ↓ | pitch F1 | strict note F1 | speed |
|---|---|---|---|---|---|
| oemer | 33 (.79) | 0.714 | 0.64 | 0.293 | ~14 min |
| homr | 42 (1.0) | 0.619 | 0.405 | 0.381 | few min |
| **Audiveris** | 40 (.95) | **0.048** | **0.976** | **0.634** | **~19 s** |

**Takeaway — the best engine depends on score complexity.** homr (TrOMR transformer) is perfect
on a clean single line but, on dense grand-staff piano, gets note *count* right while getting
*pitches* wrong (F1 0.41). Audiveris dominates dense printed scores in both accuracy and speed.
All three are wired as `--engine`. A practical corollary observed throughout: when a clean
symbolic source (MusicXML/MIDI) exists, **prefer it over OMR** for faithful playback —
OMR pitch errors, not the expressive model, are what make a virtuosic OMR'd score "not sound
like it."

---

## 4. The conductor (making an ensemble breathe)

Equal-weight summing of independently-rendered parts sounds flat and unsynchronised. Two
emotion-driven layers fix this, both reading the *same* `ExpressionParams` as the solo engine:

- **Layer A — shared timing & dynamics** (`src/expression.py`). Phrase ends are detected from
  melodic gaps; `time_warp_map` produces **one** tempo curve (broadening into phrase ends plus a
  final ritardando) that is applied to **every** part's notes, so the ensemble stays together
  while it rubatos. A master per-phrase dynamic arch is applied to the mix. The emotion's
  `rubato_depth`, `final_ritard`, `tempo_scale`, and `dyn_range_scale` drive the shape.

- **Layer B — time-varying voice balance** (`src/conductor.py`). Per ~1.2 s window, each part is
  scored for **melodic salience** (z-scored pitch height 0.7 + rhythmic activity 0.3). The lead
  is the most salient non-bass part (gain ≈ 1.5); low-register parts anchor as foundation
  (≈ 1.35); inner voices recede (≈ 0.72). The result is a smoothed per-part gain envelope — the
  "lead" glides between instruments over time while the bass holds. `orchestra.py` multiplies each
  stem by its curve before the role-based, constant-power-panned streaming mix.

Layer B is also the time-varying control surface a future *human* conductor (sliders, or webcam
gesture) would write to — auto-conducting as the default, user override on top.

*Hear it:* `examples/brandenburg1_MIX2.mp3` (static balance) versus
`examples/brandenburg1_CONDUCTOR.mp3` (Layer A+B active), same Bach Brandenburg No. 1 source.

---

## 5. The organic-feel ceiling (negative results)

Even with the full conductor + emotion + articulation stack, sampled strings still sound
*mechanical* compared with a real recording. We investigated this systematically, trying — in
order — to close the gap **within** the free + headless + this-CPU box. All four attempts and
their outcomes:

1. **Articulation modelling** — legato/staccato keyswitches via SSO KS patches
   (`sfizz_path.write_articulated_midi`). *Modest* improvement; still mechanical.

2. **MIDI-DDSP** (pretrained neural instruments, 2022). A useful positive sub-finding: despite
   no AVX2, **both TensorFlow 2.21 and PyTorch 2.10 run on this CPU** (basic ops verified). But
   MIDI-DDSP itself is an *abandoned* package; its frozen dependency chain
   (`imp` → `crepe`/`pkg_resources` → `llvmlite`/distutils) fails to build even inside a
   `uv`-provisioned Python 3.10 environment. **Environment-blocked** — the rot is the package,
   not the machine.

3. **RAVE** neural timbre-transfer (a pretrained `.ts` model, ~144 MB, via `torch.jit.load`).
   Runs **faster than real time** on this CPU (13.4 s to process 38 s of audio — a strong datapoint
   that *lightweight* neural inference is viable here). But the output quality is **worse**: RAVE
   is a compression VAE, so it adds artefacts/blur rather than hi-fi realism. **Rejected.**

4. **Virtual Playing Orchestra** (VPO, ~603 MB free SFZ, drop-in on sfizz). By ear, **≈ SSO** —
   no meaningful gain.

> *Hear the ceiling:* `examples/vln_SSO.mp3` vs `examples/vln_VPO.mp3` (two free libraries,
> indistinguishable in realism); `examples/vln_RAVE_input.mp3` vs `examples/vln_RAVE_output.mp3`
> (neural transfer makes it *worse*).

**Conclusion.** Within free samples + headless + commodity CPU, the mechanical-timbre ceiling is
reached, and the binding constraint is the **recorded material** — few velocity layers, no true
legato transitions, no real players — *not* our performance model, our synthesis code, or the
sample rate. The performance-modelling layer (emotion, rubato, dynamics, articulation, conductor)
does its job; it cannot manufacture sample data that was never recorded.

---

## 6. Limitations and honest niche

- The system is an **expressive sketch / sight-reading / practice-accompaniment** tool. It is
  *not* a substitute for a real-orchestra recording, and this report does not claim it is.
- Realism is **OMR-bound** when scanning printed scores: faithful playback needs a clean symbolic
  source (or Audiveris on clean dense print). Tempo markings are rarely recovered by OMR.
- The emotion model is rule-based and **deterministic** by design — expressive *range* is bounded
  by the rules, not learned from performance corpora (a deliberate trade for inspectability and
  CPU-friendliness).
- Crossing the timbre ceiling requires **out-of-box resources**: commercial sample libraries in a
  DAW (paid), or a GPU for neural synthesis/training, or real recordings. The `render_engine`
  dispatcher is designed to slot any of these in later without changing the rest of the pipeline.

---

## 7. Reproducibility

- **Machine:** Intel i5-3210M (no AVX2/FMA, no GPU), 16 GB RAM, Ubuntu.
- **No venv / no sudo:** packages install to the user site via
  `pip install --user --break-system-packages`; an old/pinned Python is obtained without root via
  `uv venv --python 3.10`.
- **Headless FluidSynth (no system fluidsynth, no sudo):** `src/synth.py` preloads every `.so` in
  pygame's bundled lib directory with `RTLD_GLOBAL` and monkeypatches
  `ctypes.util.find_library('fluidsynth')` to the bundled library. Audio render is fully offline.
- **Sample libraries are not bundled** (size + licence). `scripts/setup_assets.sh` documents how
  to fetch them; see [`NOTICE.md`](NOTICE.md) for licences (notably **Salamander Grand Piano,
  CC-BY 3.0, Alexander Holm**; **Sonatina SSO**, CC0).
- **Run commands:** see [`README.md`](README.md) and [`ARCHITECTURE.md`](ARCHITECTURE.md) §10.
- **Demo audio** backing every figure above is in `examples/`, mapped to its composition, sample
  library, and render settings in [`examples/MANIFEST.md`](examples/MANIFEST.md). All demo audio is
  rendered from **public-domain** compositions (Bach, Mozart).

---

## References

1. Friberg, A., Bresin, R., Sundberg, J. *Overview of the KTH rule system for musical performance.*
   Advances in Cognitive Psychology, 2006.
2. Bresin, R., Friberg, A. *Emotion rendering in music: range and characteristic values of seven
   musical variables.* Cortex, 2011.
3. Russell, J. A. *A circumplex model of affect.* Journal of Personality and Social Psychology, 1980.
4. Cancino-Chacón, C. E., Grachten, M., Goebl, W., Widmer, G. *Computational Models of Expressive
   Music Performance: A Comprehensive and Critical Review.* Frontiers in Digital Humanities, 2018.
   <https://www.frontiersin.org/articles/10.3389/fdigh.2018.00025/full>
5. Cancino-Chacón, C. E. et al. *partitura: A Python Package for Symbolic Music Processing.*
   arXiv:2206.01071. <https://github.com/CPJKU/partitura>
6. CPJKU. *con-espressione* (user-controlled expressive performance) and the Con Espressione Game,
   arXiv:2008.02194. <https://github.com/CPJKU/con-espressione>
7. Engel, J. et al. *DDSP: Differentiable Digital Signal Processing.* ICLR 2020. And MIDI-DDSP,
   arXiv:2112.09312.
8. Caillon, A., Esling, P. *RAVE: A variational autoencoder for fast and high-quality neural audio
   synthesis.* arXiv:2111.05011.
9. OMR engines: oemer <https://github.com/BreezeWhite/oemer>; homr
   <https://github.com/liebharc/homr>; Audiveris <https://github.com/Audiveris/audiveris>.
   Sheet Music Transformer, arXiv:2402.07596; Sheet Music Benchmark, arXiv:2506.10488.
10. Samples / synthesis: Salamander Grand Piano (A. Holm, CC-BY 3.0); Sonatina Symphonic Orchestra
    (`peastman/sso`, CC0); GeneralUser GS (S. C. Collins); sfizz (`sfztools/sfizz`, BSD-2).

*See [`ARCHITECTURE.md`](ARCHITECTURE.md) §9 for the fuller, link-annotated research grounding.*
