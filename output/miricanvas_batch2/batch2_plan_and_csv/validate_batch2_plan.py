#!/usr/bin/env python3
"""Validate the batch-2 Magnific prompt CSV and Miricanvas metadata draft."""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROMPTS = ROOT / "batch2_prompts_magnific.csv"
META = ROOT / "batch2_metadata_draft.csv"

FILE_RE = re.compile(r"^(2[1-9]|[34][0-9]|50)_[a-z0-9_]+$")
EXPECTED_NUMS = {str(n) for n in range(21, 51)}

PROMPT_HEADER = ["no", "fileName", "elementName", "english_prompt"]
META_HEADER = ["fileName", "uniqueId", "elementName", "keywords", "tier", "contentType"]

BATCH1_NAMES = {
    "황금빛 확성기",
    "레드 골드 선물 상자",
    "파스텔 핑크 쇼핑백",
    "귀여운 로켓",
    "민트 체크 뱃지",
    "황금 별 세트",
    "코랄 하트",
    "황금 동전과 지폐",
    "빈 가격표 태그",
    "황금 알람 벨",
    "전통 복주머니",
    "떡국 한 그릇",
    "새해 세뱃돈 봉투",
    "청사초롱 전통 등",
    "새해 폭죽 파티",
    "겨울 눈사람",
    "핫코코아 머그컵",
    "태극무늬 전통 부채",
    "붉은 말 조각상",
    "새해 일출과 구름",
}


def load_csv(path: Path) -> tuple[list[str], list[dict[str, str]], list[str]]:
    errors: list[str] = []
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        errors.append(f"{path.name}: UTF-8 BOM is present")
    text = raw.decode("utf-8")
    lines = text.splitlines()
    if not lines:
        return [], [], errors + [f"{path.name}: empty file"]
    header = next(csv.reader([lines[0]]))
    rows = list(csv.DictReader(lines))
    return header, rows, errors


def dupes(values: list[str]) -> list[str]:
    seen: set[str] = set()
    found: list[str] = []
    for value in values:
        if value in seen and value not in found:
            found.append(value)
        seen.add(value)
    return found


def main() -> int:
    errors: list[str] = []
    prompt_header, prompt_rows, prompt_errors = load_csv(PROMPTS)
    meta_header, meta_rows, meta_errors = load_csv(META)
    errors.extend(prompt_errors)
    errors.extend(meta_errors)

    if prompt_header != PROMPT_HEADER:
        errors.append(f"prompt header {prompt_header!r} != {PROMPT_HEADER!r}")
    if meta_header != META_HEADER:
        errors.append(f"metadata header {meta_header!r} != {META_HEADER!r}")
    if len(prompt_rows) != 30:
        errors.append(f"prompt rows {len(prompt_rows)} != 30")
    if len(meta_rows) != 30:
        errors.append(f"metadata rows {len(meta_rows)} != 30")

    prompt_files = [row.get("fileName", "") for row in prompt_rows]
    meta_files = [row.get("fileName", "") for row in meta_rows]
    prompt_names = [row.get("elementName", "") for row in prompt_rows]
    meta_names = [row.get("elementName", "") for row in meta_rows]

    for label, files in (("prompt", prompt_files), ("metadata", meta_files)):
        for item in dupes(files):
            errors.append(f"{label} fileName duplicate: {item}")
        for name in files:
            if not FILE_RE.fullmatch(name):
                errors.append(f"{label} fileName regex fail: {name}")
    for label, names in (("prompt", prompt_names), ("metadata", meta_names)):
        for item in dupes(names):
            errors.append(f"{label} elementName duplicate: {item}")
        overlap = sorted(set(names) & BATCH1_NAMES)
        for item in overlap:
            errors.append(f"{label} batch1 elementName overlap: {item}")

    prompt_nums = [name.split("_", 1)[0] for name in prompt_files if "_" in name]
    meta_nums = [name.split("_", 1)[0] for name in meta_files if "_" in name]
    if set(prompt_nums) != EXPECTED_NUMS:
        errors.append(f"prompt prefixes {sorted(set(prompt_nums))} != 21-50")
    if set(meta_nums) != EXPECTED_NUMS:
        errors.append(f"metadata prefixes {sorted(set(meta_nums))} != 21-50")
    if prompt_files != meta_files:
        errors.append("fileName order differs between prompt CSV and metadata CSV")
    if prompt_names != meta_names:
        errors.append("elementName order differs between prompt CSV and metadata CSV")

    keyword_errors = 0
    for row in meta_rows:
        keywords = [part.strip() for part in row.get("keywords", "").split(",")]
        if len(keywords) != 15 or any(not part for part in keywords):
            keyword_errors += 1
            errors.append(f"{row.get('fileName', '')}: keywords {len(keywords)} != 15")
            continue
        if len(set(keywords)) != 15:
            keyword_errors += 1
            errors.append(f"{row.get('fileName', '')}: duplicate keyword inside the row")
        if row.get("uniqueId", None) != "":
            errors.append(f"{row.get('fileName', '')}: uniqueId is not empty")
        if row.get("tier") != "Premium":
            errors.append(f"{row.get('fileName', '')}: tier {row.get('tier')!r} != Premium")
        if row.get("contentType") != "PNG element":
            errors.append(
                f"{row.get('fileName', '')}: contentType {row.get('contentType')!r} != PNG element"
            )

    phrase_misses = 0
    for row in prompt_rows:
        prompt = row.get("english_prompt", "")
        missing = [phrase for phrase in ("white background", "no text") if phrase not in prompt]
        if missing or not prompt.startswith("3d cute clay icon of a "):
            phrase_misses += 1
            errors.append(
                f"{row.get('fileName', '')}: prompt missing {missing or ['template start']}"
            )
        if row.get("no") != row.get("fileName", "").split("_", 1)[0]:
            errors.append(f"{row.get('fileName', '')}: no {row.get('no')!r} does not match fileName")

    file_dupes = len(dupes(prompt_files)) + len(dupes(meta_files))
    name_dupes = len(dupes(prompt_names)) + len(dupes(meta_names))
    batch1_overlaps = len(set(prompt_names) & BATCH1_NAMES) + len(set(meta_names) & BATCH1_NAMES)
    summary = (
        f"prompts_rows={len(prompt_rows)} metadata_rows={len(meta_rows)} "
        f"fileName_dupes={file_dupes} elementName_dupes={name_dupes} "
        f"keyword_errors={keyword_errors} batch1_name_overlaps={batch1_overlaps} "
        f"prompt_phrase_misses={phrase_misses}"
    )
    if errors:
        print("FAIL")
        print(summary)
        for error in errors:
            print(f"- {error}")
        return 1
    print("PASS")
    print(summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
