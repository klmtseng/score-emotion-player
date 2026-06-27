<div class="header">

<h1>Expressive Score-to-Audio on Commodity CPU Hardware:<br>A Reproducible Case Study, Including Its Ceiling</h1>

<p class="authors">klmtseng</p>
<p class="affil">Independent project &middot; 2026</p>

<div class="abstract">
<span class="label">Abstract</span>
We built a local, headless, CPU-only pipeline that ingests a musical score (PDF, image,
MusicXML, or MIDI), recognises it via Optical Music Recognition (OMR), and <em>performs</em> it
with emotional expression — shaping tempo, dynamics, articulation, and ensemble balance from a
rule-based model rather than playing flat quantised MIDI. The expressive engine is grounded in
the KTH rule system and Bresin &amp; Friberg's mapping of emotion to musical variables over a
Valence&ndash;Arousal plane; it extends to a 43-instrument sampled orchestra driven by a
two-layer "conductor." We report measured results for (i) emotional differentiation (same score,
different emotions &rarr; statistically distinct performances), (ii) OMR accuracy across three
engines on simple and dense scores, and (iii) a systematic attempt to cross the "organic-feel"
timbre ceiling using articulation modelling and two neural approaches (MIDI-DDSP, RAVE). The
headline negative finding: on free sample libraries and commodity CPU hardware, sampled-string
realism is bounded by the <em>recorded material</em> — velocity layers, true legato, real players
— not by the performance model, the synthesis code, or the sample rate. We document the system
honestly as an expressive sketch / sight-reading / practice-accompaniment tool, and identify what
out-of-box resources (commercial libraries, or a GPU for neural synthesis) would be needed to go
further.
</div>

<div class="framing">
This is an honest engineering case study, not a novelty-claiming research paper. Every
quantitative claim ties to a script in the accompanying repository so it can be reproduced.
</div>

</div>

<!--BODY-->

## 1. Introduction and goal

The goal was concrete: upload a PDF score, have the computer read it, and play it back
*musically* — not as metronomic MIDI, but with the tempo rubato and dynamic shaping a human
applies. A real-world motivation: giving a child learning the viola an expressive piano or
ensemble *accompaniment* to practise against.

Two hard constraints shaped every decision. **Hardware:** a 2012 Intel i5-3210M (Ivy Bridge) —
no AVX2, no FMA, no GPU, 16 GB RAM — which rules out GPU deep-learning performance models and
makes heavy neural inference slow. **Headless, zero-sudo, free:** the pipeline runs offline with
no system audio server and almost no root, using only free/open assets.

Within those bounds the system grew past the original brief: auto-accompaniment from a bare
melody, auto-orchestration, a 43-instrument sampled orchestra, scanning a full score into an
orchestral render, and a two-layer emotion-driven conductor. This paper distils the architecture
and build log into a self-contained account, emphasising what we *measured* and where the
approach *stops working*.

## 2. System

**Pipeline.** Score (PDF/image/MusicXML/MIDI) → `ingest.py` (OMR: oemer | homr | Audiveris, or
pass-through) → `score_model.py` (internal `Score`: notes + dynamics/articulation/slurs/fermata)
→ `emotion.py` (Valence-Arousal → `ExpressionParams`) + `performance.py` (KTH/Bresin-Friberg
rules → per-note onset, duration, velocity) → events → either FluidSynth (piano/GM SoundFont) or
sfizz + sampled orchestra → WAV → MP3.

**Registry and dispatch.** A single registry (`instruments.py`) maps each of 44 instruments to
`{engine, family, gm_program, sfz, pan}`. A dispatcher (`render_engine.py`) routes each part to
sfizz or FluidSynth by its `engine` field — the single place engines are chosen, so mixed scores
render through one path and a future commercial library or neural synth slots in here.

