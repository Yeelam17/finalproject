# Terminology in Translation

A three-region corpus explorer comparing food terminology in Hong Kong, Mainland China, and Taiwan. The site combines 5,691 Taiwan NAER records, 101 exact-English-name Mainland matches, and 607 Chinese-English pairs extracted from the Hong Kong FEHD public-market booklet.

The final corpus contains 6,399 records. It includes 182 concepts with at least two regional sources: 141 two-region concepts and 41 three-region concepts. Hong Kong-only terms remain visible with an unpaired status.

## Features

- Search by English term, Traditional Chinese, or NAER term ID
- Filters for strategy, human-check status, equivalence status, translation orientation, and region
- Region and regional-difference filters, including Traditional-to-Simplified normalization
- Hong Kong, Mainland China, and Taiwan comparisons with pairwise status details
- Linked Sankey diagram, treemap, scatter plot, and sortable data grid
- Shareable URL state, including the selected source record
- English and Traditional Chinese interfaces, report, and codebook
- Downloadable ODS, clean CSV, JSON, Mainland matches, Hong Kong extracted data, and filtered table exports
- Built-in fixed-seed 50-entry human-review workflow
- Current human review: 37 confirmed, 10 corrected and resolved, 3 awaiting correction detail

## Local development

```sh
pnpm install
pnpm data
pnpm dev
```

The generated static site is written to `docs/` when running `pnpm build`. The GitHub Actions workflow in `.github/workflows/pages.yml` builds and deploys the static artifact to GitHub Pages on each push to `main`.

The public URL is `https://yeelam17.github.io/finalproject/`.

## Data

The Taiwan ODS, matched Mainland name snapshot, and extracted Hong Kong records are preserved under `public/data/source/`. The reproducible build scripts write the cleaned JSON, CSV, QA sample, and manifest under `public/data/`.

Run `pnpm check:data` to validate record counts, required fields, category totals, the 50-record QA sample, source checksum, and CSV/JSON reconciliation.

The exported review decisions are stored under `data/review/`. A correction flag without a concrete correction remains `human_checked: no`, so the three unresolved records are not presented as verified. The original 50-entry sample remains fixed when new regional data is added.

NAER content is reused under its open-data declaration and must retain attribution to the National Academy for Educational Research (NAER) and the 樂詞網 terminology database.

The Mainland comparison uses only matched bilingual food-name records from `Sanotsu/china-food-composition-data`; the full nutritional table is not republished. The repository implements no open licence, and the project owner confirmed permission for these matched records.

Hong Kong terms come from the Food and Environmental Hygiene Department's *Common Food/Goods Items and Service Trades in Public Markets* booklet:

- Official page: https://www.fehd.gov.hk/tc_chi/pleasant_environment/tidy_market/public_market_items_booklet.html
- Official PDF: https://www.fehd.gov.hk/english/pleasant_environment/tidy_market/market_list_23092026.pdf

The OCR workflow uses macOS Vision. It pairs Chinese and English lines by relative page coordinates, preserves raw OCR text and confidence, and flags 492 rows for review. An auditable review sheet is generated at `public/data/source/hk_market_terms_review.csv`; priority 1 rows should be checked against the booklet first. No Hong Kong OCR row is marked human-checked automatically. The official booklet is linked rather than republished; only the extracted bilingual pairs are included.

Rebuild the Hong Kong extraction after rendering the booklet term pages to `tmp/hkpdf/terms/`:

```sh
env CLANG_MODULE_CACHE_PATH=/tmp/swift-module-cache \
  SWIFT_MODULE_CACHE_PATH=/tmp/swift-module-cache \
  swift scripts/ocr_images.swift tmp/hkpdf/terms/*.png \
  > tmp/hkpdf/terms-ocr.json
python3 scripts/import_hk_terms.py
python3 scripts/build_corpus.py
```
