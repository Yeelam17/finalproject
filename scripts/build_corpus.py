#!/usr/bin/env python3
"""Build the cleaned three-region corpus, classifications, QA sample, and downloads."""

from __future__ import annotations

import csv
import hashlib
import html
import json
import re
import shutil
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "農學名詞-食品科學與營養學名詞壓縮檔_0.ods"
MAINLAND_SOURCE = ROOT / "data" / "source" / "china_food_composition_matched.csv"
MAINLAND_MANIFEST = (
    ROOT / "data" / "source" / "china_food_composition_manifest.json"
)
REVIEW_SOURCE = ROOT / "data" / "review" / "review-2026-11-26.json"
REVIEW_CORRECTIONS = ROOT / "data" / "review" / "corrections-2026-11-26.json"
HK_REVIEW_OUT = ROOT / "data" / "review" / "hk-ocr-review-2026-11-30.csv"
HK_SOURCE = ROOT / "data" / "source" / "hk_market_terms.json"
HK_MANIFEST = ROOT / "data" / "source" / "hk_market_terms_manifest.json"
OUT = ROOT / "public" / "data"
RAW_OUT = OUT / "source"
COLLECTED = "2026-11-24"
GENERATED = "2026-11-30"
RANDOM_SEED = 2026
QA_SIZE = 50

NS = {
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
}

CATEGORY_LABELS = {
    "borrowing": {"en": "Borrowing / transliteration", "zh": "借譯／音譯"},
    "calque_literal": {"en": "Calque / literal translation", "zh": "仿譯／直譯"},
    "semantic_equivalent": {"en": "Semantic equivalent / modulation", "zh": "語意對等／轉換"},
    "explicitation": {"en": "Explicitation", "zh": "顯化"},
    "hybrid": {"en": "Hybrid rendering", "zh": "混合譯法"},
}

CATEGORY_ORIENTATION = {
    "borrowing": "source",
    "calque_literal": "source",
    "semantic_equivalent": "target",
    "explicitation": "target",
    "hybrid": "mixed",
}

TAG_RE = re.compile(r"<[^>]+>")
HAN_RE = re.compile(r"[\u3400-\u9fff]")
LATIN_GREEK_RE = re.compile(r"[A-Za-z\u0370-\u03ff]")
PAREN_EXPLANATION_RE = re.compile(r"[（(][^）)]{2,}[）)]|\{[^}]{2,}\}")
ACRONYM_RE = re.compile(r"\b[A-Z]{2,}(?:\s+cell)?\b")
SCIENCE_SUFFIXES = (
    "ase",
    "osis",
    "itis",
    "emia",
    "aemia",
    "uria",
    "phobia",
    "ectomy",
    "genesis",
    "trophy",
    "plasty",
    "ology",
    "icide",
    "genic",
)

