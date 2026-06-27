# ARCHITECTURE — score-emotion-player

**Engine-agnostic handoff doc.** Read this first to understand the whole system,
the decisions behind it, and where to continue — regardless of which AI/agent picks
it up or how much time has passed. Companion docs: `CLAUDE.md` (rules + how to run),
`PROGRESS.md` (chronological milestone log + parking lot). When in doubt, the code
is the source of truth; this file is the map.

Last substantive update: 2026-06-23.

---

## 1. What this is

A local CLI that turns a **score (PDF / image / MusicXML / MIDI) or a bare melody**
into an **expressively performed audio render**, with a chosen emotion and instrument(s).
Two original goals, both met:
1. Read a PDF score (OMR) and play it back.
2. Play it with emotional expression (not flat MIDI).

It has since grown a multi-instrument sample engine (real recorded strings/winds/brass
via sfizz), an auto-accompaniment generator, an OMR-accuracy measurement harness, and a
multi-track orchestral renderer.

**End-user context:** the human is building this partly for their child to practice
viola/strings against a piano (or ensemble) accompaniment, and partly as a general
"score → expressive performance" tool. Quality bar is musical, judged by ear, with
measurable backstops where possible.

---

## 2. The pipeline (data flow)

```
score (pdf/img/xml/mid)
   │  ingest.py  (OMR: oemer | homr | audiveris ; or pass-through for xml/mid)
   ▼
MusicXML / MIDI
   │  score_model.py  → internal Score (notes + dynamics/artic/slurs/fermata, part select)
   ▼
Score
   │  emotion.py (V-A → ExpressionParams)  +  performance.py (KTH/Bresin-Friberg rules)
   ▼
events  = [{t, dur, pitch, vel, chan}]   (absolute seconds; expression baked in)
   │
   ├── render.py + synth.py   → MIDI + FluidSynth (piano / GM SoundFont) → WAV → MP3
   └── sfizz_path.py          → MIDI w/ CC1 dynamics → sfizz + SSO samples → WAV → MP3
                                 (orchestra.py drives this per-track for multi-part scores)
```

`play.py` is the CLI that wires score → emotion → render. `accompany.py` and
`orchestra.py` are sibling entry points (generate accompaniment; render multi-track).

---

## 3. Module map (`src/`)

