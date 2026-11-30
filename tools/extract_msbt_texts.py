"""Export the English MSBT strings from Splatoon 2's local SZS archives."""

from __future__ import annotations

import argparse
import csv
import struct
import sys
from collections import defaultdict
from pathlib import Path

from inspect_szs import parse_sarc


def read_sections(data: bytes) -> tuple[str, dict[bytes, bytes]]:
    if data[:8] != b"MsgStdBn":
        raise ValueError("Not an MSBT file")
    bom = data[8:10]
    endian = "<" if bom == b"\xff\xfe" else ">" if bom == b"\xfe\xff" else None
    if endian is None:
        raise ValueError(f"Unknown MSBT byte order: {bom.hex()}")
    section_count = struct.unpack_from(endian + "H", data, 14)[0]
    sections: dict[bytes, bytes] = {}
    offset = 32
    for _ in range(section_count):
        magic = data[offset : offset + 4]
        size = struct.unpack_from(endian + "I", data, offset + 4)[0]
        if offset + 16 + size > len(data):
            raise ValueError(f"Truncated {magic!r} section")
        sections[magic] = data[offset + 16 : offset + 16 + size]
        offset = (offset + 16 + size + 15) & ~15
    return endian, sections


def read_labels(payload: bytes, endian: str) -> dict[int, list[str]]:
    if len(payload) < 4:
        return {}
    group_count = struct.unpack_from(endian + "I", payload)[0]
    if group_count > 0x10000 or 4 + group_count * 8 > len(payload):
        return {}
    labels: dict[int, list[str]] = defaultdict(list)
    for group in range(group_count):
        count, offset = struct.unpack_from(endian + "II", payload, 4 + group * 8)
        if count > 0x10000 or offset >= len(payload):
            continue
        pos = offset
        for _ in range(count):
            if pos >= len(payload):
                break
            name_len = payload[pos]
            pos += 1
            if pos + name_len + 4 > len(payload):
                break
            name = payload[pos : pos + name_len].decode("ascii", "replace")
            pos += name_len
            string_index = struct.unpack_from(endian + "I", payload, pos)[0]
            pos += 4
            labels[string_index].append(name)
    return labels


def render_text(raw: bytes, endian: str) -> str:
    """Render UTF-16 MSBT text while making control codes safe to translate."""
    if len(raw) % 2:
        raw = raw[:-1]
    units = list(struct.unpack(endian + "H" * (len(raw) // 2), raw)) if raw else []
    out: list[str] = []
    i = 0
    while i < len(units):
        value = units[i]
        if value == 0:
            break
        if value == 0x000E and i + 3 < len(units):
            group, kind, size = units[i + 1 : i + 4]
            byte_count = size
            param_start = (i + 4) * 2
            param_end = param_start + byte_count
            if param_end <= len(raw):
                params = raw[param_start:param_end].hex()
                out.append(f"{{TAG:{group:04X}:{kind:04X}:{params}}}")
                i = i + 4 + (byte_count + 1) // 2
                continue
            out.append("{TAG:UNPARSED}")
        elif value == 0x000F and i + 2 < len(units):
            group, kind = units[i + 1 : i + 3]
            out.append(f"{{END:{group:04X}:{kind:04X}}}")
            i += 3
            continue
        elif value == 0x000A:
            out.append(r"\n")
        elif 0xD800 <= value <= 0xDBFF and i + 1 < len(units) and 0xDC00 <= units[i + 1] <= 0xDFFF:
            pair = struct.pack(endian + "HH", value, units[i + 1])
            out.append(pair.decode("utf-16-le" if endian == "<" else "utf-16-be"))
            i += 2
            continue
        else:
            out.append(chr(value))
        i += 1
    return "".join(out)


def parse_msbt(data: bytes, archive_name: str, file_name: str) -> list[dict[str, str]]:
    endian, sections = read_sections(data)
    if b"TXT2" not in sections:
        return []
    payload = sections[b"TXT2"]
    if len(payload) < 4:
        return []
    count = struct.unpack_from(endian + "I", payload)[0]
    offsets_end = 4 + count * 4
    if count > 0x100000 or offsets_end > len(payload):
        raise ValueError(f"Invalid TXT2 table in {file_name}")
    offsets = list(struct.unpack_from(endian + "I" * count, payload, 4)) if count else []
    labels = read_labels(sections.get(b"LBL1", b""), endian)
    rows = []
    for index, start in enumerate(offsets):
        end = offsets[index + 1] if index + 1 < len(offsets) else len(payload)
        if start < offsets_end or end < start or end > len(payload):
            raise ValueError(f"Invalid TXT2 string offsets in {file_name} at index {index}")
        raw = payload[start:end]
        raw = raw[: len(raw) - (len(raw) % 2)]
        if raw.endswith(b"\0\0"):
            raw = raw[:-2]
        text = render_text(raw, endian)
        names = labels.get(index, [])
        label_text = " | ".join(names) if names else f"entry {index}"
        rows.append(
            {
                "id": f"{archive_name}/{file_name}#{index:04d}",
                "source": text,
                "translation": "",
                "context": f"{file_name} — {label_text}",
                "char_limit": "",
                "status": "todo",
                "notes": "",
            }
        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True, help="Folder containing the USen .szs archives")
    parser.add_argument("--output", type=Path, required=True, help="Output CSV path")
    args = parser.parse_args()

    rows: list[dict[str, str]] = []
    archive_counts: dict[str, tuple[int, int]] = {}
    errors: list[str] = []
    for archive in sorted(args.input.glob("*USen.release.szs")):
        archive_files = parse_sarc(archive.read_bytes())
        file_count = 0
        message_count = 0
        for file_name, contents in archive_files:
            if not contents.startswith(b"MsgStdBn"):
                continue
            file_count += 1
            try:
                file_rows = parse_msbt(contents, archive.stem, file_name)
            except (ValueError, struct.error) as exc:
                errors.append(f"{archive.name}/{file_name}: {exc}")
                continue
            rows.extend(file_rows)
            message_count += len(file_rows)
        archive_counts[archive.name] = (file_count, message_count)

    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(f"Stopped: {len(errors)} MSBT files could not be parsed; CSV not written.")
    if not rows:
        raise SystemExit(f"No USen MSBT strings found in {args.input}")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.output.exists():
        with args.output.open(encoding="utf-8-sig", newline="") as stream:
            previous = {row["id"]: row for row in csv.DictReader(stream)}
        preserved = 0
        for row in rows:
            old = previous.get(row["id"])
            if old and old.get("source") == row["source"] and old.get("translation"):
                row["translation"] = old["translation"]
                row["status"] = old.get("status") or "translated"
                row["notes"] = old.get("notes", "")
                preserved += 1
        print(f"Preserved {preserved} existing translations")
    columns = ["id", "source", "translation", "context", "char_limit", "status", "notes"]
    with args.output.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, quoting=csv.QUOTE_MINIMAL)
        writer.writeheader()
        writer.writerows(rows)

    for name, (files, messages) in archive_counts.items():
        print(f"{name}: {files} MSBT files, {messages} strings")
    print(f"Total: {len(rows)} strings -> {args.output}")


if __name__ == "__main__":
    main()