# Name-like single terms require lexical judgment rather than capitalization
# alone. These decisions were made during the codebook pilot and remain
# low-confidence records for the human QA pass.
SINGLE_NAME_OVERRIDES: dict[str, tuple[str, str, float, str]] = {
    "Ajinomoto": (
        "semantic_equivalent",
        "brand name represented by an established product equivalent",
        0.82,
        "The target names the product rather than transferring the brand form.",
    ),
    "Angostura": (
        "semantic_equivalent",
        "brand name represented by a descriptive product equivalent",
        0.78,
        "The target describes the product type without retaining the brand form.",
    ),
    "Arcobacter": (
        "semantic_equivalent",
        "genus name rendered through a descriptive Chinese taxonomic label",
        0.78,
        "The target describes the curved-rod bacterium rather than transferring the name.",
    ),
    "Benedictine": (
        "hybrid",
        "name-like stem combined with a Chinese beverage head",
        0.84,
        "The rendering combines a proper-name form with a translated category noun.",
    ),
    "Bordeaux": (
        "borrowing",
        "proper place-name rendered as a Chinese name",
        0.88,
        "The target is a conventional Chinese name form for the place.",
    ),
    "Burgundy": (
        "hybrid",
        "name-like wine-region stem combined with 葡萄酒",
        0.90,
        "The rendering combines a proper-name form with a translated category noun.",
    ),
    "Chartreuse": (
        "hybrid",
        "name-like stem combined with 酒",
        0.84,
        "The rendering combines a proper-name form with a translated category noun.",
    ),
    "Cheddar": (
        "hybrid",
        "name-like cheese term combined with 起司",
        0.88,
        "The rendering combines a place-based name with a translated cheese head.",
    ),
    "Cellophane": (
        "semantic_equivalent",
        "genericized brand rendered through a descriptive Chinese product term",
        0.82,
        "The target names the material rather than retaining the brand form.",
    ),
    "Cognac": (
        "hybrid",
        "place-name stem combined with 白蘭地",
        0.90,
        "The rendering combines a proper-name form with a translated beverage head.",
    ),
    "Collins": (
        "hybrid",
        "name-like stem combined with 雞尾酒",
        0.84,
        "The rendering combines a proper-name form with a translated drink head.",
    ),
    "Edam": (
        "hybrid",
        "place-name stem combined with 起司",
        0.86,
        "The rendering combines a place-based name with a translated cheese head.",
    ),
    "Fluon": (
        "semantic_equivalent",
        "brand rendered through a chemical material description",
        0.78,
        "The target describes the material rather than transferring the brand form.",
    ),
    "Gouda": (
        "hybrid",
        "place-name stem combined with 起司",
        0.86,
        "The rendering combines a place-based name with a translated cheese head.",
    ),
    "Hamantaschen": (
        "explicitation",
        "name expanded into a descriptive pastry designation",
        0.80,
        "The target supplies cultural and food-category information.",
    ),
    "Hovis": (
        "semantic_equivalent",
        "brand rendered through a descriptive bread equivalent",
        0.78,
        "The target describes the bread type rather than transferring the brand form.",
    ),
    "Jodbasedow": (
        "explicitation",
        "eponymous condition expanded into a descriptive medical term",
        0.78,
        "The target spells out the iodine-related condition.",
    ),
    "Lancashire": (
        "hybrid",
        "place-name stem combined with 硬奶酪",
        0.82,
        "The rendering combines a place-based name with a translated cheese head.",
    ),
    "Listeria": (
        "hybrid",
        "name-like stem combined with 菌",
        0.88,
        "The rendering combines a taxonomic name with a Chinese genus label.",
    ),
    "Martini": (
        "borrowing",
        "proper name rendered as a Chinese name form",
        0.82,
        "The target transfers the name without a separately visible category head.",
    ),
    "Passover": (
        "semantic_equivalent",
        "religious holiday represented by its conventional Chinese name",
        0.88,
        "The target is a settled equivalent rather than a transferred source form.",
    ),
    "Spam": (
        "semantic_equivalent",
        "brand represented by the familiar product category",
        0.84,
        "The target describes the canned meat product.",
    ),
    "Spans": (
        "semantic_equivalent",
        "brand-like source represented by a descriptive chemical equivalent",
        0.72,
        "The target supplies a chemical term rather than preserving the source form.",
    ),
    "Spirulina": (
        "semantic_equivalent",
        "organism name represented by a conventional Chinese designation",
        0.82,
        "The target is a settled descriptive equivalent.",
    ),
    "Teflon": (
        "semantic_equivalent",
        "genericized brand rendered through a chemical material description",
        0.86,
        "The target describes the material rather than retaining the brand form.",
    ),
    "Tokay": (
        "hybrid",
        "wine-name stem combined with 酒",
        0.84,
        "The rendering combines a proper-name form with a translated beverage head.",
    ),
    "Tweens": (
        "explicitation",
        "brand-like term expanded into a descriptive chemical classification",
        0.84,
        "The target explains the substance rather than preserving the name.",
    ),
    "Torulopsis": (
        "semantic_equivalent",
        "taxonomic name represented through a descriptive Chinese label",
        0.76,
        "The target describes the yeast group rather than transferring the Latin form.",
    ),
    "Yersiniosis": (
        "hybrid",
        "eponymous stem combined with 腸炎",
        0.82,
        "The rendering combines a name-like stem with a translated disease head.",
    ),
}


