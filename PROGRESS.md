# PROGRESS — score-emotion-player

Anchor file. One source of truth for status. Update at each milestone.

## Goal
Upload a PDF score → system reads it (OMR) → plays it back with **emotional expression**
driven by score markings + a chosen mood (named preset or Valence–Arousal). v1 = piano,
local CLI. Expressive layer grounded in KTH rule system / Bresin-Friberg (research-backed,
deterministic, CPU-friendly).

## Status

| M | Item | State |
|---|------|-------|
| M0 | Skeleton, deps (user-site), headless synthesis smoke test | ✅ done |
| M1 | OMR ingest: PDF→MusicXML (oemer) + scan preprocessing + bypass | ✅ done (oemer end-to-end proven; accuracy partial — see note) |
| M2 | Score model from MusicXML (music21) | ✅ done |
| M3 | Emotion + KTH/Bresin-Friberg expressive engine | ✅ done |
| M4 | Render: events→MIDI→WAV→MP3 | ✅ done |
| M5 | CLI wiring + end-to-end happy-vs-sad verification | ✅ done |

## M0 notes (done)
- **No venv** (no python3-venv, needs sudo) → packages in `~/.local` via
  `--user --break-system-packages`. music21 10.5.0, onnxruntime 1.27.0, oemer all import.
- **onnxruntime runs on this no-AVX2 CPU** ✅ — OMR is viable (expect slow).
- **Synthesis is headless** ✅ — `src/synth.py` borrows pygame's bundled libfluidsynth
  (preload all pygame.libs .so with RTLD_GLOBAL + patch find_library). Proven:
  arpeggio → `out/smoke.wav` → `out/smoke.mp3` via bundled ffmpeg. No sudo anywhere.

## M3/M4/M5 verification (done) — the heart of the request
Same `samples/demo.musicxml`, three emotions, measurably distinct (acceptance = stats differ):

| emotion | eff.bpm | mean_vel | vel_spread | artic_ratio | dur |
|---|---|---|---|---|---|
| happy | 122.8 | 109.4 | 19.3 | 0.742 | 7.46s |
| sad   | 77.2  | 62.3  | 10.8 | 0.917 | 12.63s |
| tense | 130.4 | 109.3 | 20.3 | 0.625 | 7.13s |

Directions all correct: sad = slow/soft/legato/long; happy = fast/bright/light;
tense = fastest/clipped/widest-dynamics/most-jitter. MP3+MIDI in `out/demo_*`.
Test image for OMR generated headlessly via verovio+cairosvg → `samples/demo_render.png`.

## Build order (decided)
Build the **engine-independent path first** (generate test score → model → emotion →
render → A/B happy vs sad), then wire OMR (M1) last. This makes the core demonstrable
regardless of OMR accuracy (`--from-musicxml`).

## M1 verification (done)
- Headless test image: `samples/demo.musicxml` → verovio+cairosvg → `samples/demo_render.png`
  (clean engraved 4-bar score w/ mp,f,slurs,staccato,fermata).
- oemer first run = model download + inference ≈ **15 min** on this CPU (rc 0). onnxruntime
  fine without AVX2. Output: `out/omr_test/demo_render.musicxml`.
- **Accuracy is partial** (inherent OMR limit): recovered **10/16 notes**, pitches offset
  (clef/transpose misread), dynamics not recovered. Full pipeline still runs to audio and
  emotions still contrast cleanly. For faithful playback use `--from-musicxml`.
- **Bug fixed:** music21 `beatStrength` returns **NaN** when the score lacks measure/metre
  context (common in OMR output) → propagated to velocity → all notes clamped to 127.
  Guarded in `score_model.py` (NaN → 0.5).

## Image-input support (added 2026-06-19)
- `ingest.py`: `IMAGE_EXTS` = png/jpg/jpeg/tif/tiff/bmp/webp/gif/ppm/pgm; `normalize_image()`
  flattens transparency/animation → white-bg RGB PNG before oemer; `images_to_musicxml()`
  merges **multiple images as consecutive pages** (mirrors multi-page PDF).
- `play.py` `input` is now `nargs='*'`; `resolve_inputs_to_musicxml()` routes single
  symbolic / single PDF / one-or-more images; rejects mixed input.
