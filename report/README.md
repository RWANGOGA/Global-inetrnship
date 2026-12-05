# BrighterWorks technical report

Source for the project report: `brighterworks_ieee.tex`, built with the local
`ieeeaccess.cls` and the screenshots in `figures/`.

The report is written as project documentation for the COE 2105 Entrepreneurship course unit, not as a research paper. It
contains a case study, formal functional and non-functional requirements, the
architecture and data design, implementation and test evidence, a sustainability
plan with revenue and cost models, operations guidance, a developer guide, a user
manual, and a traceability matrix.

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

The output is `brighterworks_ieee.pdf` (currently 16 pages). The `bin/`
directory and build artefacts are ignored by git; download Tectonic from
<https://tectonic-typesetting.github.io/> if it is not present.

## Layout

| Path | Purpose |
| --- | --- |
| `brighterworks_ieee.tex` | Main source: executive summary, 12 sections, 4 appendices, references. |
| `ieeeaccess.cls` | Vendored IEEE Access class, patched for XeTeX, CMYK, and report front matter. |
| `figures/` | Desktop (2880x1800) and mobile (780x1688) screenshots. |
| `make_slides.py` | Builds the 22-slide PowerPoint deck from the same screenshots. |
| `brighterworks_slides.pptx` | Presentation deck, 16:9, with speaker-ready captions. |
| `brighterworks_slides.pdf` | PDF export of the deck for submission or projection. |

## Presentation deck

The deck is generated with `python-pptx` so the visuals, tables, and picture
frames stay consistent with the report. Rebuild it after changing screenshots:

```sh
python3 make_slides.py
```

That writes `brighterworks_slides.pptx`. The checked-in PDF is exported from
PowerPoint (`File > Export > PDF`), which preserves the 16:9 page size and the
image quality. The deck contains a title slide, agenda, assignment and team,
problem, portal overview, case study, dashboard contact sheet, one slide for each
student, job seeker, employer, and admin dashboard, the AI career assistant,
billing from the student and placement-office seats, matching, architecture,
testing, sustainability, a feature roadmap and maintenance plan, and closing
slides. Every content slide carries its own pale screenshot background, so the
imagery changes page by page; the title and closing slides use blurred campus
photography. All report tables and slide tables use full borders.
| `images/` | Logos and bullets required by the class. |

## Report structure

1. Introduction: context, problem, objectives, scope, methodology, and report organisation.
2. Project team and deliverables: course-unit context, assigned topic, team table on the title page, deployed API, API documentation, and source repository.
3. Case study: Makerere University placement office, existing process, walkthrough, outcomes, lessons.
4. Requirements: actors, 24 functional requirements, 14 non-functional requirements, constraints, priorities.
5. System analysis and design: architecture, domain model, use cases, data dictionary, API, deployment.
6. Implementation: public, student, employer, and admin workflows; matching; billing; responsive design.
7. Testing and evaluation: 247 automated tests, functional verification, latency, case-study evaluation.
8. Sustainability plan: revenue streams, cost structure, break-even, pricing, go-to-market, three-year projection, risks, social/environmental/governance.
9. Security, privacy, and reliability.
10. Operations and maintenance: environments, monitoring, backup, support, roadmap.
11. Discussion and limitations.
12. Conclusion and recommendations.
13. Appendices: developer guide, user manual, traceability matrix, abbreviations.

## Class patches

The vendored class differs from the upstream copy in four small ways, all
required to build outside the IEEE production toolchain:

1. The spot-colour branch is replaced with a CMYK `accessblue` definition so
   XeTeX does not fail on the missing spot colour.
2. `\year` is saved before `\documentclass` and restored afterwards, and
   `\theyear` is set to 2026 so the running footer shows the correct year.
3. `\thesectiondis` in `\appendices` no longer leaves a stray period, which
   previously produced an overfull box.
4. The journal DOI line is removed from the title page, and the abstract and
   keyword headings are renamed to `EXECUTIVE SUMMARY` and `KEYWORDS`.

## Figures

Screenshots were captured from the running app with a Chrome DevTools Protocol
driver against the seeded database. Test accounts used:

| Role | Email | Password |
| --- | --- | --- |
| Admin | `office@makerere.ac.ug` | `password123` |
| Student | `amina@makerere.ac.ug` | `password123` |
| Employer | `hiring@lumenlabs.example` | `password123` |

Re-capture after UI changes so the figures match the shipped interface.