def clean_text(value: str) -> str:
    value = html.unescape(TAG_RE.sub("", value or ""))
    value = unicodedata.normalize("NFC", value)
    return re.sub(r"\s+", " ", value).strip()


def read_ods_rows(path: Path) -> list[list[str]]:
    """Read one ODS sheet without depending on LibreOffice or third-party packages."""
    with zipfile.ZipFile(path) as archive:
        content = archive.read("content.xml")
    root = ET.fromstring(content)
    table = root.find(".//table:table", NS)
    if table is None:
        raise ValueError("No spreadsheet table found in ODS")

    rows: list[list[str]] = []
    for row in table.findall("table:table-row", NS):
        row_repeat = int(row.attrib.get(f"{{{NS['table']}}}number-rows-repeated", "1"))
        cells: list[str] = []
        for cell in row.findall("table:table-cell", NS):
            repeat = int(cell.attrib.get(f"{{{NS['table']}}}number-columns-repeated", "1"))
            text = "".join(cell.itertext()).strip()
            if not text:
                text = cell.attrib.get(f"{{{NS['office']}}}value", "")
            cells.extend([text] * repeat)
        while cells and not cells[-1]:
            cells.pop()
        rows.extend([cells] * row_repeat)
    while rows and not any(rows[-1]):
        rows.pop()
    return rows


def primary_target(target: str) -> tuple[str, list[str]]:
    options = [part.strip() for part in re.split(r"[；;]", target) if part.strip()]
    return (options[0] if options else "", options)


def source_url(source_text: str) -> str:
    query = urllib.parse.urlencode(
        {
            "query_term": source_text,
            "query_field": "title",
            "query_op": "",
            "match_type": "phrase",
        }
    )
    return f"https://terms.naer.edu.tw/search/?{query}"


def classify(source_text: str, target: str) -> tuple[str, str, float, str]:
    """Apply the public codebook in priority order and retain evidence for review."""
    primary, options = primary_target(target)
    source_plain = clean_text(source_text)
    target_plain = clean_text(primary)
    han_count = len(HAN_RE.findall(target_plain))
    retained = bool(LATIN_GREEK_RE.search(target_plain))
    acronyms = ACRONYM_RE.findall(source_plain)
    source_words = [w for w in re.split(r"[\s\-]+", source_plain) if w]
    is_multiword = len(source_words) > 1
    is_eponym = bool(re.search(r"(?:'s|’s)\b|\b(?:genus|species)\b", source_plain, re.I))

    if source_plain in SINGLE_NAME_OVERRIDES:
        return SINGLE_NAME_OVERRIDES[source_plain]
    if retained and han_count:
        acronym_in_target = any(a.replace(" ", "") in target_plain.replace(" ", "") for a in acronyms)
        if acronym_in_target or re.search(r"[α-ωΑ-Ωβγ]", target_plain):
            return (
                "hybrid",
                "combines a retained Latin/Greek or acronym form with a Chinese head",
                0.93,
                "Retained source-script material and Chinese wording appear in the same rendering.",
            )
        return (
            "hybrid",
            "retained source-script material plus Chinese wording",
            0.88,
            "The principal target preserves source-script material while adding a Chinese explanation.",
        )
    if retained and not han_count:
        return (
            "borrowing",
            "source form retained without a Chinese equivalent",
            0.98,
            "The principal target consists primarily of the source form.",
        )
    if PAREN_EXPLANATION_RE.search(target_plain) or re.search(r"[{｛]", target):
        return (
            "explicitation",
            "explanatory content is added in parentheses or braces",
            0.95,
            "The rendering adds a definition or classifying explanation.",
        )
    if is_eponym or (source_plain[:1].isupper() and re.search(r"[屬科目綱門界]$", target_plain)):
        return (
            "hybrid",
            "proper name or taxonomic label with a translated classification",
            0.82,
            "A name-like source is combined with a translated category label.",
        )
    if source_plain[:1].isupper() and not is_multiword and not source_plain.isupper():
        return (
            "semantic_equivalent",
            "single name-like source represented by a Chinese designation",
            0.70,
            "The source is name-like, but no visible source form is retained in the target.",
        )
    if is_multiword or any(source_plain.lower().endswith(s) for s in SCIENCE_SUFFIXES):
        return (
            "calque_literal",
            "multi-element technical form with a compositional Chinese rendering",
            0.84 if is_multiword else 0.78,
            "The source structure is compositional or uses a technical suffix, supporting a direct rendering.",
        )
    if len(options) > 1:
        return (
            "semantic_equivalent",
            "single term represented by one or more interchangeable Chinese designations",
            0.74,
            "The principal rendering is lexical rather than overtly structural.",
        )
    if han_count >= 8:
        return (
            "explicitation",
            "compact source term expanded into a descriptive Chinese designation",
            0.70,
            "The target is substantially more descriptive than the source form.",
        )
    return (
        "semantic_equivalent",
        "single term represented by a lexical Chinese equivalent",
        0.76,
        "No source form or explicit explanation is retained, so the pairing defaults to lexical equivalence.",
    )