| File | Role |
|---|---|
| `config.py` | Paths + render constants only: `SOUNDFONTS`, `AUDIVERIS`, `SFIZZ_BIN`, `SSO_DIR`, `FFMPEG`, `SOUNDFONT`, `SAMPLE_RATE`, `PIANO_PROGRAM`. (Instrument data moved to the registry.) |
| `instruments.py` | **Single instrument registry** (source of truth). `REGISTRY: name → Instrument{engine, family, gm_program, sfz, pan}`, 44 instruments (piano=fluidsynth, 43 SSO=sfizz). Helpers: `get`, `sfizz_instruments`, `from_gm_program`, `from_track_name`. Add/change an instrument here only. |
| `render_engine.py` | **Engine dispatcher.** `render_part_to_wav(notes, name, wav)` routes to sfizz (sampled) or FluidSynth (SoundFont/GM) by `instrument.engine`. The single place engines are chosen. |
| `conductor.py` | **Conductor Layer B** — `compute_gain_envelopes(parts, n_samples, sr)` scores per-part melodic salience (pitch height + rhythmic activity) per ~1.2s window → a **time-varying gain curve per part** (lead moves between instruments, bass anchors, inner voices recede), smoothed. orchestra.py multiplies each stem by its curve. This is also the control surface the future *user* conductor writes to. |
| `expression.py` | **Conductor Layer A** — phrase-aware timing + dynamics. `detect_phrase_ends` (from melodic gaps); `time_warp_map` → ONE shared tempo curve (broadening into phrase ends + final ritardando) that `orchestra.py` applies to **every** part's notes (so they stay synced); `dynamic_envelope` → a master swell/recede arch per phrase applied to the mix. The ensemble breathes together. |
| `ingest.py` | OMR. `--engine oemer|homr|audiveris`. Image normalize (any format → clean PNG), scan binarize (`--scanned`), multi-page (returns per-page list), `OMRError` with guidance. |
| `score_model.py` | MusicXML/MIDI → `Score` (list of `Note` + `ScoreContext`). Extracts dynamics→velocity, staccato/accent/tenuto, slurs→phrases, fermata, beat strength. `select_parts(mode)` (e.g. `piano` drops the soloist). `concat_scores`/`load_score_multi` (multi-page, merged at Score level — NOT via music21 re-export, which crashes). Reads MIDI note velocities. Test-GT generators: `make_demo_score_musicxml`, `make_dense_piano_gt`. |
| `emotion.py` | `ExpressionParams` + V-A→params derivation (Bresin-Friberg ranges). Named presets in `presets/emotions.yaml`. CLI accepts preset name OR `--valence/--arousal`. |
| `performance.py` | The expressive engine. Applies tempo scale, phrase-arch rubato, final ritardando, dynamics from markings, metric/marked accents, articulation, fermata lengthening, micro-timing + velocity humanisation → per-note `(onset_s, dur_s, vel)`. Outputs events + a stats dict (for measurable A/B). |
| `render.py` | `events_to_midi` (expression baked into ticks), `render_all` (→MIDI + WAV + MP3). Params: `soundfont`, `program` (GM instrument), `reverb`, `sustain`, `expressive`. |
| `synth.py` | **Headless FluidSynth** bootstrap (see §6) + offline render via `get_samples`. Reverb, sustain pedal (CC64), and `_string_cc_events` (per-note CC1 vibrato + CC11 bow-swell for GM strings). |
| `sfizz_path.py` | Render through **sfizz + Sonatina (SSO)** real samples. `SFZ` is derived from `instruments.sfizz_instruments()`. `write_cc1_midi` bakes a musical **CC1 dynamics curve** (SSO maps CC1→gain+cutoff = bow pressure). `render` (→MP3) / `render_to_wav` (raw, for mixing). |
| `orchestra.py` | Multi-track MIDI → per-track instrument (registry `from_gm_program`/`from_track_name`) → `render_engine.render_part_to_wav` → **streaming mix** with role-based gain (bass + lead emphasised, inner voices recede), constant-power pan (registry `.pan`), light `aecho` ambience, loudnorm. |
| `accompany.py` | Melody → key/metre detect → per-bar diatonic triad → piano accompaniment (`--style arpeggio|sparse|block|oompah`). Outputs 2-part MusicXML (soloist + Piano); play with `--part piano`. Copyright-clean (own harmonisation). |
| `orchestrate.py` | Melody → **own orchestral arrangement** (melody=violin, viola pad, harp arpeggios, cello+contrabass foundation) → multi-track MIDI for `orchestra.py`. Reuses accompany's chord detection. Copyright-clean. |
| `score_to_orchestra.py` | **Scan→play**: multi-part MusicXML page(s) (from OMR of a full score) → map each part to an instrument (part name, else top-to-bottom `DEFAULT_LAYOUT`) → concat pages → `orchestra.render_parts`. `orchestra.render_parts(parts, out_stem, bar_sec, ...)` is the shared core both MIDI and score paths call. |
| `eval_omr.py` | OMR **error metric** (not a training loss): GT MusicXML → render → OMR → compare. Reports pitch **SER**, pitch **F1**, strict **note-F1**. `--experiment` end-to-end; `--make-demo/--make-dense` GT. |

---

## 4. Engines & assets (all local)

**OMR engines** (in `ingest.py`):
- `oemer` — CNN, pip, weak on dense scores, slow (~14 min/page).
- `homr` (liebharc/homr) — TrOMR transformer, pip + torch CPU; best on simple scores.
- `audiveris` 5.6.0 — Java, built locally; **best on dense printed scores, fast (~20s)**.
  Launcher: `tools/audiveris/app/build/install/app/bin/Audiveris` (batch `-export` → .mxl).

**Audio engines:**
- **FluidSynth** (via pyfluidsynth, headless — §6) for piano/GM.
  SoundFonts in `tools/audio/soundfonts/`: `GeneralUser-GS.sf2` (default, 32MB),
  `SalamanderGrandPiano-...sf2` (Yamaha C5, 16 velocity layers, 1.27GB, CC-BY, best piano),
  `FluidR3_GM.sf2` (legacy/thin).