- Verified: jpg/webp/gif all normalize; symbolic regression intact; routing correct.
- **oemer fragility found:** raw JPEG of the test score crashes oemer internally
  (`IndexError` in `merge_nearby_bbox` — finds no clef/key boxes amid JPEG ringing on thin
  staff lines). Same content as clean PNG transcribes fine. Wrapped in `OMRError` with an
  actionable message (prefer PNG / higher-res / `--scanned` / `--from-musicxml`).
- **Confirmed end-to-end (each oemer run ≈14 min):** clean PNG → 10 notes → audio;
  JPG **+ `--scanned`** → **16/16 notes** → audio (binarize strips the ringing AND beats the
  raw-PNG detection). `--scanned` is the proven rescue path for noisy/photo input.

## OMR accuracy measurement + engine upgrade (2026-06-20)
- **`src/eval_omr.py`**: explicit, reproducible OMR error metric (NOT a training loss).
  Controlled design: clean MusicXML (GT) → verovio render → OMR → compare. Metrics:
  pitch **SER** (edit distance), pitch multiset **F1** (P/R), strict **note F1** (pitch+onset).
  `--experiment` does render→OMR→measure end to end; `--gt/--omr` compares existing files.
- **Measured oemer vs homr** on the demo (GT=16), same image, same yardstick:
  | engine | notes | pitch SER↓ | pitch F1 | strict note F1 |
  |---|---|---|---|---|
  | oemer | 10 | 0.50 | 0.62 | 0.00 |
  | **homr** | **16** | **0.00** | **1.00** | **1.00** |
  homr (TrOMR transformer, `liebharc/homr`) perfectly recovered notes+clef+metre+slurs.
- **homr installed headless** (pip, torch 2.10 CPU — verified runs on this no-AVX2 CPU;
  models ~134MB). Wired as **`--engine homr`** through ingest/play (image + PDF paths).
  Inference ~5s/staff on the simple demo. **homr is now the recommended engine over oemer.**