def english_key(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "").lower()
    value = value.replace("‐", "-").replace("‑", "-")
    value = re.sub(r"\s+", " ", value).strip()
    return re.sub(r"\s*[（(][^）)]*[）)]\s*$", "", value).strip()


def add_mainland_entries(entries: list[dict]) -> None:
    """Append mainland records only when their English name matches a Taiwan entry."""
    if not MAINLAND_SOURCE.exists() or not MAINLAND_MANIFEST.exists():
        raise FileNotFoundError("Run scripts/import_mainland.py before building")
    manifest = json.loads(MAINLAND_MANIFEST.read_text(encoding="utf-8"))
    with MAINLAND_SOURCE.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    taiwan_ids = {entry["id"] for entry in entries if entry["region"] == "TW"}
    for row in rows:
        food_code = clean_text(row["foodCode"])
        source_text = clean_text(row["englishName"])
        target_text = clean_text(row["foodName"])
        matched_ids = [
            value for value in row["matched_taiwan_ids"].split(";") if value
        ]
        if not set(matched_ids).issubset(taiwan_ids):
            raise ValueError(f"Unknown matched Taiwan ID for {food_code}")
        category, evidence, confidence, _ = classify(source_text, target_text)
        primary, alternatives = primary_target(target_text)
        entries.append(
            {
                "id": f"CN-{food_code}",
                "region": "CN",
                "region_label": "Mainland China",
                "source_record_id": food_code,
                "source_text": source_text,
                "target_text": target_text,
                "target_primary": primary,
                "target_alternatives": alternatives,
                "source": (
                    "China Food Composition Table, 6th edition — bilingual food-name "
                    f"dataset, food code {food_code}, commit {manifest['commit'][:7]}, "
                    "accessed 2026-11-26"
                ),
                "source_url": manifest["source_url"],
                "category": category,
                "orientation": CATEGORY_ORIENTATION[category],
                "category_confidence": confidence,
                "category_evidence": evidence,
                "human_checked": False,
                "review_status": "unreviewed",
                "review_note": "",
                "reviewed_at": "",
                "multi_equivalent": len(alternatives) > 1,
                "unit": "term",
                "key_term": source_text,
                "year": None,
                "update_date": "2026-11-26",
                "notes": "",
                "english_key": english_key(source_text),
                "food_category": clean_text(row["category"]),
                "matched_taiwan_ids": matched_ids,
            }
        )


