"""Inspect Yaz0/SARC archives from the local Splatoon 2 source dump."""

from __future__ import annotations

import argparse
import struct
from pathlib import Path


def yaz0_decode(data: bytes) -> bytes:
    if not data.startswith(b"Yaz0"):
        return data
    expected = struct.unpack_from(">I", data, 4)[0]
    src = 16
    out = bytearray()
    while len(out) < expected:
        flags = data[src]
        src += 1
        for bit in range(7, -1, -1):
            if len(out) >= expected:
                break
            if flags & (1 << bit):
                out.append(data[src])
                src += 1
                continue
            first, second = data[src], data[src + 1]
            src += 2
            distance = ((first & 0x0F) << 8) | second
            length = first >> 4
            if length == 0:
                length = data[src] + 0x12
                src += 1
            else:
                length += 2
            copy_from = len(out) - distance - 1
            for _ in range(min(length, expected - len(out))):
                out.append(out[copy_from])
                copy_from += 1
    return bytes(out)


def parse_sarc(data: bytes) -> list[tuple[str, bytes]]:
    data = yaz0_decode(data)
    if data[:4] != b"SARC":
        raise ValueError(f"Expected SARC after Yaz0 decode, got {data[:8]!r}")
    bom = data[6:8]
    endian = ">" if bom == b"\xfe\xff" else "<" if bom == b"\xff\xfe" else None
    if endian is None:
        raise ValueError(f"Unknown SARC byte order: {bom.hex()}")
    data_offset = struct.unpack_from(endian + "I", data, 12)[0]
    if data[20:24] != b"SFAT":
        raise ValueError("Missing SFAT section")
    node_count = struct.unpack_from(endian + "H", data, 26)[0]
    nodes_start = 32
    sfnt_start = nodes_start + node_count * 16
    if data[sfnt_start : sfnt_start + 4] != b"SFNT":
        raise ValueError("Missing SFNT section")
    names_start = sfnt_start + 8
    files = []
    for index in range(node_count):
        node = nodes_start + index * 16
        _name_hash, name_info, start, end = struct.unpack_from(endian + "IIII", data, node)
        if name_info & 0x01000000:
            name_offset = (name_info & 0x00FFFFFF) * 4
            raw_name = data[names_start + name_offset :]
            name = raw_name.split(b"\0", 1)[0].decode("utf-8", "replace")
        else:
            name = f"hash_{index:04x}"
        files.append((name, data[data_offset + start : data_offset + end]))
    return files


def inspect_msbt(data: bytes) -> None:
    if data[:8] != b"MsgStdBn":
        raise ValueError("Not an MSBT file")
    bom = data[8:10]
    endian = "<" if bom == b"\xff\xfe" else ">" if bom == b"\xfe\xff" else None
    if endian is None:
        raise ValueError(f"Unknown MSBT byte order: {bom.hex()}")
    section_count = struct.unpack_from(endian + "H", data, 14)[0]
    print(f"  MSBT endian={endian} encoding={data[10]} version={data[11]} sections={section_count}")
    offset = 32
    for _ in range(section_count):
        magic = data[offset : offset + 4]
        size = struct.unpack_from(endian + "I", data, offset + 4)[0]
        payload = data[offset + 16 : offset + 16 + size]
        print(f"  {magic.decode('ascii', 'replace')} size={size} payload={payload[:48].hex(' ')}")
        offset = (offset + 16 + size + 15) & ~15


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    decoded = yaz0_decode(args.archive.read_bytes())
    print(f"archive={args.archive.name} decoded_size={len(decoded)} magic={decoded[:8]!r}")
    for name, contents in parse_sarc(decoded):
        print(f"{len(contents):8} {contents[:8]!r} {name}")
        if name == "CoopStageName.msbt":
            inspect_msbt(contents)


if __name__ == "__main__":
    main()