**Emotion engine.** Emotion → parameters is rule-based and deterministic (the hardware forbids
deep learning, and rules are inspectable). It follows the **KTH rule system / Director Musices**
for performance rules and **Bresin &amp; Friberg (2011)** for the seven-musical-variable *values*
over **Russell's Valence&ndash;Arousal** plane. Acceptance is *statistical*: the same score under
different emotions must produce measurably different tempo / dynamics / articulation.

## 3. Measurements

### 3.1 Emotional differentiation

Same input (`demo.musicxml`, a 4-bar engraved phrase), three emotions:

| emotion | eff. BPM | mean vel | vel spread | artic. ratio | dur |
|---|---|---|---|---|---|
| happy | 122.8 | 109.4 | 19.3 | 0.742 | 7.46 s |
| sad   | 77.2  | 62.3  | 10.8 | 0.917 | 12.63 s |
| tense | 130.4 | 109.3 | 20.3 | 0.625 | 7.13 s |

Directions match intent: **sad** = slow/soft/legato/long; **happy** = fast/bright/lighter;
**tense** = fastest/clipped/widest-dynamics/most-jitter. Audio: `examples/demo_{happy,sad,tense}.mp3`.

### 3.2 OMR engine benchmark

`eval_omr.py` renders a ground-truth MusicXML to an image, runs OMR, and compares: pitch SER
(lower better), pitch F1, strict note F1 (pitch + onset).

*Simple single line* (16 notes): oemer 10 notes, SER 0.50, F1 0.62, strict 0.00; **homr** 16,
SER **0.00**, F1 **1.00**, strict **1.00**.

*Dense two-staff piano* (42-note GT):

| engine | notes | SER ↓ | pitch F1 | strict F1 | speed |
|---|---|---|---|---|---|
| oemer | 33 | 0.714 | 0.64 | 0.293 | ~14 min |
| homr | 42 | 0.619 | 0.405 | 0.381 | few min |
| **Audiveris** | 40 | **0.048** | **0.976** | **0.634** | **~19 s** |

The best engine depends on complexity: homr is perfect on a clean single line but on dense
grand-staff gets note *count* right while pitches wrong; Audiveris dominates dense print in
accuracy and speed. When a clean symbolic source exists, prefer it over OMR — OMR pitch errors,
not the expressive model, are what make an OMR'd virtuosic score "not sound like it."

## 4. The conductor

Equal-weight summing of parts sounds flat. Two emotion-driven layers, both reading the same
`ExpressionParams` as the solo engine, fix it. **Layer A** (`expression.py`): phrase ends →
*one* shared tempo curve (broadening + final ritardando) applied to *every* part so the ensemble
rubatos together, plus a master per-phrase dynamic arch. **Layer B** (`conductor.py`): per ~1.2 s
window, each part is scored for melodic salience (z-pitch 0.7 + activity 0.3); the lead is the
most salient non-bass part (gain ≈ 1.5), low parts anchor (≈ 1.35), inner voices recede
(≈ 0.72), giving a smoothed per-part gain envelope so the "lead" glides between instruments.
Layer B is also the control surface a future human conductor (sliders / webcam gesture) would
drive. Hear it: `brandenburg1_MIX2.mp3` (static) vs `brandenburg1_CONDUCTOR.mp3` (A+B active).

## 5. The organic-feel ceiling (negative results)

Even with the full conductor + emotion + articulation stack, sampled strings still sound
mechanical versus a real recording. We tried, in order, to close the gap *within* the free +
headless + this-CPU box:

1. **Articulation** (legato/staccato keyswitches, SSO KS patches): modest help, still mechanical.
2. **MIDI-DDSP** (pretrained neural instruments): positive sub-finding — both TensorFlow 2.21 and
   PyTorch 2.10 *run* on this no-AVX2 CPU — but the package is abandoned; its frozen deps
   (`imp` → `crepe`/`pkg_resources` → `llvmlite`) won't build even under a `uv` Python 3.10.
   Environment-blocked; the rot is the package, not the machine.