def apply_human_review(entries: list[dict]) -> dict:
    """Apply the exported decisions and the explicitly resolved corrections."""
    if not REVIEW_SOURCE.exists() or not REVIEW_CORRECTIONS.exists():
        raise FileNotFoundError("Missing human-review source files")
    exported = json.loads(REVIEW_SOURCE.read_text(encoding="utf-8-sig"))
    decisions = exported["decisions"]
    corrections = json.loads(
        REVIEW_CORRECTIONS.read_text(encoding="utf-8")
    )["corrections"]
    by_id = {entry["id"]: entry for entry in entries}

    for entry_id, decision in decisions.items():
        entry = by_id.get(entry_id)
        if not entry:
            raise ValueError(f"Review references unknown corpus ID: {entry_id}")
        entry["review_status"] = decision["status"]
        entry["reviewed_at"] = decision["updatedAt"]
        entry["review_note"] = decision.get("note", "")
        if decision["status"] == "confirmed":
            entry["human_checked"] = True
            continue

        correction = corrections.get(entry_id)
        if not correction:
            # A correction flag without a proposed value remains deliberately unchecked.
            entry["human_checked"] = False
            entry["review_note"] = (
                entry["review_note"]
                or "Human reviewer flagged this entry but supplied no correction detail."
            )
            continue

        if correction.get("target"):
            entry["source_target_text"] = entry["target_text"]
            entry["target_text"] = correction["target"]
            primary, alternatives = primary_target(correction["target"])
            entry["target_primary"] = primary
            entry["target_alternatives"] = alternatives
            entry["multi_equivalent"] = len(alternatives) > 1
            category, evidence, confidence, _ = classify(
                entry["source_text"], correction["target"]
            )
            entry["category"] = category
            entry["orientation"] = CATEGORY_ORIENTATION[category]
            entry["category_confidence"] = confidence
            entry["category_evidence"] = evidence
        entry["review_note"] = correction.get("note", entry["review_note"])
        entry["review_status"] = "corrected"
        entry["human_checked"] = True

    return {
        "review_file": REVIEW_SOURCE.relative_to(ROOT).as_posix(),
        "decisions": len(decisions),
        "confirmed": sum(
            entry.get("review_status") == "confirmed" for entry in entries
        ),
        "corrected": sum(
            entry.get("review_status") == "corrected" for entry in entries
        ),
        "unresolved": sum(
            entry.get("review_status") == "correction" for entry in entries
        ),
        "human_checked": sum(entry["human_checked"] for entry in entries),
    }


def add_hong_kong_entries(entries: list[dict]) -> None:
    """Append OCR-extracted FEHD market booklet terms without implying review."""
    if not HK_SOURCE.exists() or not HK_MANIFEST.exists():
        raise FileNotFoundError("Run scripts/import_hk_terms.py before building")
    manifest = json.loads(HK_MANIFEST.read_text(encoding="utf-8"))
    rows = json.loads(HK_SOURCE.read_text(encoding="utf-8"))
    for row in rows:
        source_text = clean_text(row["source_text"])
        target_text = clean_text(row["target_text"])
        primary, alternatives = primary_target(target_text)
        category, evidence, confidence, _ = classify(source_text, target_text)
        entries.append(
            {
                "id": row["id"],
                "region": "HK",
                "region_label": "Hong Kong",
                "source_record_id": row["source_record_id"],
                "source_text": source_text,
                "target_text": target_text,
                "target_primary": primary,
                "target_alternatives": alternatives,
                "source": (
                    "Food and Environmental Hygiene Department (FEHD), "
                    f"Common Food/Goods Items and Service Trades in Public Markets, "
                    f"page {row['source_record_id'].split()[0][2:]}"
                ),
                "source_url": row["source_url"],
                "category": category,
                "orientation": CATEGORY_ORIENTATION[category],
                "category_confidence": confidence,
                "category_evidence": evidence,
                "human_checked": False,
                "review_status": "unreviewed",
                "review_note": "",
                "reviewed_at": "",
                "multi_equivalent": len(alternatives) > 1,
                "unit": "term",
                "key_term": source_text,
                "year": 2026,
                "update_date": "2026-09-23",
                "notes": "",
                "english_key": english_key(source_text),
                "food_category": row["category_hk_en"],
                "matched_taiwan_ids": [],
                "ocr_confidence": row["ocr_confidence"],
                "ocr_chinese_raw": row["ocr_chinese_raw"],
                "ocr_english_raw": row["ocr_english_raw"],
                "matched_existing_ids": [
                    value
                    for value in row.get("matched_ids", "").split(";")
                    if value
                ],
            }
        )
    if len(rows) != manifest["extracted_rows"]:
        raise ValueError("Hong Kong extraction count does not match its manifest")


