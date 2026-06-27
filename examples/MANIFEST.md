# examples/ — demo audio manifest

Every file here was **rendered by this project** from a **public-domain composition**
(J.S. Bach, d. 1750; W.A. Mozart, d. 1791) using the free sample libraries listed in
[`../NOTICE.md`](../NOTICE.md). No copyrighted material is included. Where the
**Salamander Grand Piano** library is used, the CC-BY 3.0 attribution
(*"Salamander Grand Piano, Alexander Holm"*) is satisfied by `NOTICE.md`.

| File | Report § | Composition (PD) | Sample library / engine | What it demonstrates |
|---|---|---|---|---|
| `demo_happy.mp3` | §3.1 | Original 4-bar demo fixture | FluidSynth + GeneralUser GS | Emotion = **happy** (fast, bright, light) |
| `demo_sad.mp3` | §3.1 | Original 4-bar demo fixture | FluidSynth + GeneralUser GS | Emotion = **sad** (slow, soft, legato, long) |
| `demo_tense.mp3` | §3.1 | Original 4-bar demo fixture | FluidSynth + GeneralUser GS | Emotion = **tense** (fastest, clipped, widest dynamics) |
| `brandenburg1_MIX2.mp3` | §4 | Bach, *Brandenburg Concerto No. 1* BWV 1046 (Mutopia) | sfizz + Sonatina SSO | Ensemble with **static** balance (baseline) |
| `brandenburg1_CONDUCTOR.mp3` | §4 | Bach, *Brandenburg Concerto No. 1* BWV 1046 (Mutopia) | sfizz + Sonatina SSO | Same source with the **conductor** (Layer A shared rubato + Layer B time-varying voice balance) active |
| `nachtmusik_mov1.mp3` | §2, §4 | Mozart, *Eine kleine Nachtmusik* K.525, mvt 1 (Mutopia) | sfizz + Sonatina SSO | Clean multi-part orchestral render end-to-end |
| `vln_SSO.mp3` | §5 | Bach violin line (PD) | sfizz + **Sonatina SSO** (CC0) | Free-sample string realism — library A |
| `vln_VPO.mp3` | §5 | Bach violin line (PD) | sfizz + **Virtual Playing Orchestra** | Free-sample string realism — library B (≈ A by ear: the ceiling) |
| `vln_RAVE_input.mp3` | §5 | Bach violin line (PD) | sfizz + SSO (pre-RAVE) | **Input** to neural timbre-transfer |
| `vln_RAVE_output.mp3` | §5 | Bach violin line (PD) | RAVE neural VAE (`torch.jit`) | **Output** of neural transfer — *worse* (VAE artefacts); the negative result |

## Notes on the A/B pairs

- **Conductor A/B** (`brandenburg1_MIX2` → `brandenburg1_CONDUCTOR`): same rendered stems; the
  only difference is whether the two conductor layers are applied. Listen for the lead line
  moving between instruments and the ensemble breathing into phrase ends.
- **Free-sample ceiling** (`vln_SSO` vs `vln_VPO`): two independent free libraries sound
  essentially the same — evidence the limit is the *recorded material*, not one library's quality.
- **Neural negative result** (`vln_RAVE_input` vs `vln_RAVE_output`): RAVE runs faster than real
  time on this CPU but degrades quality; it is a compression autoencoder, not a hi-fi upgrade.

See [`../TECHNICAL_REPORT.md`](../TECHNICAL_REPORT.md) for the full discussion and
[`../NOTICE.md`](../NOTICE.md) for licensing.