- Caveat: demo is an easy single-line score (homr's sweet spot). Dense-piano comparison
  still TODO — best done with a *synthesised* complex piano GT (we have no GT for real scans).
- Audiveris: still pending user `sudo apt install default-jdk`, then wire `--engine audiveris`.

## Three-engine benchmark — DENSE piano (2026-06-20)
GT = synthesised two-staff piano, 42 notes (`eval_omr.make_dense_piano_gt`), same rendered
image, same metrics. **The key result of the OMR investigation:**

| engine | notes | pitch SER↓ | pitch F1 | strict note F1 | speed |
|---|---|---|---|---|---|
| oemer | 33 (.79) | 0.714 | 0.64 | 0.293 | ~14 min |
| homr | 42 (1.0) | 0.619 | 0.405 | 0.381 | few min |
| **Audiveris** | 40 (.95) | **0.048** | **0.976** | **0.634** | **~19 s** |

- **Audiveris wins decisively on dense printed piano** — error ~10x lower, ~40x faster.
  → recommended engine for the user's printed Paganini accompaniment.
- **Reversal vs the simple demo**: homr was PERFECT on the single-line demo (F1 1.0) but on
  dense two-staff it gets note *count* right (42/42) yet pitches wrong (F1 0.41) — it works
  staff-by-staff and struggles with grand-staff pitch placement. So "best engine" depends on
  score complexity; no single winner.
- oemer: slow + weak on dense → effectively retired.
- **Audiveris built locally** (5.6.0, the newest tag on Java 21; master/5.7+ need Java 24/25),
  `tools/audiveris/app/build/install/app/bin/Audiveris`, wired as `--engine audiveris`
  (`-batch -export`, outputs .mxl). All three engines now selectable in ingest/play.

## La Campanella run + multi-page fix (2026-06-20)
- **Multi-page merge bug fixed**: re-exporting stitched Audiveris MusicXML crashed music21
  (`KeyError '5'` in makeTies). Now merge at the internal Score level — `concat_scores` /
  `load_score_multi` in score_model; ingest returns a per-page list, no MusicXML re-export.
  play.py uses load_score_multi. Verified (16+42→58 notes, page 2 shifted).
- **Audiveris on Liszt La Campanella pp.11-15** (the dense scan): 2162 notes, 184s sad render,
  **dynamics recovered** (vel_spread 18, vs ~0 from oemer scan-binarize). Delivered MP3+MIDI.
  No GT for it so no exact accuracy; dense Liszt still has audible errors — "expressive draft",
  not faithful. NOTE: Liszt = solo piano, NOT the viola accompaniment the user ultimately wants
  → still pending a Paganini violin+piano direct IMSLP URL for the real accompaniment use.

## Clean-MIDI resolution (2026-06-22)
- User feedback on OMR'd Liszt: "doesn't sound like it." Confirmed diagnosis = **OMR pitch
  errors on virtuosic Liszt** (not the expression). Re-rendered cached page-1 OMR at
  neutral/bright (no sad) — still off → it's the notes, not the mood.
- **Self-fetched a clean public-domain La Campanella MIDI headlessly** after many walled sources
  failed (piano-midi.de cert, midiworld DB error, kunstderfuge login, Commons/Mutopia absent):
  `alexanderpeppe.com/kuhmann/Franz Liszt/...La Campanella'.MID` → `samples/campanella_clean.mid`
  (4077 notes, ~5 min, SMF format 0; direct curl works).
- **Faithful synth** (mido → events preserving original velocities/timing → synth.py → ffmpeg)
  = `out/campanella_FAITHFUL.mp3`. Sounds correct. **Proves: clean symbolic source >> OMR for
  faithful playback of dense virtuosic scores.**
- TODO if wanted: make `score_model` read MIDI note velocities (currently flattens to default
  when no dynamics markings) so the emotion engine has real dynamics on MIDI input.

## Auto-accompaniment generator (2026-06-23)
- New CLI **`src/accompany.py`**: melody (MIDI/MusicXML) → detect key+metre → per-bar diatonic
  triad best-fitting the melody PCs → emit a piano accompaniment → 2-part MusicXML
  (soloist melody + Piano). Feed to `play.py --from-musicxml --part piano` for accompaniment-only.
  Copyright-clean (our own harmonisation).
- Styles via `--style`: oompah / **arpeggio** (default, flowing) / block / sparse.
- Verified on a flutetunes (educational-licensed) La Campanella melody → key b minor (correct),
  43 bars. Delivered arpeggio + sparse accompaniment renders.
- Bug fixed: `select_parts` now carries score-level tempo + time signature, so `--part piano`
  keeps the right speed (was defaulting to 100).
- **Licensing note:** ready-made La Campanella MIDIs carry arranger copyright (e.g. Pollen =
  PRS/MCPS, not usable). flutetunes melody is explicitly licensed for personal/educational use.
  Cleanest accurate path = user supplies real accompaniment score (MusicXML/MIDI = exact;
  PDF/image = Audiveris OMR; violin+piano = `--part piano`). IMSLP PD scores are free (JS-walled).
- Audiveris (Java) higher-accuracy OMR fallback for scans — needs `apt install default-jdk`
  (sudo). Stub `--engine audiveris` only; don't build until clean-PDF path is solid.
- Multi-instrument + local web UI: explicitly v1-out-of-scope (user-confirmed).
- Scan preprocessing (deskew/binarize) depth: start minimal, deepen only if a real scan needs it.

## Audio quality / timbre upgrade (2026-06-23)
"Mechanical" sound = two independent causes, both addressed:
- **Sample source**: `--soundfont {generaluser|fluidr3|salamander|<path>}`.
  - GeneralUser GS (32MB, GitHub mrbumpy409) = new default, far better than tiny FluidR3.
  - **Salamander Grand** (Yamaha C5, 16 velocity layers, 1.27GB, CC-BY 3.0 A. Holm, freepats)
    = piano-only, most realistic; timbre changes with dynamics. 16GB RAM here → 1.3GB load fine.
- **Synthesis realism** (synth.py/performance.py): FluidSynth reverb (default on, `--no-reverb`),
  sustain pedal CC64 (`--sustain`), velocity humanisation (gauss σ3.5), 2s reverb tail.
- Steinway character = velocity layers + resonance + release + pedal + round-robin: layers/
  resonance/release/RR come from the SoundFont; pedal/reverb/humanise are ours.
- Strings/percussion = continuous CC1/CC11 + keyswitches → needs an SFZ engine (sfizz) + CC0 libs
  (VSCO2 CE, Sonatina). Bigger future task — PARKED.
- Public-use attribution: "Salamander Grand Piano, Alexander Holm (CC-BY 3.0)."

## String realism v1 (2026-06-23)
- `--instrument piano/violin/viola/cello/flute/...` (GM program) wired through render.
- Tested on public-domain Bach (Mutopia): BWV1002 violin, BWV1007 cello, BWV1009 on viola.
- **sfizz path rejected for now**: no prebuilt Linux binary (only source tarballs); building
  needs libsndfile-dev + pkg-config = sudo. cmake/g++ ARE present, so a source build is possible
  later with one sudo for deps.
- **Shipped path = FluidSynth + CC automation** (headless, probe-verified: CC1/CC11 gave a 2x
  measurable difference). `synth.py:_string_cc_events` emits per-note **CC1 vibrato** (delayed,
  develops on held notes, none on <0.25s notes) + **CC11 bow swell** (soft attack→fuller→release).
  Vibrato works via the SoundFont's *default* CC1→LFO modulator — no special SF2 needed.
  Auto-on for GM programs 40-43; `--no-expressive` to disable.
- Ceiling note: this gives real vibrato + dynamic swell but NOT true dynamic-LAYER crossfade
  (timbre change with bow pressure) — that needs sfizz + a multi-dynamic SFZ lib (VSCO2/Sonatina).
  PARKED behind one sudo (libsndfile-dev) if the user wants the next tier.

## String realism v2 — sfizz + Sonatina (2026-06-23, DONE)
- User granted the sudo (libsndfile1-dev + pkg-config). **Built `sfizz_render` from source**
  (sfizz 1.2.3, `tools/sfizz-1.2.3/build/library/bin/sfizz_render`; cmake render-only, plugins off).
- **Sonatina Symphonic Orchestra (SSO, peastman/sso v4.0, CC0)** cloned to `tools/audio/sso/`
  (~2.6GB w/ .git). Solo Sustain SFZ for cello/viola/violin. Key: SSO maps **CC1 = Dynamics**,
  wired to gain AND cutoff → raising CC1 = louder + brighter = real bow-pressure timbre change.
- **`src/sfizz_path.py`**: note events → MIDI with a musical **CC1 curve** (soft attack → body →
  arch on long notes → release) → `sfizz_render` → WAV → ffmpeg loudnorm → MP3.
  `python3 src/sfizz_path.py <midi> --instrument cello|viola|violin`.
- Verified on Bach (BWV1007 cello, BWV1009 viola, BWV1002 violin) — real recorded samples with
  baked vibrato + CC1 dynamics. Big jump over GM. (sfizz prints harmless "Cannot set thread
  scheduling" warnings under offline render — ignore.)
- NOT yet wired into play.py's emotion engine (sfizz path currently takes a MIDI directly); next
  integration step would route play.py string output through sfizz_path with the engine's dynamics.

## Instrument library expansion (2026-06-23, DONE)
- `sfizz_path.SFZ` now maps **43 instruments** to SSO Sustain SFZ: solo+section strings, woodwinds
  (flute/picc/alto-fl/oboe/cor-anglais/clarinet/bass-cl/bassoon/contra), brass (trumpet/horn/
  trombone/bass-tbn/tuba) + sections, harp, tuned percussion (celeste/glock/marimba/chimes/crotales).
  Tuned-perc SFZ live under `Percussion/` (not root) — fixed.
- Smoke-tested all 43 with a wide-range probe → all load + sound (peak>200).
- Usage: `python3 src/sfizz_path.py <midi> --instrument <name> -o out/<stem>`.
- STILL PENDING (user's plan, deferred to last): wire sfizz_path into play.py so
  `play.py --instrument <X> --emotion <Y>` routes non-piano through sfizz with the emotion engine's
  dynamics feeding CC1. Instruments first (done), emotion integration last.

## Orchestral / multi-track render (2026-06-23, DONE)
- **`src/orchestra.py`**: multi-track MIDI → per-track instrument (GM program via GM2INST, else
  track-name keyword, else strings) → render each track through sfizz (`sfizz_path.render_to_wav`)
  → mix (sum floats, normalise) → loudnorm MP3. `sfizz_path.render_to_wav` added (WAV, no norm).
  `python3 src/orchestra.py <midi> -o out/<stem>`.
- Fixed: per-track timing must merge the control/tempo track (track 0) or it defaults to 120 BPM.
- Verified on PD Bach Brandenburg 2 mvt 1 (Mutopia, score-1.mid): 4 tracks auto-mapped to
  flute/oboe/violin/cello, mixed. First full-ensemble test of the 43-instrument library.
- Test orchestral MIDIs live in samples/orchestra/ (Mutopia Brandenburg bundles).

## Scalability foundation refactor (2026-06-23, DONE)
The "do before adding more instruments/larger ensembles" base (ARCHITECTURE §8.1):
- **`src/instruments.py`** — single registry `REGISTRY: name → Instrument{engine, family,
  gm_program, sfz, pan}` (44 instruments). Replaced scattered dicts in config/sfizz_path/
  orchestra. `config.INSTRUMENTS` removed; `config` gained `SFIZZ_BIN`, `SSO_DIR`.
- **`src/render_engine.py`** — `render_part_to_wav(notes, name, wav)` dispatches sfizz vs
  FluidSynth by `instrument.engine`. Single engine-choice point.
- `sfizz_path.SFZ` now derived from the registry; `orchestra.py` uses the registry for
  GM→name + pan and the dispatcher for rendering (so mixed piano+sampled scores work).
- `orchestra.py` mix is now **streaming**: mix buffer sized from notes, each stem summed then
  freed → RAM independent of part count.
- Verified: imports OK; play.py demo (FluidSynth), sfizz cello, orchestra Brandenburg 2 all
  render correctly post-refactor. No behaviour change, just structure.
- TODO next (ARCHITECTURE §8.1 remainder): parallel sfizz renders, articulation model,
  bus/group mixing, library manager. Then §8.2 conductor layer.

## Conductor Layer B — time-varying balance (2026-06-23, DONE)
- **`src/conductor.py`** `compute_gain_envelopes(parts, n_samples, sr)`: per ~1.2s window,
  score each part's melodic salience (z(pitch) 0.7 + z(activity) 0.3) → lead = most salient
  non-bass part (gain 1.5), low-register parts = foundation (1.35), rest recede (0.72);
  smoothed over 3 windows; interpolated to a per-sample gain curve per part.
- `orchestra.py` now multiplies each stem by its time-varying envelope (replaced the static
  role-gain); pan stays static from the registry. The "lead" glides between instruments.
- Verified: Brandenburg 2 (4-part) lead moved flute/oboe/violin, cello anchored; Brandenburg 1
  (12-part) rendered, lead concentrates on oboe1/violin1 with the spotlight moving, bass holds.
  Delivered brandenburg1_CONDUCTOR.mp3 (A/B vs static brandenburg1_MIX2.mp3).
- This is the shared time-varying control surface for the future USER conductor (sliders/
  gestures write the same per-part gain curves). Layer A (phrase-aware tempo/dynamics) still
  pending → folds into the emotion engine.

## Auto-orchestration (2026-06-23, DONE)
- **`src/orchestrate.py`**: melody → key/chord detect (reuses accompany helpers) → own
  orchestral arrangement (violin melody, viola pad, harp arpeggios, cello+contrabass
  foundation) → multi-track MIDI → orchestra.py + conductor. Copyright-clean (own arrangement).
- Verified on the PD Rimsky-Korsakov Scheherazade mvt-3 theme (flutetunes free-educational
  melody): violin leads (89%, single melodic line), bass anchors, harp/viola accompany.
  Delivered scheherazade_ORCHESTRA.mp3. Note: melody+accompaniment texture → conductor mainly
  spotlights the melody (lead doesn't move much); contrapuntal pieces (Brandenburg) show the
  moving-lead effect best.
- Could not find a clean multi-track ORCHESTRAL Scheherazade MIDI headlessly (MuseScore
  login-walled; archive.org/Mutopia/Kuhmann lack it) — orchestrate.py is the workaround.
- orchestrate.py melody dynamics fix: source flutetunes melody is dead flat (all vel 90);
  v1 imposed a clock-based sine swell on the tune = mechanical pulsing → replaced with
  structure-aware shaping (contour + downbeat stress + light humanise). Accompaniment keeps
  the breathing arc; bass pulses; harp arpeggio varies per bar. Lesson: expression must follow
  musical STRUCTURE, never a clock-based function.

## Conductor Layer A — phrase timing + dynamics (2026-06-23, DONE)
- **`src/expression.py`**: `detect_phrase_ends` (melodic gaps) → `time_warp_map` = ONE shared
  tempo curve (broadens into phrase ends within a bar + final ritardando) applied to EVERY
  part's notes via `warp_notes` (stays synced); `dynamic_envelope` = master per-phrase swell
  arch applied to the mix.
- `orchestra.py` wired: `expressive=True, rubato=0.10`; uses highest part as the melody for
  phrase detection; warps all parts, then Layer B + render + master dynamics.
- Verified on the Scheherazade orchestration (18 phrases): ensemble breathes together (rubato
  + dynamic arcs), no longer metronomic. Delivered scheherazade_LAYERA.mp3.
- apply Layer A to the single-instrument play.py path too (performance.py has a primitive).

## Emotion-driven conductor — the unification (2026-06-23, DONE)
- `orchestra.render_orchestra(emotion=...)` resolves `emotion.ExpressionParams` and feeds:
  `rubato_depth`→Layer A rubato, `final_ritard`→final ritardando, `tempo_scale`→overall tempo
  (perf/tempo_scale), `dyn_range_scale`→dynamic-arc depth. **One emotion model now drives BOTH
  the solo engine (performance.py) and the ensemble conductor (orchestra.py).**
- CLI: `python3 src/orchestra.py <midi> --emotion tender|tense|sad|...`.
- Verified: same Scheherazade orchestration as tender (×0.83, more rubato, gentle) vs tense
  (×1.30, tight, wide dynamics) — file sizes 4.3MB vs 2.7MB confirm the tempo change.
  Delivered scheherazade_tender/tense.mp3. This closes the emotion→conducting→performance loop.

## Scan-a-full-score → play (2026-06-23, DONE)
- **`src/score_to_orchestra.py`**: multi-part MusicXML (from OMR of a full score) → map parts to
  instruments (part name, else top-to-bottom DEFAULT_LAYOUT) → concat pages → orchestra.render_parts.
- Refactored `orchestra.py`: extracted **`render_parts(parts, out_stem, bar_sec, ...)`** (the
  shared conductor+engine+mix core); `render_orchestra` (MIDI) now delegates to it.
- Demonstrated on USER-supplied phone screenshots of a 6-stave string score (Rimsky-Korsakov
  "Young Prince & Young Princess", arr. on MuseScore; PD composition). Pipeline: crop UI +
  upscale 2.5x → Audiveris (found all 6 staves on every page) → MusicXML → render_score
  --emotion tender. Note recognition uneven on low-res screenshots (p3/p4 lower staves sparse).
  Delivered scheherazade_SCANNED.mp3. Proves the path; quality is OMR-bound.
- COPYRIGHT NOTE: a prior upload (labelled "Karlowicz") was actually a 五月天/Mayday medley
  arrangement with an explicit © (BEN, Chen-Yu YU 2021-2023) — DECLINED to render (copyrighted
  songs + arrangement). Only PD compositions are rendered/delivered.

## "Organic feel" / timbre-ceiling investigation (2026-06-24/25, CONCLUDED)
User feedback: even with the full conductor+emotion+articulation stack, the sampled strings
still sound mechanical vs a real recording. Tried, in order, to close the gap WITHIN the
free + headless + this-CPU box:
- **Articulation** (legato/staccato keyswitches, `sfizz_path.write_articulated_midi`, uses SSO KS
  patches; `articulated=` on render fns) — modest help, still mechanical.
- **midi-ddsp** (pretrained neural instruments) — TF 2.21 + torch BOTH run on this no-AVX2 CPU
  (good), but midi-ddsp is abandoned (2022); its frozen deps (`imp`→crepe/`pkg_resources`→
  `llvmlite`/distutils) won't build even in a uv-made Python 3.10 env. Env-blocked.
- **RAVE** neural timbre-transfer (`tools/rave/aam_string.ts`, jaspers-rave-models, 144MB) —
  runs FAST on CPU (13.4s for 38s audio, faster-than-realtime via torch.jit.load) BUT output
  quality is WORSE (RAVE is a compression VAE — adds artifacts/blur, not hi-fi). Rejected.
- **VPO** (Virtual Playing Orchestra, 603MB free SFZ, drop-in on sfizz, CC1-compatible,
  `tools/audio/vpo/Virtual-Playing-Orchestra3/`) — ≈ same as SSO by ear. No real gain.
- **CONCLUSION**: within free samples + headless + this CPU, the mechanical-timbre ceiling is
  reached. The gap is the recorded material (few velocity layers / no true legato transitions /
  no real players), not our code or sample rate. Crossing it needs OUT-OF-BOX resources:
  commercial libraries (paid, VST→DAW), or GPU+training, or real recordings. The render_engine
  dispatcher is ready to slot any of those in later. System's honest niche: expressive
  sketch / sight-read / practice-accompaniment, NOT a substitute for a real-orchestra recording.