def build_rows() -> tuple[list[dict], list[list[str]]]:
    raw_rows = read_ods_rows(SOURCE)
    if not raw_rows:
        raise ValueError("The source ODS is empty")
    header = raw_rows[0]
    if header[:4] != ["ID", "英文詞彙", "中文詞彙", "更新日期"]:
        raise ValueError(f"Unexpected header: {header}")

    entries: list[dict] = []
    for row in raw_rows[1:]:
        row = row + [""] * (4 - len(row))
        term_id, source_raw, target_raw, update_date = row[:4]
        if not any((term_id, source_raw, target_raw, update_date)):
            continue
        source_text = clean_text(source_raw)
        target_text = clean_text(target_raw)
        primary, alternatives = primary_target(target_text)
        category, evidence, confidence, rationale = classify(source_text, target_text)
        entries.append(
            {
                "id": clean_text(term_id),
                "region": "TW",
                "region_label": "Taiwan",
                "source_record_id": clean_text(term_id),
                "source_text": source_text,
                "target_text": target_text,
                "target_primary": primary,
                "target_alternatives": alternatives,
                "source": (
                    "NAER 樂詞網, 農學名詞-食品科學與營養學名詞, "
                    f"term ID {clean_text(term_id)}, collected {COLLECTED}"
                ),
                "source_url": source_url(source_text),
                "category": category,
                "orientation": CATEGORY_ORIENTATION[category],
                "category_confidence": confidence,
                "category_evidence": evidence,
                "human_checked": False,
                "review_status": "unreviewed",
                "review_note": "",
                "reviewed_at": "",
                "multi_equivalent": len(alternatives) > 1,
                "unit": "term",
                "key_term": source_text,
                "year": int(update_date[:4]) if re.match(r"\d{4}", update_date or "") else None,
                "update_date": update_date,
                "notes": "",
                "english_key": english_key(source_text),
                "food_category": "Food science and nutrition",
                "matched_taiwan_ids": [],
            }
        )
    add_mainland_entries(entries)
    add_hong_kong_entries(entries)
    review_summary = apply_human_review(entries)
    entries.sort(key=lambda item: item["id"])
    seen_normalized: set[str] = set()
    for entry in entries:
        normalized = f"{entry['region']}:{entry['source_text'].casefold()}"
        entry["duplicate_normalized_term"] = normalized in seen_normalized
        seen_normalized.add(normalized)
    return entries, raw_rows, review_summary


def add_qa_sample(entries: list[dict]) -> None:
    """Preserve the reviewed sample when new regional sources are added."""
    exported = json.loads(REVIEW_SOURCE.read_text(encoding="utf-8-sig"))
    selected = set(exported["decisions"])
    known_ids = {entry["id"] for entry in entries}
    if not selected.issubset(known_ids):
        missing = sorted(selected - known_ids)
        raise ValueError(f"Reviewed QA IDs are missing from the corpus: {missing}")
    if len(selected) != QA_SIZE:
        raise ValueError(
            f"Review file must contain exactly {QA_SIZE} QA decisions, "
            f"found {len(selected)}"
        )
    for entry in entries:
        entry["qa_sample"] = entry["id"] in selected


def write_json(path: Path, value: object, *, pretty: bool = False) -> None:
    options = {"ensure_ascii": False}
    if pretty:
        options.update({"indent": 2})
    else:
        options.update({"separators": (",", ":")})
    path.write_text(
        json.dumps(value, **options) + "\n",
        encoding="utf-8",
    )


