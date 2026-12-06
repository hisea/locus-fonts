#!/bin/sh
# Build the Locus Mono family.
#
#   Locus Mono         customized Iosevka build (iosevka-plans.toml, plan LocusMono)
#   Locus Mono CN      Locus Mono + LXGW WenKai Mono for CJK (make_cn.py)
#   Locus Mono Square  plan LocusMonoSquare: squarer rounds, flatter terminals; also CN
#   ... NF             Nerd Font icons grafted in (make_nerd.py), for each of the above
#   Locus Mono Script  paused: Iosevka plan LocusMonoScript + a-z and 0-9 redrawn by
#                      engine.py (make_script.py); built only with SCRIPT=1
#
# Needs: git, node + npm, ttfautohint not required (unhinted TTF), fontforge, gh or curl,
# and a Python venv in .venv with: fonttools shapely skia-pathops numpy pillow
# opentype-sanitizer brotli uharfbuzz
set -e
cd "$(dirname "$0")"

IOSEVKA_TAG=v34.9.2
WENKAI_TAG=v1.530
NERD_TAG=v3.5.1

# ---- upstream sources, pinned ----
if [ ! -d iosevka ]; then
  git clone --depth 1 --branch "$IOSEVKA_TAG" https://github.com/be5invis/Iosevka.git iosevka
  (cd iosevka && npm install)
fi
cp iosevka-plans.toml iosevka/private-build-plans.toml
sh tools/patch_iosevka.sh

mkdir -p vendor/wenkai vendor/nerd-fonts
if [ ! -f vendor/wenkai/LXGWWenKaiMono-Medium.ttf ]; then
  base="https://github.com/lxgw/LxgwWenKai/releases/download/$WENKAI_TAG"
  curl -sSLf -o vendor/wenkai/LXGWWenKaiMono-Medium.ttf "$base/LXGWWenKaiMono-Medium.ttf"
  curl -sSLf -o vendor/wenkai/OFL.txt "https://raw.githubusercontent.com/lxgw/LxgwWenKai/$WENKAI_TAG/OFL.txt"
fi
if [ ! -f vendor/nerd-fonts/font-patcher ]; then
  curl -sSLf -o vendor/nerd-fonts/FontPatcher.zip \
    "https://github.com/ryanoasis/nerd-fonts/releases/download/$NERD_TAG/FontPatcher.zip"
  (cd vendor/nerd-fonts && unzip -q -o FontPatcher.zip)
  curl -sSLf -o vendor/nerd-fonts/LICENSE-nerd-fonts \
    "https://raw.githubusercontent.com/ryanoasis/nerd-fonts/$NERD_TAG/LICENSE"
fi

# ---- Locus Mono ----
(cd iosevka && npm run build -- ttf-unhinted::LocusMono)
mkdir -p out/sans
cp iosevka/dist/LocusMono/TTF-Unhinted/*.ttf out/sans/
cp OFL.txt out/sans/OFL.txt
.venv/bin/python tools/fix_glyphs.py out/sans/LocusMono-*.ttf   # ⎿ redrawn

# ---- Locus Mono Square: squarer rounds, flatter terminals ----
(cd iosevka && npm run build -- ttf-unhinted::LocusMonoSquare)
mkdir -p out/square
cp iosevka/dist/LocusMonoSquare/TTF-Unhinted/*.ttf out/square/
cp OFL.txt out/square/OFL.txt
.venv/bin/python tools/fix_glyphs.py out/square/LocusMonoSquare-*.ttf

# ---- Locus Mono Script (paused) ----
if [ "${SCRIPT:-0}" = 1 ]; then
  (cd iosevka && npm run build -- ttf-unhinted::LocusMonoScript)
  mkdir -p out/scriptbase
  cp iosevka/dist/LocusMonoScript/TTF-Unhinted/*.ttf out/scriptbase/
  .venv/bin/python make_script.py
fi

# ---- Locus Mono CN, then the Nerd Font variants ----
.venv/bin/python make_cn.py cn square-cn
.venv/bin/python make_nerd.py sans cn square square-cn
