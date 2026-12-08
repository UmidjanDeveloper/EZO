# Third-party notices

EZO's own source code does not contain copied code from the projects reviewed in
[`docs/OPEN_SOURCE_AUDIT.md`](docs/OPEN_SOURCE_AUDIT.md):

- APEX-UI (the humanoid face in `packages/avatar` is EZO's own procedural code; the public
  APEX-UI repository does not contain a humanoid, and no APEX-UI code, shaders, assets or branding are used)
- VoiceStudio
- OpenMontage
- REA (no code copied; a small set-difference idea is reimplemented, see below)
- open-higgsfield
- Ruflo (optional external MCP orchestrator, not installed, no code copied; the
  capability-intersection/expiry idea from `capabilities.ts` is reimplemented in EZO's own code)

Ideas reimplemented in EZO's own code, with the upstream licence texts kept in
`apps/api/src/ezo_api/_third_party/` and `docs/third-party/`, are listed with exact
sources in [`docs/third-party/UPSTREAM_ADAPTATIONS.md`](docs/third-party/UPSTREAM_ADAPTATIONS.md)
(Microsoft JARVIS, OpenJarvis, LlamaIndex, REA, Ruflo).

Projects that EZO only studied for ideas are not listed here. Optional external
services such as VoiceStudio and OpenMontage are installed and run separately, under
their own licences, and are not distributed with EZO.

## Humanoid body and motion capture (AI4AnimationPy)

Hamroh's 3D humanoid (`apps/web/components/robot/future-humanoid.js`) uses two assets from
[AI4AnimationPy](https://github.com/facebookresearch/ai4animationpy) by Paul Starke and
Sebastian Starke (Meta Platforms, Inc. and affiliates), licensed under
**Creative Commons Attribution-NonCommercial 4.0 International (CC BY-NC 4.0)**,
<https://creativecommons.org/licenses/by-nc/4.0/>:

- `apps/web/public/humanoid/body.glb`: the **Geno** character (`Demos/_ASSETS_/Geno/Model.glb`),
  unmodified as a file. At runtime EZO drops its legs and head, re-poses the arms and draws it
  with its own materials.
- `apps/web/public/humanoid/idle-motion.json`: **derived** from the Cranberry
  `standing_S01` motion capture (`Demos/_ASSETS_/Cranberry/Motions`). It keeps 9 s of the take,
  converted to per-joint rotation changes, resampled and looped by
  `scripts/humanoid/extract_idle_motion.py`.

No AI4AnimationPy code is copied. The licence is **non-commercial**: these two files may be
used only where Hamroh is not used for commercial advantage or money. If Hamroh is ever sold or
offered commercially, replace them (any rigged humanoid and any idle clip work: the script and
the stage are generic).

## Bundled fonts

`apps/api/src/ezo_api/documents/fonts/` contains **Liberation Sans** Regular and Bold
(copyright © 2012 Red Hat, Inc., with Reserved Font Name *Liberation*), distributed under the
**SIL Open Font License 1.1**. The full licence text is in
[`apps/api/src/ezo_api/documents/fonts/OFL.txt`](apps/api/src/ezo_api/documents/fonts/OFL.txt).
The fonts are used unmodified to measure text and to draw PDFs and slide previews. They are
not sold on their own.

## System tools used at runtime

Installed as operating-system packages (Docker image, CI), not vendored in this
repository. OCR and Office run as separate processes; the native launcher dynamically
loads the system libseccomp library. Package copyright/license files remain in the image.

| Tool | License | Use |
| --- | --- | --- |
| Tesseract OCR 5 (`tesseract-ocr`) | Apache-2.0 | OCR of scans and photos |
| tessdata language packs (`tesseract-ocr-uzb`, `-uzb-cyrl`, `-rus`, `-eng`, `-osd`) | Apache-2.0 | recognition models |
| LibreOffice Writer + Calc (`libreoffice-writer-nogui`, `libreoffice-calc-nogui`) | MPL-2.0 | Word/Excel → PDF |
| libseccomp (`libseccomp2`) | LGPL-2.1-only | dynamically loaded by the separate native launcher to deny new IPv4/IPv6 sockets; unmodified Debian library |
| Liberation fonts, DejaVu fonts (`fonts-liberation`, `fonts-dejavu-core`) | SIL OFL 1.1; Bitstream Vera / public-domain changes | Latin + Cyrillic glyphs for converted PDFs |

## Package dependencies

EZO installs the following direct dependencies through `uv` and `pnpm`. They are not
vendored in this repository. Each package keeps its own copyright and licence, which
ship inside the installed package. The licence values below are read from each
installed package's metadata (2026-10-17).

### API (Python)

| Package | Version | Licence |
|---|---|---|
| fastapi | 0.143.3 | MIT |
| uvicorn | 0.54.0 | BSD-3-Clause |
| pydantic / pydantic-settings | 2.14.1 / 2.16.0 | MIT |
| sqlalchemy | 2.1.5 | MIT |
| alembic | 1.20.0 | MIT |
| psycopg | 3.3.6 | LGPL-3.0-only (used unmodified as a library) |
| aiosqlite | 0.22.1 | MIT |
| pgvector | 0.5.1 | MIT |
| anthropic | 1.15.0 | MIT |
| openai | 3.33.0 | Apache-2.0 |
| google-genai | 2.31.0 | Apache-2.0 |
| httpx | 0.28.1 | BSD-3-Clause |
| anyio | 4.15.1 | MIT |
| numpy | 2.5.4 | BSD-3-Clause (with bundled MIT/0BSD/Zlib parts) |
| pypdf | 6.21.1 | BSD-3-Clause |
| pypdfium2 | 5.14.0 | BSD-3-Clause OR Apache-2.0 (bundles PDFium: BSD-3-Clause / Apache-2.0) — page rendering; PyMuPDF was not used because it is AGPL-3.0 |
| python-docx | 1.2.0 | MIT |
| openpyxl | 3.1.5 | MIT |
| trafilatura | 2.3.1 | Apache-2.0 |
| python-pptx | 1.0.2 | MIT |
| pillow | 13.0.0 | MIT-CMU (HPND) |
| reportlab | 5.0.1 | BSD-3-Clause |
| lxml (via python-docx / python-pptx) | 6.1.3 | BSD-3-Clause |
| defusedxml | 0.7.1 | Python Software Foundation License — bounded OOXML relationship parsing, DTD/entities disabled |
| XlsxWriter (installed by python-pptx; EZO itself writes XLSX with openpyxl) | 3.2.9 | BSD-2-Clause |
| python-multipart | 0.0.32 | Apache-2.0 |
| llama-index-core (TextNode container for Student synthesis context) | 0.14.25 | MIT |
| tzdata | 2026.5 | Apache-2.0 |

### Web (JavaScript)

| Package | Version | Licence |
|---|---|---|
| next | 16.4.2 | MIT |
| react / react-dom | 19.3.1 | MIT |
| framer-motion | 14.3.0 | MIT |
| lucide-react | 1.59.0 | ISC |
| react-markdown | 10.1.0 | MIT |
| remark-gfm | 4.0.1 | MIT |

When third-party source code is copied into EZO, its required copyright and
licence notice is added to this file in the same commit.


## Optional speaker matching

The optional CPU speaker feature uses [Resemblyzer](https://github.com/resemble-ai/Resemblyzer)
(Apache-2.0) and its packaged pretrained voice encoder. It is installed only through
`apps/api/requirements-speaker.txt` or the `speaker` Docker target, not the baseline API.
PyTorch, VAD and audio dependencies retain their own licenses. No demo recordings are
bundled in EZO; upstream public LibriSpeech clips were used only for a local smoke test.