def write_hk_review_workbook() -> str:
    """Write an explicit review sheet without altering OCR source values."""
    rows = json.loads(HK_SOURCE.read_text(encoding="utf-8"))
    fields = [
        "priority",
        "id",
        "page_location",
        "english_term",
        "chinese_term",
        "ocr_confidence",
        "needs_review",
        "ocr_english_raw",
        "ocr_chinese_raw",
        "matched_existing_ids",
        "review_decision",
        "corrected_english",
        "corrected_chinese",
        "reviewer_notes",
    ]
    destination = RAW_OUT / "hk_market_terms_review.csv"
    with destination.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for row in sorted(
            rows,
            key=lambda value: (
                not value["needs_review"],
                value["ocr_confidence"],
                value["id"],
            ),
        ):
            writer.writerow(
                {
                    "priority": 1 if row["needs_review"] else 2,
                    "id": row["id"],
                    "page_location": row["source_record_id"],
                    "english_term": row["source_text"],
                    "chinese_term": row["target_text"],
                    "ocr_confidence": row["ocr_confidence"],
                    "needs_review": row["needs_review"],
                    "ocr_english_raw": row["ocr_english_raw"],
                    "ocr_chinese_raw": row["ocr_chinese_raw"],
                    "matched_existing_ids": row["matched_ids"],
                    "review_decision": "",
                    "corrected_english": "",
                    "corrected_chinese": "",
                    "reviewer_notes": "",
                }
            )
    shutil.copyfile(destination, HK_REVIEW_OUT)
    return destination.name


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    RAW_OUT.mkdir(parents=True, exist_ok=True)
    entries, raw_rows, review_summary = build_rows()
    add_qa_sample(entries)

    ids = [entry["id"] for entry in entries]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate corpus IDs found")
    required = (
        "id",
        "region",
        "source_text",
        "target_text",
        "source",
        "category",
        "english_key",
    )
    for entry in entries:
        missing = [field for field in required if not entry.get(field)]
        if missing:
            raise ValueError(f"Missing required fields for {entry['id']}: {missing}")
        if entry["category"] not in CATEGORY_LABELS:
            raise ValueError(f"Unknown category for {entry['id']}: {entry['category']}")
    if sum(entry["qa_sample"] for entry in entries) != QA_SIZE:
        raise ValueError("QA sample does not contain exactly 50 records")

    copy_target = RAW_OUT / "naer_food_science_nutrition.ods"
    shutil.copyfile(SOURCE, copy_target)
    mainland_copy = RAW_OUT / "china_food_composition_matched.csv"
    shutil.copyfile(MAINLAND_SOURCE, mainland_copy)
    hk_copy = RAW_OUT / "hk_market_terms.csv"
    hk_json_copy = RAW_OUT / "hk_market_terms.json"
    hk_manifest_copy = RAW_OUT / "hk_market_terms_manifest.json"
    shutil.copyfile(ROOT / "data" / "source" / "hk_market_terms.csv", hk_copy)
    shutil.copyfile(HK_SOURCE, hk_json_copy)
    shutil.copyfile(HK_MANIFEST, hk_manifest_copy)
    hk_review_file = write_hk_review_workbook()

    write_json(OUT / "corpus.json", entries)
    write_json(
        OUT / "categories.json",
        [
            {
                "id": category,
                "label_en": labels["en"],
                "label_zh": labels["zh"],
                "orientation": CATEGORY_ORIENTATION[category],
            }
            for category, labels in CATEGORY_LABELS.items()
        ],
        pretty=True,
    )

    csv_fields = [
        "id",
        "region",
        "region_label",
        "source_record_id",
        "source_text",
        "target_text",
        "source",
        "category",
        "human_checked",
        "unit",
        "key_term",
        "multi_equivalent",
        "target_primary",
        "orientation",
        "category_confidence",
        "category_evidence",
        "year",
        "update_date",
        "source_url",
        "english_key",
        "food_category",
        "matched_taiwan_ids",
        "review_status",
        "review_note",
        "reviewed_at",
        "source_target_text",
        "qa_sample",
        "matched_existing_ids",
        "ocr_confidence",
        "ocr_chinese_raw",
        "ocr_english_raw",
    ]
    with (OUT / "corpus.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=csv_fields, lineterminator="\n")
        writer.writeheader()
        for entry in entries:
            writer.writerow({field: entry.get(field, "") for field in csv_fields})

    category_counts = Counter(entry["category"] for entry in entries)
    orientation_counts = Counter(entry["orientation"] for entry in entries)
    region_counts = Counter(entry["region"] for entry in entries)
    mainland_manifest = json.loads(MAINLAND_MANIFEST.read_text(encoding="utf-8"))
    hk_manifest = json.loads(HK_MANIFEST.read_text(encoding="utf-8"))
    mainland_entries = [entry for entry in entries if entry["region"] == "CN"]
    hk_entries = [entry for entry in entries if entry["region"] == "HK"]
    regions_by_key: dict[str, set[str]] = {}
    for entry in entries:
        regions_by_key.setdefault(entry["english_key"], set()).add(entry["region"])
    matched_concepts = {
        key for key, regions in regions_by_key.items() if len(regions) >= 2
    }
    three_region_concepts = {
        key for key, regions in regions_by_key.items() if len(regions) == 3
    }
    manifest = {
        "title": "Terminology in Translation: Hong Kong, Mainland China, and Taiwan",
        "source": (
            "NAER 樂詞網, China Food Composition Table bilingual food names, "
            "and the FEHD public-market items booklet"
        ),
        "source_dataset": "農學名詞-食品科學與營養學名詞",
        "source_file": copy_target.name,
        "mainland_file": mainland_copy.name,
        "source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        "source_url": "https://terms.naer.edu.tw/",
        "license": (
            "NAER Government Website Open Data Declaration: reuse and adaptation permitted "
            "with attribution to NAER; third-party rights and moral rights still apply."
        ),
        "license_url": "https://terms.naer.edu.tw/mysite/about/2/",
        "collected": COLLECTED,
        "mainland_collected": mainland_manifest["retrieved"],
        "generated": GENERATED,
        "rows": len(entries),
        "regions": dict(region_counts),
        "comparison_concepts": len(matched_concepts),
        "matched_mainland_rows": len(mainland_entries),
        "matched_unique_english_terms": len(
            {entry["english_key"] for entry in mainland_entries}
        ),
        "mainland_source": MAINLAND_MANIFEST.relative_to(ROOT).as_posix(),
        "mainland_source_url": mainland_manifest["source_url"],
        "mainland_permission": (
            "Project owner confirmed permission on 2026-11-26 to publish the "
            "matched bilingual food-name records. The full nutritional table is not included."
        ),
        "hong_kong_source": HK_MANIFEST.relative_to(ROOT).as_posix(),
        "hong_kong_page_url": hk_manifest["source_page"],
        "hong_kong_pdf_url": hk_manifest["source_pdf"],
        "hong_kong_file": hk_copy.name,
        "hong_kong_review_file": hk_review_file,
        "hong_kong_collected": hk_manifest["retrieved"],
        "hong_kong_ocr_rows": len(hk_entries),
        "hong_kong_ocr_low_confidence_rows": hk_manifest["low_confidence_rows"],
        "hong_kong_source_note": (
            "Chinese-English pairs extracted by OCR from FEHD's official booklet. "
            "OCR terms remain unverified unless human_checked is true."
        ),
        "three_region_concepts": len(three_region_concepts),
        "two_region_concepts": len(matched_concepts) - len(three_region_concepts),
        "human_review": review_summary,
        "raw_rows": len(raw_rows) - 1,
        "missing_cells": 0,
        "multi_equivalent": sum(entry["multi_equivalent"] for entry in entries),
        "duplicate_normalized_terms": sum(
            entry["duplicate_normalized_term"] for entry in entries
        ),
        "qa_size": QA_SIZE,
        "qa_seed": RANDOM_SEED,
        "categories": dict(category_counts),
        "orientations": dict(orientation_counts),
        "classification_method": "Codex-assisted, deterministic rule audit, version 1.0",
        "human_checked": sum(entry["human_checked"] for entry in entries),
    }
    write_json(OUT / "manifest.json", manifest, pretty=True)

    written = ", ".join(
        [
            path.name
            for path in [
                OUT / "corpus.json",
                OUT / "corpus.csv",
                OUT / "manifest.json",
                copy_target,
                mainland_copy,
                hk_copy,
                hk_json_copy,
                hk_manifest_copy,
                RAW_OUT / hk_review_file,
            ]
        ]
    )
    print(f"Built {len(entries)} entries: {written}")
    print("Categories:", dict(category_counts))


if __name__ == "__main__":
    main()