- **sfizz** 1.2.3 — built from source (`tools/sfizz-1.2.3/build/library/bin/sfizz_render`),
  CLI: `--sfz --midi --wav`. Plays **Sonatina Symphonic Orchestra (SSO)** at
  `tools/audio/sso/` (peastman/sso v4.0, **CC0**). 43 melodic instruments mapped.

**Other:** `tools/ffmpeg/ffmpeg` (WAV→MP3, normalisation, ambience). `samples/` holds
test scores (demo, dense_piano, La Campanella, `strings/`, `orchestra/`).

---

## 5. Key decisions & findings (the "why")

- **Emotion = rule-based (KTH rule system / Director Musices + Bresin & Friberg "seven
  musical variables" over Russell Valence-Arousal).** Deterministic, CPU-friendly. Deep-
  learning performers (VirtuosoNet etc.) deliberately avoided — no GPU, no AVX2.
- **OMR engine choice depends on score complexity (measured with `eval_omr`):** simple
  single-line → homr (perfect on demo); dense printed piano → Audiveris (SER 0.05 vs oemer
  0.71); oemer effectively retired.
- **Clean symbolic source >> OMR for faithful playback of virtuosic scores.** OMR of
  Liszt La Campanella "didn't sound like it" because of pitch errors, not expression; a
  clean MIDI fixed it instantly. Prefer `--from-musicxml` / clean MIDI when available.
- **Headless audio with no sudo:** FluidSynth via pygame's bundled `libfluidsynth.so`
  (see §6). sfizz needed one sudo (`libsndfile1-dev pkg-config`) then built from source.
- **Strings realism = two tiers.** (v1) FluidSynth + per-note CC1 vibrato + CC11 swell via
  the SoundFont's default modulators. (v2) sfizz + SSO real samples; **SSO maps CC1→gain
  AND cutoff**, so driving a CC1 curve = real bow-pressure timbre change, not just volume.
- **Orchestral mix needs a "skeleton":** equal-weight summing sounds flat; role-based gain
  (bass foundation + lead line up, inner voices down) + seating pan gives weight + focus.
- **Mechanical timbre = sample source + performance realism**, fixed separately (better
  SoundFont/samples; reverb; sustain; velocity humanisation; CC automation).
- **Timbre ceiling (investigated + concluded, see PROGRESS 2026-06-24/25):** within free
  samples + headless + this CPU, sampled strings stay somewhat mechanical regardless of
  conductor/emotion/articulation. Tried articulation keyswitches (modest), midi-ddsp (abandoned,
  env-blocked), RAVE neural timbre-transfer (runs fast on CPU but quality WORSE — VAE artifacts),
  VPO (≈ SSO). The gap is the recorded material, not the code. Crossing it needs out-of-box
  resources (commercial libs+DAW / GPU+training / real recordings); `render_engine` can slot
  them in later. Niche = expressive sketch/sight-read/practice, not a real-orchestra substitute.

---

## 6. Environment & gotchas (critical for a cold start)

- **Machine:** Mac mini 2012, Ubuntu, Intel i5-3210M — **no AVX2, no GPU, but 16GB RAM**
  (so large SoundFonts like 1.3GB Salamander load fine; heavy ML inference does not).
- **No venv:** `python3-venv`/ensurepip absent (needs sudo). Packages install to user site
  via `pip install --user --break-system-packages`. CWD is the project; `PYTHONPATH=src`.
- **Headless FluidSynth (no system fluidsynth, no sudo):** `synth.py` preloads every `.so`
  in `~/.local/.../pygame.libs` with `RTLD_GLOBAL` (satisfies mangled NEEDED sonames) and
  monkeypatches `ctypes.util.find_library('fluidsynth')` to the bundled lib. Don't "fix"
  this by requiring an apt install.
- **Audio render is OFFLINE** (FluidSynth `get_samples`; sfizz `--wav`). sfizz prints
  harmless `Cannot set thread scheduling parameters` warnings — ignore.
- **Network:** some sites are walled from this box (IMSLP uses a JS disclaimer; many MIDI
  sites are login/JS-gated). BUT direct `https://sN.imslp.org/files/...pdf` URLs download
  with curl — ask the human to paste those. CC0/PD sources used: Mutopia (scores+MIDI),
  freepats (Salamander), GitHub raw (GeneralUser, sfizz src, SSO), alexanderpeppe (a clean
  Liszt MIDI). The Wikimedia/Commons API works headlessly.
- **Licensing discipline:** compositions used are public domain (Bach d.1750, Paganini
  d.1840, Liszt d.1886). Sample libs: SSO + GeneralUser = CC0; Salamander = CC-BY 3.0
  (credit "Salamander Grand Piano, Alexander Holm" if a render goes public). **Avoid
  arranger-copyrighted MIDIs** (e.g. a Pollen La Campanella carried PRS/MCPS) — don't
  render/redistribute those. flutetunes = free for personal/educational use.

---

## 7. What works today (capabilities)

- Score (PDF/img/MusicXML/MIDI) → emotion-shaped performance → MP3 + MIDI.
- Emotions: 7 presets + continuous V-A. Measurable A/B (sad slower/softer/legato etc.).
- OMR with 3 selectable engines + accuracy measurement.
- `--part piano` (accompaniment-only from a soloist+piano score).
- `accompany.py` auto-accompaniment from a bare melody (4 styles).
- 43 instruments (strings/winds/brass/harp/tuned-perc) via sfizz + SSO, with CC1 dynamics.
- Piano: velocity-layered Salamander + reverb + sustain + humanisation.
- `orchestra.py` multi-track → auto-instrument → balanced + panned mix (tested on Bach
  Brandenburg 1 & 2 — brass+winds+strings).

---

## 8. Roadmap / what's pending (the "where to continue")

Ordered. Items 1-3 are the agreed near-term plan.

1. **Scalability refactor (foundation):**
   - ✅ **DONE — Single instrument registry** (`instruments.py`): `name → {engine, family,
     gm_program, sfz, pan}`, 44 instruments. Replaced the scattered `config.INSTRUMENTS` +
     `sfizz_path.SFZ` + `orchestra.GM2INST`/`PAN`. Add/change instruments here only.
   - ✅ **DONE — Render-engine interface** (`render_engine.py`): `render_part_to_wav` routes
     to sfizz vs FluidSynth by `instrument.engine`. orchestra.py uses it (so mixed
     piano+sampled scores work).
   - ✅ **DONE — Streaming mix** (`orchestra.py`): allocates the mix once (length from notes),
     sums each stem then frees it → memory independent of part count.
   - ⬜ TODO: **parallel** sfizz renders (currently sequential); per-note **articulation
     model** (staccato/legato/pizz/tremolo → SFZ/keyswitch); **bus/group mixing** (sections →
     family buses → master); **sample-library manager** (registry of installed libs + lazy DL).

2. **Conductor layer** (makes large ensembles "alive" instead of flat — see research §9):
   - ✅ **DONE — Layer A — expressive timing/dynamics** (`expression.py`): phrase detection →
     ONE shared tempo-warp (broadening into phrase ends + final ritardando) applied to every
     part's notes + a master per-phrase dynamics arch. Wired into `orchestra.py`.
   - ✅ **DONE — emotion-driven conductor**: `orchestra.render_orchestra(emotion=...)` pulls
     `rubato_depth`, `final_ritard`, `tempo_scale`, `dyn_range_scale` from the SAME
     `emotion.ExpressionParams` as the solo engine → drives Layer A's rubato/tempo/dynamics.
     One emotion model now feeds solo (performance.py) AND ensemble (orchestra.py).
     `python3 src/orchestra.py <midi> --emotion tender|tense|...`. TODO: also route the
     single-instrument play.py string path through sfizz with the same params (§8.4).
   - ✅ **DONE — Layer B — time-varying voice balance** (`conductor.py`): per-window
     melodic-salience scoring (pitch + activity) → a time-varying gain envelope per part;
     `orchestra.py` applies it (lead glides between instruments, bass anchors). This IS the
     shared time-varying control surface for auto- AND user-conducting.
   - ⬜ Layer B refinements: salience could also use onset density / contour / score
     dynamics; tune window length + smoothing; optional per-family caps.

3. **User-as-conductor** (the human explicitly wants this):
   - **Tier 1 (offline):** expose conductor params as user-editable time-varying curves
     (tempo, master dynamics, per-section balance, expressiveness) — a config file or a
     local web UI (the human likes web apps). Auto-conductor = default; user = override.
   - **Tier 2 (real-time gestural):** live playback + control; MIDI faders, or **webcam
     gesture** — reuses the human's MediaPipe/PoseCast experience (hand beat→tempo, height→
     dynamics, point→section). Precedent: CPJKU `con-espressione`, "You're the Conductor".

