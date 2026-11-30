#!/usr/bin/env python3
"""Extract Chinese-English pairs from the OCR of the FEHD market booklet."""

from __future__ import annotations

import csv
import hashlib
import json
import re
from pathlib import Path

from build_corpus import clean_text, english_key

ROOT = Path(__file__).resolve().parents[1]
OCR = ROOT / "tmp" / "hkpdf" / "terms-ocr.json"
PDF = Path("/Users/jennifer/Downloads/market_list_23092026.pdf")
OUT_CSV = ROOT / "data" / "source" / "hk_market_terms.csv"
OUT_JSON = ROOT / "data" / "source" / "hk_market_terms.json"
MANIFEST = ROOT / "data" / "source" / "hk_market_terms_manifest.json"

ROW_CENTERS = [0.875, 0.705, 0.535, 0.365, 0.195]
COLUMNS = [0.2, 0.5, 0.81]
HAN_RE = re.compile(r"[\u3400-\u9fff]")
ENGLISH_RE = re.compile(r"[A-Za-z]{2,}")

CATEGORY_BY_PAGE = {}
for page in range(5, 7):
    CATEGORY_BY_PAGE[page] = ("葉菜", "Leafy vegetables")
for page in range(7, 12):
    CATEGORY_BY_PAGE[page] = ("瓜、豆及其他蔬菜", "Gourds, beans and other vegetables")
for page in range(12, 14):
    CATEGORY_BY_PAGE[page] = ("豬", "Pork")
CATEGORY_BY_PAGE[14] = ("牛及羊", "Cattle and sheep")
for page in range(15, 18):
    CATEGORY_BY_PAGE[page] = ("魚", "Fish")
for page in range(18, 20):
    CATEGORY_BY_PAGE[page] = ("其他水產", "Other aquatic products")
CATEGORY_BY_PAGE[20] = ("雞", "Chicken")
CATEGORY_BY_PAGE[21] = ("其他家禽", "Other poultry")
for page in range(22, 25):
    CATEGORY_BY_PAGE[page] = ("水果", "Fruits")
for page in range(25, 27):
    CATEGORY_BY_PAGE[page] = ("燒味／鹵味", "Siu Mei / Lo Mei")
CATEGORY_BY_PAGE[27] = ("冷藏食品", "Frozen food")
for page in range(28, 36):
    CATEGORY_BY_PAGE[page] = ("其他食品", "Other food items")
CATEGORY_BY_PAGE[36] = ("金魚及鮮花", "Goldfish and flowers")
for page in range(37, 40):
    CATEGORY_BY_PAGE[page] = ("熟食", "Cooked food")
for page in range(40, 45):
    CATEGORY_BY_PAGE[page] = ("日用品", "Daily necessities")
CATEGORY_BY_PAGE[45] = ("服務行業", "Service trades")

ENGLISH_FIXES = {
    "Chiese flat caboage": "Chinese flat cabbage",
    "Caulillower": "Cauliflower",
    "Curlykale": "Curly kale",
    "Basi": "Basil",
    "Jackfrut": "Jackfruit",
    "Raspbery": "Raspberry",
    "Starfrut": "Starfruit",
    "Passion-fruit": "Passion fruit",
    "Blucberry": "Blueberry",
    "Redrice": "Red rice",
    "Spagheti": "Spaghetti",
    "Cornoil": "Corn oil",
    "Olive oi": "Olive oil",
    "Babycom": "Baby corn",
    "Bean sprouts": "Bean sprout",
    "Ox tail": "Oxtail",
}

CHINESE_FIXES = {
    "茼高": "茼蒿",
}


def normalized(value: str) -> str:
    return english_key(clean_text(value))


