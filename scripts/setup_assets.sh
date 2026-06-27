#!/usr/bin/env bash
# =============================================================================
#  setup_assets.sh — fetch the third-party assets that are NOT in this repo.
#
#  This repository deliberately does not redistribute the large sample libraries
#  or the OMR/synth engines (size + licensing). This script documents — and where
#  the source is a stable direct download, automates — obtaining them. It does NOT
#  require root; everything lands under $TOOLS (default ~/Desktop/AI_MAC/tools),
#  which is the layout src/config.py expects. Override with: TOOLS=/path bash scripts/setup_assets.sh
#
#  Licences are summarised in NOTICE.md. Nothing here downloads copyrighted music.
#  Run with --auto to actually download the two small, stable assets (SSO, GeneralUser);
#  by default it only PRINTS the plan so you can review before fetching ~GBs.
# =============================================================================
set -euo pipefail

TOOLS="${TOOLS:-$HOME/Desktop/AI_MAC/tools}"
AUTO=0
[[ "${1:-}" == "--auto" ]] && AUTO=1

SF_DIR="$TOOLS/audio/soundfonts"
SSO_DIR="$TOOLS/audio/sso"
VPO_DIR="$TOOLS/audio/vpo"

say()  { printf '\n\033[1m== %s\033[0m\n' "$*"; }
note() { printf '   %s\n' "$*"; }

say "Target tools directory: $TOOLS"
note "(set TOOLS=... to relocate; src/config.py points here by default)"
mkdir -p "$SF_DIR" "$SSO_DIR" "$VPO_DIR"

# -----------------------------------------------------------------------------
say "1) Sonatina Symphonic Orchestra (SSO) — CC0 public domain  [REQUIRED for the orchestra]"
note "Repo: https://github.com/peastman/sso   (43 instruments, SFZ; played by sfizz)"
note "Unpack so the path becomes:  $SSO_DIR/Sonatina Symphonic Orchestra/"
if [[ $AUTO -eq 1 ]]; then
  note "downloading SSO ..."
  curl -L -o "$SSO_DIR/sso.zip" \
    "https://github.com/peastman/sso/archive/refs/heads/master.zip"
  ( cd "$SSO_DIR" && unzip -q -o sso.zip && rm -f sso.zip )
  note "done (verify the inner folder name matches config.SSO_DIR)."
else
  note "[plan only] re-run with --auto to download, or fetch manually."
fi

# -----------------------------------------------------------------------------
say "2) GeneralUser GS SoundFont — free licence (credit S. Christian Collins)  [default GM]"
note "Place as: $SF_DIR/GeneralUser-GS.sf2"
note "Source: https://github.com/mrbumpy409/GeneralUser-GS (or schristiancollins.com)"
if [[ $AUTO -eq 1 ]]; then
  note "Fetch the .sf2 from the release/assets and save to the path above."
  note "(URL layout changes between releases — left manual on purpose.)"
fi

# -----------------------------------------------------------------------------
say "3) Salamander Grand Piano — CC-BY 3.0 (ATTRIBUTION REQUIRED: Alexander Holm)  [best piano]"
note "~1.3 GB, 16 velocity layers. Place the .sf2 under:"
note "  $SF_DIR/SalamanderGrandPiano-SF2-V3+20200602/SalamanderGrandPiano-V3+20200602.sf2"
note "Source: freepats / sfzinstruments mirrors of the Salamander V3 SF2."
note "If you publish renders made with it, credit 'Salamander Grand Piano, Alexander Holm'."

# -----------------------------------------------------------------------------
say "4) Virtual Playing Orchestra (VPO) — free licence  [optional; ~600 MB]"
note "Drop-in SFZ alternative to SSO (≈ same quality by ear). Source: virtualplaying.com"
note "Unpack under: $VPO_DIR/Virtual-Playing-Orchestra3/"

# -----------------------------------------------------------------------------
say "5) Engines built from source (no apt redistribution here)"
note "sfizz 1.2.3  -> https://github.com/sfztools/sfizz   (needs libsndfile dev headers once)"
note "  build:  cmake -B build -DSFIZZ_RENDER=ON && cmake --build build"
note "  expected binary: $TOOLS/sfizz-1.2.3/build/library/bin/sfizz_render"
note "Audiveris 5.6.0 -> https://github.com/Audiveris/audiveris  (Java 21; ./gradlew installDist)"
note "  expected launcher: $TOOLS/audiveris/app/build/install/app/bin/Audiveris"
note "oemer / homr -> pip install (see requirements.txt)."

# -----------------------------------------------------------------------------
say "6) FFmpeg"
note "Any recent ffmpeg binary at: $TOOLS/ffmpeg/ffmpeg  (or adjust config.FFMPEG)."

say "Done. See NOTICE.md for every licence. Public-domain scores are included in samples/."