3b. ✅ **DONE — Scan-a-full-score → play** (`score_to_orchestra.py`): score images → crop/
   upscale → Audiveris OMR → multi-part MusicXML → instrument mapping → conductor + emotion.
   Demonstrated on a 6-stave string-score of Scheherazade from phone screenshots (Audiveris
   reliably found all 6 staves; note recognition uneven on low-res input). Quality is
   OMR-bound; clean MusicXML/MIDI still far better. TODO: smarter part-name mapping (3 violins
   collapsed to 2 instruments via the layout template); tempo handling (OMR rarely reads it).

4. **Emotion-engine ↔ sfizz integration** (deferred by the human to "last"): route
   `play.py --instrument <string/wind> --emotion <X>` through `sfizz_path` so the emotion
   engine's dynamics feed the CC1 curve. Currently piano→FluidSynth, strings→sfizz are
   separate paths; this unifies them behind the §8.1 engine interface.

---

## 9. Research grounding (with links)

Expressive performance (the emotion engine + conductor):
- KTH rule system / Director Musices — Friberg, Bresin, Sundberg, "Overview of the KTH rule
  system for musical performance" (2006).
- Bresin & Friberg, "Emotion rendering in music: range and characteristic values of seven
  musical variables" (Cortex, 2011) — the emotion→parameter values.
