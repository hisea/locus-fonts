"""Package a release from out/: python tools/release.py

Writes release/<version>/ with one zip per member and a SHA256SUMS file:
  LocusMono-<v>.zip          Locus Mono, TTF
  LocusMono-<v>-woff2.zip    Locus Mono, WOFF2 for the web
  LocusMonoCN-<v>.zip        Locus Mono CN (LXGW WenKai Mono for CJK), TTF
  LocusMonoNF-<v>.zip        Locus Mono NF (Nerd Font icons), TTF
  LocusMonoCNNF-<v>.zip      Locus Mono CN NF, TTF
  LocusMonoSquare{,CN,NF,CNNF}-<v>.zip   the same four for Locus Mono Square
  LocusMono-All-<v>.zip      all eight TTF packages above, one folder each
Every zip carries the licenses its fonts need. The version comes from the fonts.
"""
import hashlib
import io
import zipfile
from pathlib import Path

from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"

README = """{name} {version}
https://github.com/hisea/locus-fonts

Install: open the .ttf files and click Install (macOS Font Book, Windows),
or copy them to ~/.local/share/fonts (Linux). In a terminal or editor set the
font family to "{name}".

{extra}Licenses: see the license files in this folder.
"""


def version():
    v = TTFont(OUT / "sans" / "LocusMono-Regular.ttf", lazy=True)["name"].getDebugName(5)
    return v.split()[1].split(";")[0]     # "Version 0.1.0" -> 0.1.0


def woff2(path):
    f = TTFont(path)
    f.flavor = "woff2"
    b = io.BytesIO()
    f.save(b)
    return b.getvalue()


def package(dst, name, fonts, licenses, extra="", convert=None):
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        top = dst.stem
        for f in fonts:
            if convert:
                z.writestr(f"{top}/{f.stem}.woff2", convert(f))
            else:
                z.write(f, f"{top}/{f.name}")
        for lic in licenses:
            if lic.is_dir():
                for g in sorted(lic.iterdir()):
                    z.write(g, f"{top}/{lic.name}/{g.name}")
            else:
                z.write(lic, f"{top}/{lic.name}")
        z.writestr(f"{top}/README.txt", README.format(name=name, version=v, extra=extra))
    print(dst.name, f"{dst.stat().st_size / 1e6:.1f} MB")


v = version()
rel = ROOT / "release" / v
rel.mkdir(parents=True, exist_ok=True)
ofl, wk = ROOT / "OFL.txt", OUT / "cn" / "OFL-LXGW-WenKai.txt"
nf_lic = OUT / "nf" / "licenses"
cn_note = ("Chinese, Japanese and Korean come from LXGW WenKai Mono (SIL OFL 1.1),\n"
           "scaled so one hanzi takes exactly two cells.\n\n")
nf_note = "Icons: the Nerd Fonts glyph sets, one cell wide.\n\n"

package(rel / f"LocusMono-{v}.zip", "Locus Mono", sorted((OUT / "sans").glob("LocusMono-*.ttf")), [ofl])
package(rel / f"LocusMono-{v}-woff2.zip", "Locus Mono", sorted((OUT / "sans").glob("LocusMono-*.ttf")),
        [ofl], convert=woff2)
package(rel / f"LocusMonoCN-{v}.zip", "Locus Mono CN", sorted((OUT / "cn").glob("LocusMonoCN-*.ttf")),
        [ofl, wk], cn_note)
package(rel / f"LocusMonoNF-{v}.zip", "Locus Mono NF", sorted((OUT / "nf").glob("LocusMonoNF-*.ttf")),
        [ofl, nf_lic], nf_note)
package(rel / f"LocusMonoCNNF-{v}.zip", "Locus Mono CN NF", sorted((OUT / "nf").glob("LocusMonoCNNF-*.ttf")),
        [ofl, wk, nf_lic], cn_note + nf_note)

for fam, d in (("Locus Mono Square", "square"),):
    ps = fam.replace(" ", "")
    package(rel / f"{ps}-{v}.zip", fam, sorted((OUT / d).glob(f"{ps}-*.ttf")), [ofl])
    package(rel / f"{ps}CN-{v}.zip", fam + " CN", sorted((OUT / f"{d}-cn").glob(f"{ps}CN-*.ttf")),
            [ofl, wk], cn_note)
    package(rel / f"{ps}NF-{v}.zip", fam + " NF", sorted((OUT / "nf").glob(f"{ps}NF-*.ttf")),
            [ofl, nf_lic], nf_note)
    package(rel / f"{ps}CNNF-{v}.zip", fam + " CN NF", sorted((OUT / "nf").glob(f"{ps}CNNF-*.ttf")),
            [ofl, wk, nf_lic], cn_note + nf_note)

# everything in one download: the eight TTF zips, each as its own folder
members = [z for z in sorted(rel.glob(f"LocusMono*-{v}.zip")) if "-All-" not in z.name]
all_zip = rel / f"LocusMono-All-{v}.zip"
with zipfile.ZipFile(all_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as out:
    for m in members:
        with zipfile.ZipFile(m) as src:
            for info in src.infolist():
                out.writestr(f"{all_zip.stem}/{info.filename}", src.read(info))
    out.writestr(f"{all_zip.stem}/README.txt", README.format(
        name="Locus Mono (all packages)", version=v,
        extra="One folder per package. Most people need only one: LocusMonoCNNF has\n"
              "Chinese and Nerd Font icons; LocusMonoSquareCNNF is the same in Square.\n"
              "Installing several is fine: each has its own family name.\n\n"))
print(all_zip.name, f"{all_zip.stat().st_size / 1e6:.1f} MB")

sums = "".join(f"{hashlib.sha256(z.read_bytes()).hexdigest()}  {z.name}\n" for z in sorted(rel.glob("*.zip")))
(rel / "SHA256SUMS").write_text(sums)
