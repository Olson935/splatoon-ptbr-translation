"""Apply a JSON batch to the PT-BR CSV, validating MSBT control tokens."""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path


TOKEN_RE = re.compile(r"\{(?:TAG|END):[^}]*\}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("csv_file", type=Path)
    parser.add_argument("batch_file", type=Path)
    args = parser.parse_args()
    translations: dict[str, str] = json.loads(args.batch_file.read_text(encoding="utf-8"))
    with args.csv_file.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        columns = reader.fieldnames
        rows = list(reader)
    by_id = {row["id"]: row for row in rows}
    missing = sorted(set(translations) - set(by_id))
    if missing:
        raise SystemExit(f"Batch has unknown IDs: {missing[:5]}")
    for string_id, translated in translations.items():
        row = by_id[string_id]
        source_tokens = TOKEN_RE.findall(row["source"])
        translated_tokens = TOKEN_RE.findall(translated)
        if source_tokens != translated_tokens:
            raise SystemExit(f"Control-token mismatch for {string_id}")
        if row["source"].count(r"\n") > translated.count(r"\n"):
            raise SystemExit(f"Missing explicit line break for {string_id}")
        row["translation"] = translated
        row["status"] = "translated"
    with args.csv_file.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, quoting=csv.QUOTE_MINIMAL)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Applied {len(translations)} translations from {args.batch_file.name}")


if __name__ == "__main__":
    main()