def parse_pairs(ocr: dict) -> list[dict]:
    result: list[dict] = []
    for image_path, lines in sorted(ocr.items()):
        page = int(Path(image_path).stem.split("-")[-1])
        for column_index, column in enumerate(COLUMNS):
            column_lines = [
                line for line in lines if abs(line["x"] - column) < 0.075
            ]
            for row_index, center in enumerate(ROW_CENTERS):
                chinese_lines = [
                    line
                    for line in column_lines
                    if abs(line["y"] - center) < 0.018
                    and HAN_RE.search(line["text"])
                    and not ENGLISH_RE.search(line["text"])
                ]
                if not chinese_lines:
                    continue
                chinese = max(chinese_lines, key=lambda line: line["confidence"])
                english_lines = [
                    line
                    for line in column_lines
                    if 0 < chinese["y"] - line["y"] < 0.038
                    and ENGLISH_RE.search(line["text"])
                    and not HAN_RE.search(line["text"])
                ]
                if not english_lines:
                    continue
                english = max(english_lines, key=lambda line: line["y"])
                chinese_text = CHINESE_FIXES.get(
                    clean_text(chinese["text"]), clean_text(chinese["text"])
                )
                english_text = ENGLISH_FIXES.get(
                    clean_text(english["text"]), clean_text(english["text"])
                )
                result.append(
                    {
                        "page": page,
                        "column": column_index + 1,
                        "row": row_index + 1,
                        "chinese_text": chinese_text,
                        "english_text": english_text,
                        "ocr_chinese_raw": chinese["text"],
                        "ocr_english_raw": english["text"],
                        "ocr_confidence": round(
                            min(chinese["confidence"], english["confidence"]), 2
                        ),
                    }
                )
    return result


def main() -> None:
    ocr = json.loads(OCR.read_text(encoding="utf-8"))
    corpus = json.loads(
        (ROOT / "public" / "data" / "corpus.json").read_text(encoding="utf-8")
    )
    by_key: dict[str, list[dict]] = {}
    for entry in corpus:
        by_key.setdefault(normalized(entry["source_text"]), []).append(entry)

    rows: list[dict] = []
    for pair in parse_pairs(ocr):
        key = normalized(pair["english_text"])
        matches = by_key.get(key, [])
        canonical_english = (
            matches[0]["source_text"] if matches else pair["english_text"]
        )
        category_zh, category_en = CATEGORY_BY_PAGE[pair["page"]]
        rows.append(
            {
                "id": f"HK-{pair['page']:02d}-{pair['column']}-{pair['row']}",
                "region": "HK",
                "region_label": "Hong Kong",
                "source_record_id": f"p.{pair['page']} c.{pair['column']} r.{pair['row']}",
                "source_text": canonical_english,
                "target_text": pair["chinese_text"],
                "source_url": (
                    "https://www.fehd.gov.hk/tc_chi/pleasant_environment/"
                    "tidy_market/public_market_items_booklet.html"
                ),
                "category_hk_zh": category_zh,
                "category_hk_en": category_en,
                "ocr_confidence": pair["ocr_confidence"],
                "ocr_chinese_raw": pair["ocr_chinese_raw"],
                "ocr_english_raw": pair["ocr_english_raw"],
                "matched_ids": ";".join(entry["id"] for entry in matches),
                "needs_review": pair["ocr_confidence"] < 0.5 or not matches,
            }
        )

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0])
    with OUT_CSV.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    OUT_JSON.write_text(
        json.dumps(rows, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    matched = [row for row in rows if row["matched_ids"]]
    manifest = {
        "title_zh": "「街市內常見的食/用品及服務行業」多種語言小冊子",
        "title_en": "Common Food/Goods Items and Service Trades in Public Markets",
        "publisher": "Food and Environmental Hygiene Department, Hong Kong SAR",
        "source_page": (
            "https://www.fehd.gov.hk/tc_chi/pleasant_environment/"
            "tidy_market/public_market_items_booklet.html"
        ),
        "source_pdf": (
            "https://www.fehd.gov.hk/english/pleasant_environment/"
            "tidy_market/market_list_23092026.pdf"
        ),
        "source_sha256": hashlib.sha256(PDF.read_bytes()).hexdigest(),
        "retrieved": "2026-11-30",
        "pages_processed": [5, 45],
        "extracted_rows": len(rows),
        "matched_to_existing_corpus": len(matched),
        "unique_english_terms": len({normalized(row["source_text"]) for row in rows}),
        "low_confidence_rows": sum(row["needs_review"] for row in rows),
        "extraction_method": (
            "macOS Vision OCR with Chinese/English recognition, spatial row/column "
            "pairing, conservative spelling fixes, and explicit review flags."
        ),
    }
    MANIFEST.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