3. **RAVE** neural timbre-transfer (`torch.jit.load`, ~144 MB): runs *faster than real time*
   (13.4 s for 38 s audio) — but output is *worse*; RAVE is a compression VAE and adds
   artefacts/blur. Rejected.
4. **Virtual Playing Orchestra** (~603 MB free SFZ): ≈ SSO by ear; no gain.

**Conclusion.** Within free samples + headless + commodity CPU, the timbre ceiling is reached,
and the binding constraint is the **recorded material** — few velocity layers, no true legato
transitions, no real players — not the performance model, the synthesis code, or the sample rate.
The performance layer does its job; it cannot manufacture sample data that was never recorded.
Hear it: `vln_SSO.mp3` vs `vln_VPO.mp3` (indistinguishable); `vln_RAVE_input.mp3` vs
`vln_RAVE_output.mp3` (neural transfer makes it worse).

## 6. Limitations and honest niche

The system is an expressive **sketch / sight-reading / practice-accompaniment** tool, not a
substitute for a real-orchestra recording. Realism is OMR-bound when scanning printed scores
(prefer a clean symbolic source; tempo markings are rarely recovered). The emotion model is
rule-based and deterministic by design — range bounded by rules, not learned from corpora — a
deliberate trade for inspectability and CPU-friendliness. Crossing the timbre ceiling needs
out-of-box resources: commercial libraries in a DAW, a GPU for neural synthesis/training, or real
recordings. The `render_engine` dispatcher is built to slot any of these in without changing the
rest of the pipeline.

## 7. Reproducibility

Machine: i5-3210M (no AVX2/FMA, no GPU), 16 GB RAM, Ubuntu. No venv/sudo: packages to the user
site via `pip install --user --break-system-packages`; pinned Python via `uv venv --python 3.10`.
Headless FluidSynth with no system fluidsynth: `synth.py` preloads pygame's bundled `.so` files
with `RTLD_GLOBAL` and monkeypatches `find_library('fluidsynth')`; render is fully offline. Sample
libraries are not bundled (size + licence) — `scripts/setup_assets.sh` documents fetching them;
licences in `NOTICE.md` (notably **Salamander Grand Piano, CC-BY 3.0, Alexander Holm**; **Sonatina
SSO**, CC0). All demo audio is rendered from **public-domain** compositions (Bach, Mozart);
`examples/MANIFEST.md` maps each file to its composition, library, and settings.

## References

[1] Friberg, Bresin, Sundberg. *Overview of the KTH rule system for musical performance.* Adv.
Cogn. Psychol., 2006. &nbsp;
[2] Bresin, Friberg. *Emotion rendering in music: range and characteristic values of seven musical
variables.* Cortex, 2011. &nbsp;
[3] Russell. *A circumplex model of affect.* JPSP, 1980. &nbsp;
[4] Cancino-Chacón, Grachten, Goebl, Widmer. *Computational Models of Expressive Music
Performance: A Comprehensive and Critical Review.* Front. Digit. Humanit., 2018. &nbsp;
[5] Cancino-Chacón et al. *partitura.* arXiv:2206.01071. &nbsp;
[6] CPJKU. *con-espressione* / Con Espressione Game, arXiv:2008.02194. &nbsp;
[7] Engel et al. *DDSP*, ICLR 2020; *MIDI-DDSP*, arXiv:2112.09312. &nbsp;
[8] Caillon, Esling. *RAVE.* arXiv:2111.05011. &nbsp;
[9] OMR: oemer (BreezeWhite); homr (liebharc); Audiveris. Sheet Music Transformer, arXiv:2402.07596;
Sheet Music Benchmark, arXiv:2506.10488. &nbsp;
[10] Samples: Salamander Grand Piano (A. Holm, CC-BY 3.0); Sonatina SSO (`peastman/sso`, CC0);
GeneralUser GS (S. C. Collins); sfizz (`sfztools/sfizz`, BSD-2).