- Cancino-Chacón et al., "Computational Models of Expressive Music Performance: A
  Comprehensive and Critical Review" (Frontiers in Digital Humanities, 2018) — field survey.
  https://www.frontiersin.org/journals/digital-humanities/articles/10.3389/fdigh.2018.00025/full
- partitura + Basis Mixer (CPJKU): https://github.com/CPJKU/partitura (arXiv 2206.01071).
- VirtuosoNet (DL expressive piano): https://github.com/jdasam/virtuosoNet
- User control / "you are the conductor": CPJKU `con-espressione`
  https://github.com/CPJKU/con-espressione ; Con Espressione Game (arXiv 2008.02194);
  "User Curated Shaping of Expressive Performances" (arXiv 1906.06428); RenderBox (arXiv 2502.07711).
- ASAP dataset (aligned scores + performances) — source of real tempo/dynamics curves.

OMR:
- oemer https://github.com/BreezeWhite/oemer ; homr https://github.com/liebharc/homr ;
  Audiveris https://github.com/Audiveris/audiveris ; Sheet Music Transformer (arXiv 2402.07596,
  2405.12105); Sheet Music Benchmark (arXiv 2506.10488).
- Intermediate-format principle: image → **MusicXML/MEI** (notation-semantic) → MIDI. Never
  OMR→MIDI directly (MIDI can't hold notation relationships). Metrics: SER, TEDn, MV2H, OMR-NED.

Samples / synthesis:
- Salamander Grand (freepats / sfzinstruments); Sonatina SSO (peastman/sso, CC0);
  GeneralUser GS (mrbumpy409); sfizz (sfztools/sfizz); SFZ opcodes for CC-controlled dynamics.

---

## 10. How to run (quick reference; full rules in CLAUDE.md)

```bash
cd ~/Desktop/AI_MAC/Projects/score-emotion-player
# emotion playback (piano)
python3 play.py samples/demo.musicxml --from-musicxml --emotion sad
# OMR a printed score (best engine for dense print)
python3 play.py score.pdf --engine audiveris --emotion tender
# accompaniment-only from a soloist+piano score
python3 play.py duet.musicxml --from-musicxml --part piano --emotion sad
# best piano timbre
python3 play.py x.mid --from-musicxml --soundfont salamander --sustain
# real-sample single instrument (sfizz + SSO)
python3 src/sfizz_path.py score.mid --instrument cello -o out/cello
# auto-accompaniment from a melody
python3 src/accompany.py melody.mid --style arpeggio -o out/acc.musicxml
# multi-track orchestral render
python3 src/orchestra.py score.mid -o out/orchestra
# measure OMR accuracy against ground truth
python3 src/eval_omr.py --gt truth.musicxml --omr recognised.musicxml
```
