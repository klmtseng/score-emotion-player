# NOTICE — Licensing & Attribution Ledger

This file is the authoritative licensing record for **score-emotion-player**. It
distinguishes (1) the code in this repository, (2) third-party software and sample
libraries the system *uses* but does **not** redistribute, (3) the public-domain
musical works included as fixtures and demo audio, and (4) copyrighted material that
was encountered during development and is **deliberately excluded** from this repo.

If anything here is unclear or you believe a file is misattributed, please open an
issue — the project's standing policy is to render and publish **public-domain
compositions only**.

---

## 1. This repository's code

- **Licence:** MIT (see [`LICENSE`](LICENSE)).
- **Copyright:** © 2026 klmtseng.
- Covers the Python source under `src/`, `play.py`, the build/setup scripts, and the
  documentation (`README.md`, `ARCHITECTURE.md`, `PROGRESS.md`, `TECHNICAL_REPORT.md`,
  `paper/`). The MIT licence covers **code only** — not the items in §2–§3.

---

## 2. Third-party software & sample libraries (used, NOT redistributed)

None of these are bundled in this repo. `scripts/setup_assets.sh` documents how to
obtain them. Their own licences govern their use; the relevant terms are noted below.

### 2a. Sample libraries (audio samples)

| Library | Licence | Attribution / notes |
|---|---|---|
| **Salamander Grand Piano** (Yamaha C5, 48kHz, 16 velocity layers) | **CC-BY 3.0** | **Attribution required:** *"Salamander Grand Piano, Alexander Holm"*. Used for the best-quality piano renders. Because CC-BY requires credit when output is published, this attribution also covers any piano demo audio in `examples/`. |
| **Sonatina Symphonic Orchestra (SSO)** v4.0 (`peastman/sso`) | **CC0 1.0** (public domain dedication) | No attribution required; credited here as a courtesy. The 43-instrument orchestra used by sfizz. |
| **Virtual Playing Orchestra (VPO)** v3 | Free / no-cost licence (samples drawn from CC-licensed sources; redistribution of the bundle per its own terms) | Tested as an SSO alternative; not redistributed here. |
| **GeneralUser GS** (S. Christian Collins) | Free licence permitting use & redistribution with credit | Default GM SoundFont. Credit: *GeneralUser GS by S. Christian Collins*. |
| **FluidR3 GM** (Frank Wen) | MIT-style / free | Legacy thin GM SoundFont. |

### 2b. Software / engines

| Tool | Licence | Use |
|---|---|---|
| **sfizz** 1.2.3 (`sfztools/sfizz`) | BSD-2-Clause | SFZ sample playback (built from source locally). |
| **FluidSynth** (via `pyfluidsynth` + pygame's bundled `libfluidsynth`) | LGPL-2.1 | Headless SoundFont synthesis. Loaded as a shared library, not modified or redistributed. |
| **Audiveris** 5.6.0 | **AGPL-3.0** | OMR of dense printed scores. Used as an **external command-line tool** only — not linked into or bundled with this repo's code. |
| **oemer** (`BreezeWhite/oemer`) | MIT / Apache-2.0 (per upstream) | OMR (CNN). Installed via pip. |
| **homr** (`liebharc/homr`) | per upstream | OMR (TrOMR transformer). Installed via pip. |
| **music21, mido, partitura, verovio, FFmpeg** | their respective open-source licences | Symbolic I/O, rendering, audio encoding. FFmpeg binary is invoked, not redistributed. |

---

## 3. Musical works included in this repo

All compositions included as fixtures or rendered into demo audio are in the **public
domain** (composers deceased > 70 years): **J.S. Bach** (d. 1750), **W.A. Mozart**
(d. 1791). The specific *digital editions* are sourced as follows:

| File(s) in repo | Work | Source | Status |
|---|---|---|---|
| `samples/nachtmusik/MozartWA-KV525-mov-*.mid` | Mozart, *Eine kleine Nachtmusik*, K.525 | **Mutopia Project** | PD composition; Mutopia edition placed in the public domain / CC. |
| `samples/orchestra/score-1.mid` | J.S. Bach, *Brandenburg Concerto No. 1*, BWV 1046 | **Mutopia Project** | PD / Mutopia. |
| `samples/strings/cello/bwv1007-1.mid` | J.S. Bach, *Cello Suite No. 1*, BWV 1007, Prélude | **Mutopia Project** | PD / Mutopia. |
| `samples/demo.musicxml`, `samples/dense_piano.musicxml`, `samples/duet_test.musicxml`, `samples/demo_render.png` | Original test fixtures (engraved by this project) | This project | © 2026 klmtseng, MIT. |

> *Mutopia Project editions are distributed under public-domain / Creative Commons
> terms; see https://www.mutopiaproject.org. We thank the Mutopia volunteer typesetters.*

### Demo audio (`examples/`)

Every file in `examples/` was **rendered by this project** from the public-domain
compositions above, using the sample libraries in §2a. Specifically:

- Renders use **Salamander Grand Piano** (CC-BY 3.0, *Alexander Holm*), **Sonatina SSO**
  (CC0), **Virtual Playing Orchestra**, and/or **GeneralUser GS** (S. C. Collins).
- The CC-BY attribution for Salamander (where used) is satisfied by this NOTICE.
- See [`examples/MANIFEST.md`](examples/MANIFEST.md) for the per-file mapping of
  audio → composition → sample library → render settings.

---

## 4. Materials deliberately EXCLUDED (encountered in development, NOT in this repo)

During development, several copyrighted or non-redistributable files were handled
**transiently** for testing and are **excluded** via [`.gitignore`](.gitignore). They
are **not** present in this repository and were never rendered/published as deliverables:

| Material | Why excluded |
|---|---|
| 五月天 / **Mayday** medley arrangement (mislabelled "Karlowicz"; explicit © *BEN, Chen-Yu YU 2021-2023*) | Copyrighted songs **and** copyrighted arrangement. Declined to render. |
| **Jay Chou** 周杰倫《幸福》(`jaychou_xingfu`) | Copyrighted contemporary song. |
| **flutetunes** melodies (`ft_campanella`, `scheherazade_theme`) | Free for personal/educational use only; redistribution not permitted. |
| Third-party **MuseScore** Scheherazade arrangement screenshots (`scheherazade_score/`) | Uploader-copyrighted arrangement (PD composition, but the engraving is not ours to redistribute). |
| **Pollen** "La Campanella" MIDI (`paganini_campanella.mid`) | Carried PRS/MCPS rights. |
| **Liszt** *La Campanella* scanned anthology PDF + page renders (`campanella_*`, `lacamp_*`, etc.) | PD composition, but this scanned edition's provenance is a third-party scan; excluded out of caution. |
| Large third-party **sample libraries** (`*.sf2`, `*.sfz`, VPO/SSO bundles, `*.zip`) | Not ours to redistribute; downloaded by the user via `scripts/setup_assets.sh`. |

---

*Policy: this project renders and publishes audio from **public-domain compositions
only**. Copyright status of any user-supplied score is checked before audio is
generated or delivered.*
