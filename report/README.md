# BrighterWorks IEEE Access report

Source for the project report: `brighterworks_ieee.tex`, built with the local
`ieeeaccess.cls` and the screenshots in `figures/`.

## Build

The class is not part of a stock TeX Live installation, so it is vendored here.
Any XeLaTeX-capable toolchain works.

With Tectonic (recommended; downloads packages on demand):

```sh
./bin/tectonic -X compile --keep-logs brighterworks_ieee.tex
```

With a TeX Live installation:

```sh
xelatex brighterworks_ieee.tex
xelatex brighterworks_ieee.tex   # second pass resolves references
```

The output is `brighterworks_ieee.pdf` (currently 11 pages). The `bin/`
directory and build artefacts are ignored by git; download Tectonic from
<https://tectonic-typesetting.github.io/> if it is not present.

## Layout

| Path | Purpose |
| --- | --- |
| `brighterworks_ieee.tex` | Main source: abstract, 12 sections, appendix, references. |
| `ieeeaccess.cls` | Vendored IEEE Access class, patched for XeTeX and CMYK. |
| `figures/` | Desktop (2880x1800) and mobile (780x1688) screenshots. |
| `images/` | Logos and bullets required by the class. |

## Class patches

The vendored class differs from the upstream copy in three small ways, all
required to build outside the IEEE production toolchain:

1. The spot-colour branch is replaced with a CMYK `accessblue` definition so
   XeTeX does not fail on the missing spot colour.
2. `\year` is saved before `\documentclass` and restored afterwards, and
   `\theyear` is set to 2026 so the running footer shows the correct year.
3. `\thesectiondis` in `\appendices` no longer leaves a stray period, which
   previously produced an overfull box.

## Figures

Screenshots were captured from the running app with a Chrome DevTools Protocol
driver against the seeded database. Test accounts used:

| Role | Email | Password |
| --- | --- | --- |
| Admin | `office@makerere.ac.ug` | `password123` |
| Student | `amina@makerere.ac.ug` | `password123` |
| Employer | `hiring@lumenlabs.example` | `password123` |

Re-capture after UI changes so the figures match the shipped interface.
