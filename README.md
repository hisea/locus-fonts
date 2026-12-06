# Locus Mono

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
  <img alt="Locus Mono type specimen: the name set on its metric grid (ascender 755, cap height 715, x-height 552, descender -203), with two families, three weights, six styles each and two cells per hanzi" src="assets/banner-light.svg">
</picture>

A monospace for reading code and the long text that coding agents write.
Built from [Iosevka](https://github.com/be5invis/Iosevka), with a Chinese
companion that merges [LXGW WenKai Mono](https://github.com/lxgw/LxgwWenKai)
so one hanzi takes exactly two cells.

| Family | What it is |
|---|---|
| **Locus Mono** | Latin, Greek, Cyrillic, symbols, box drawing, Braille |
| **Locus Mono CN** | Locus Mono + LXGW WenKai Mono for Chinese, Japanese and Korean |
| **Locus Mono NF** / **Locus Mono CN NF** | The above with the Nerd Fonts icon sets |
| **Locus Mono Square** (+ CN, NF, CN NF) | The same design with squarer rounds and flatter, more open terminals |

Each family has Regular, Book and Bold, each with an italic.

## Design

- A 0.6 em cell and a tall x-height (0.55 em) for small terminal sizes.
- Squarish rounds, a dotted zero, a flat-tailed `l`, a serifed `i`, a single-storey `g`.
- Generous line height (1.32) and large punctuation dots, so `.` `,` `:` `;` read at a glance.
- Arrows, box drawing and the status symbols agent TUIs use (`⏺ ⎿ ✻ ✶ ⏵ ● ○ ▶ ✓ ✗ ⠋`)
  are exactly one cell wide.
- In the CN family, hanzi sit on the Latin baseline and are scaled to match the Latin
  weight and size. Bold hanzi are WenKai Mono Medium, emboldened.

## Install

With Homebrew on macOS:

```bash
brew install --cask hisea/tap/font-locus-mono-cn-nf
```

Every package has a cask: `font-locus-mono`, `-cn`, `-nf`, `-cn-nf`, and the
same four for Square (`font-locus-mono-square-cn-nf` and so on).

Or download from [Releases](https://github.com/hisea/locus-fonts/releases): `LocusMono-All-<version>.zip`
has every package, one folder each; or take one package,
open the `.ttf` files and install them. Then set the font family:

```
# Ghostty
font-family = "Locus Mono CN NF"
```

```jsonc
// VS Code
"editor.fontFamily": "'Locus Mono CN', monospace"
```

## Build

`build-all.sh` fetches pinned upstream releases (Iosevka v34.9.2, LXGW WenKai v1.530,
Nerd Fonts v3.5.1) and builds everything into `out/`. It needs Node, FontForge and a
Python venv in `.venv` with `fonttools shapely skia-pathops numpy pillow
opentype-sanitizer brotli uharfbuzz`. `tools/release.py` packages `out/` into
`release/<version>/`; `tools/casks.py <tap>` then writes the Homebrew casks.

| File | Role |
|---|---|
| `iosevka-plans.toml` | The Iosevka build plans |
| `make_cn.py` | Merges LXGW WenKai Mono into the CN families |
| `tools/banner.py` | Draws this README's banner from the fonts' own outlines |
| `tools/poster.py` | Renders the social posters in `assets/` |
| `tools/casks.py` | Writes the Homebrew casks for `hisea/homebrew-tap` |
| `tools/fix_glyphs.py` | Redraws `⎿` as a small corner on the baseline |
| `tools/patch_iosevka.sh` | Lets build plans override the terminal hook depths |
| `make_nerd.py` | Grafts the Nerd Fonts icons (taken from the official patcher's output) |
| `tools/check_symbols.py` | Checks agent TUI symbols are present and one cell wide |
| `build.py`, `engine.py`, `make_script.py` | Locus Mono Script, an unreleased work in progress (`SCRIPT=1`) |

## License

The fonts are licensed under the [SIL Open Font License 1.1](OFL.txt).
Locus Mono is a modified version of Iosevka. The CN fonts include glyphs from
LXGW WenKai Mono (SIL OFL 1.1, see `OFL-LXGW-WenKai.txt` in the release; its
Reserved Font Names are not used). The NF fonts include the Nerd Fonts glyph
sets under their own licenses, shipped in `licenses/`.

The build scripts (everything except the fonts) are MIT licensed ([LICENSE](LICENSE)).
