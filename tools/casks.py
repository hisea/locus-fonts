"""Homebrew casks: python tools/casks.py <homebrew-tap checkout> [version]

Writes Casks/font-locus-mono*.rb into the tap, one cask per release zip,
with the checksums from release/<version>/SHA256SUMS (run tools/release.py first).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "https://github.com/hisea/locus-fonts"
STYLES = ["Regular", "Italic", "Book", "BookItalic", "Bold", "BoldItalic"]
PACKAGES = {
    # package: (cask token, name, what it adds)
    "LocusMono": ("font-locus-mono", "Locus Mono", ""),
    "LocusMonoCN": ("font-locus-mono-cn", "Locus Mono CN", " with Chinese (one hanzi = two cells)"),
    "LocusMonoNF": ("font-locus-mono-nf", "Locus Mono NF", " with Nerd Font icons"),
    "LocusMonoCNNF": ("font-locus-mono-cn-nf", "Locus Mono CN NF", " with Chinese and Nerd Font icons"),
    "LocusMonoSquare": ("font-locus-mono-square", "Locus Mono Square", ""),
    "LocusMonoSquareCN": ("font-locus-mono-square-cn", "Locus Mono Square CN", " with Chinese (one hanzi = two cells)"),
    "LocusMonoSquareNF": ("font-locus-mono-square-nf", "Locus Mono Square NF", " with Nerd Font icons"),
    "LocusMonoSquareCNNF": ("font-locus-mono-square-cn-nf", "Locus Mono Square CN NF", " with Chinese and Nerd Font icons"),
}


def cask(pkg, version, sha):
    token, name, adds = PACKAGES[pkg]
    shape = "squarer variant of Locus Mono" if "Square" in pkg else "monospace font for code and agent output"
    fonts = "\n".join(f'  font "{pkg}-#{{version}}/{pkg}-{st}.ttf"' for st in sorted(STYLES))
    return f'''cask "{token}" do
  version "{version}"
  sha256 "{sha}"

  url "{REPO}/releases/download/v#{{version}}/{pkg}-#{{version}}.zip"
  name "{name}"
  desc "{shape[0].upper() + shape[1:] + adds}"
  homepage "https://hisea.me/locus-mono/"

  livecheck do
    url :url
    strategy :github_latest
  end

{fonts}

  zap :not_required
end
'''


def main():
    tap = Path(sys.argv[1]).resolve()
    version = sys.argv[2] if len(sys.argv) > 2 else "0.1.0"
    sums = {}
    for line in (ROOT / "release" / version / "SHA256SUMS").read_text().splitlines():
        sha, f = line.split()
        sums[f] = sha
    out = tap / "Casks"
    out.mkdir(exist_ok=True)
    for pkg, (token, _, _) in PACKAGES.items():
        (out / f"{token}.rb").write_text(cask(pkg, version, sums[f"{pkg}-{version}.zip"]))
        print(out / f"{token}.rb")


if __name__ == "__main__":
    main()
