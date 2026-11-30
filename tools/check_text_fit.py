"""Flag translated MSBT strings that may overflow their original text area."""

from __future__ import annotations

import argparse
import csv
import re
from pathlib import Path


TOKEN_RE = re.compile(r"\{(?:TAG|END):[^}]*\}")
PARAGRAPH_BREAK = "{TAG:0000:0004:}"


def visible_lines(text: str) -> list[str]:
    text = text.replace(PARAGRAPH_BREAK, r"\n")
    text = TOKEN_RE.sub("", text)
    return [line.strip() for line in text.split(r"\n")]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("csv_file", type=Path)
    parser.add_argument("--threshold", type=float, default=1.15, help="Warn when target's longest line exceeds source by this ratio")
    args = parser.parse_args()
    with args.csv_file.open(encoding="utf-8-sig", newline="") as stream:
        rows = [row for row in csv.DictReader(stream) if row["translation"]]
    risks = []
    for row in rows:
        source_lines = visible_lines(row["source"])
        target_lines = visible_lines(row["translation"])
        source_max = max((len(line) for line in source_lines), default=0)
        target_max = max((len(line) for line in target_lines), default=0)
        ratio = target_max / max(source_max, 1)
        if ratio >= args.threshold or len(target_lines) > len(source_lines):
            risks.append((ratio, row["id"], source_max, target_max, len(source_lines), len(target_lines), row["translation"]))
    risks.sort(reverse=True)
    print(f"Translated entries checked: {len(rows)}")
    print(f"Possible layout risks (heuristic only): {len(risks)}")
    for ratio, string_id, source_max, target_max, source_lines, target_lines, text in risks:
        print(f"{ratio:.2f}x | chars {source_max}->{target_max} | lines {source_lines}->{target_lines} | {string_id}")
        print(f"  {text}")


if __name__ == "__main__":
    main()
