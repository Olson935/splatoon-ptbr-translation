"""Build a small Eden-compatible RomFS overlay from translated MSBT rows."""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import struct
import zipfile
from pathlib import Path

from extract_msbt_texts import parse_msbt, read_sections
from inspect_szs import yaz0_decode


TOKEN_RE = re.compile(r"\{(?:TAG|END):[^}]*\}")
TITLE_ID = "01003BC0000A0000"
MOD_NAME = "Splatoon2-PTBR-Test"


def _u32(data: bytes, offset: int, endian: str) -> int:
    return struct.unpack_from(endian + "I", data, offset)[0]


def _control_tokens_and_bytes(raw: bytes, endian: str) -> tuple[list[str], list[bytes]]:
    units = list(struct.unpack(endian + "H" * (len(raw) // 2), raw[: len(raw) & ~1]))
    tokens: list[str] = []
    chunks: list[bytes] = []
    i = 0
    while i < len(units):
        value = units[i]
        if value == 0:
            break
        if value == 0x000E and i + 3 < len(units):
            group, kind, size = units[i + 1 : i + 4]
            param_start = (i + 4) * 2
            param_end = param_start + size
            if param_end <= len(raw):
                token = f"{{TAG:{group:04X}:{kind:04X}:{raw[param_start:param_end].hex()}}}"
                byte_end = param_end + (param_end % 2)
                tokens.append(token)
                chunks.append(raw[i * 2 : byte_end])
                i += 4 + (size + 1) // 2
                continue
        elif value == 0x000F and i + 2 < len(units):
            group, kind = units[i + 1 : i + 3]
            tokens.append(f"{{END:{group:04X}:{kind:04X}}}")
            chunks.append(raw[i * 2 : (i + 3) * 2])
            i += 3
            continue
        i += 1
    return tokens, chunks


def _txt2_entries(payload: bytes, endian: str) -> tuple[list[bytes], int]:
    count = _u32(payload, 0, endian)
    table_end = 4 + count * 4
    if count > 0x100000 or table_end > len(payload):
        raise ValueError("Invalid TXT2 offset table")
    offsets = struct.unpack_from(endian + "I" * count, payload, 4) if count else ()
    entries = []
    for index, start in enumerate(offsets):
        end = offsets[index + 1] if index + 1 < count else len(payload)
        if start < table_end or end < start or end > len(payload):
            raise ValueError(f"Invalid TXT2 offsets at entry {index}")
        entries.append(payload[start:end])
    return entries, count


def _encode_translated_string(original: bytes, translated: str, endian: str) -> bytes:
    source_tokens, raw_tokens = _control_tokens_and_bytes(original, endian)
    translated_tokens = TOKEN_RE.findall(translated)
    if source_tokens != translated_tokens:
        raise ValueError("Translation changes or reorders MSBT control codes")
    pieces = re.split(r"(\{(?:TAG|END):[^}]*\})", translated)
    output = bytearray()
    token_index = 0
    codec = "utf-16-le" if endian == "<" else "utf-16-be"
    for piece in pieces:
        if TOKEN_RE.fullmatch(piece):
            if token_index >= len(translated_tokens) or piece != translated_tokens[token_index]:
                raise ValueError("Control-code token order changed")
            output.extend(raw_tokens[token_index])
            token_index += 1
        else:
            text = piece.replace(r"\n", "\n")
            output.extend(text.encode(codec))
    output.extend(b"\0\0")
    return bytes(output)


def _build_txt2(entries: list[bytes], endian: str) -> bytes:
    offsets = []
    cursor = 4 + 4 * len(entries)
    for entry in entries:
        offsets.append(cursor)
        cursor += len(entry)
    payload = bytearray(struct.pack(endian + "I", len(entries)))
    if offsets:
        payload.extend(struct.pack(endian + "I" * len(offsets), *offsets))
    for entry in entries:
        payload.extend(entry)
    return bytes(payload)


def _replace_msbt(data: bytes, archive_stem: str, file_name: str, translations: dict[str, str]) -> tuple[bytes, int]:
    endian, sections = read_sections(data)
    if b"TXT2" not in sections:
        return data, 0
    original_entries, _ = _txt2_entries(sections[b"TXT2"], endian)
    changed_entries = list(original_entries)
    changed = 0
    for index, entry in enumerate(original_entries):
        string_id = f"{archive_stem}/{file_name}#{index:04d}"
        translated = translations.get(string_id)
        if translated is None:
            continue
        raw = entry[:-2] if entry.endswith(b"\0\0") else entry
        changed_entries[index] = _encode_translated_string(raw, translated, endian)
        changed += 1
    if not changed:
        return data, 0

    output = bytearray(data[:32])
    section_count = struct.unpack_from(endian + "H", data, 14)[0]
    offset = 32
    for _ in range(section_count):
        header = bytearray(data[offset : offset + 16])
        magic = bytes(header[:4])
        size = _u32(data, offset + 4, endian)
        payload = data[offset + 16 : offset + 16 + size]
        if magic == b"TXT2":
            payload = _build_txt2(changed_entries, endian)
            struct.pack_into(endian + "I", header, 4, len(payload))
        output.extend(header)
        output.extend(payload)
        while len(output) % 16:
            output.append(0)
        offset = (offset + 16 + size + 15) & ~15
    struct.pack_into(endian + "I", output, 0x12, len(output))
    return bytes(output), changed


def _parse_sarc_entries(data: bytes) -> tuple[bytes, list[dict[str, object]], str, int]:
    raw = yaz0_decode(data)
    if raw[:4] != b"SARC":
        raise ValueError("Input archive is not SARC/Yaz0")
    bom = raw[6:8]
    endian = "<" if bom == b"\xff\xfe" else ">" if bom == b"\xfe\xff" else None
    if endian is None:
        raise ValueError(f"Unknown SARC byte order {bom.hex()}")
    data_offset = _u32(raw, 12, endian)
    count = struct.unpack_from(endian + "H", raw, 26)[0]
    nodes_start = 32
    sfnt_start = nodes_start + count * 16
    entries = []
    for index in range(count):
        node_pos = nodes_start + index * 16
        name_hash, name_info, start, end = struct.unpack_from(endian + "IIII", raw, node_pos)
        contents = raw[data_offset + start : data_offset + end]
        old_alignment = (start & -start) if start else 0x20
        alignment = max(4, min(old_alignment, 0x100))
        entries.append(
            {
                "node_pos": node_pos,
                "name_hash": name_hash,
                "name_info": name_info,
                "start": start,
                "contents": contents,
                "alignment": alignment,
            }
        )
    if raw[sfnt_start : sfnt_start + 4] != b"SFNT":
        raise ValueError("SARC name table is missing")
    names_start = sfnt_start + 8
    for entry in entries:
        name_info = int(entry["name_info"])
        if name_info & 0x01000000:
            name_offset = (name_info & 0x00FFFFFF) * 4
            raw_name = raw[names_start + name_offset : data_offset]
            entry["name"] = raw_name.split(b"\0", 1)[0].decode("utf-8", "replace")
        else:
            entry["name"] = ""
    return raw, entries, endian, data_offset


def _build_sarc(original: bytes, entries: list[dict[str, object]], endian: str, data_offset: int) -> bytes:
    output = bytearray(original[:data_offset])
    for entry in entries:
        alignment = int(entry["alignment"])
        while (len(output) - data_offset) % alignment:
            output.append(0)
        start = len(output) - data_offset
        contents = bytes(entry["contents"])
        output.extend(contents)
        end = len(output) - data_offset
        node_pos = int(entry["node_pos"])
        struct.pack_into(endian + "II", output, node_pos + 8, start, end)
    struct.pack_into(endian + "I", output, 8, len(output))
    return bytes(output)


def _yaz0_literal(data: bytes) -> bytes:
    output = bytearray(b"Yaz0" + struct.pack(">I", len(data)) + b"\0" * 8)
    for start in range(0, len(data), 8):
        chunk = data[start : start + 8]
        output.append(0xFF)
        output.extend(chunk)
    return bytes(output)


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=root / "private-input" / "splatoon-2" / "Message")
    parser.add_argument("--csv", type=Path, default=root / "games" / "splatoon-2" / "pt-BR" / "strings.csv")
    parser.add_argument("--output", type=Path, default=root / "dist" / MOD_NAME)
    args = parser.parse_args()

    with args.csv.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    translations = {row["id"]: row["translation"] for row in rows if row["translation"]}
    if not translations:
        raise SystemExit("No translated entries found; nothing to build.")
    changed_total = 0
    built_files: list[str] = []
    expected: dict[str, str] = {}
    for archive in sorted(args.input.glob("*USen.release.szs")):
        raw, entries, endian, data_offset = _parse_sarc_entries(archive.read_bytes())
        archive_changed = 0
        for entry in entries:
            file_name = str(entry["name"])
            contents = bytes(entry["contents"])
            if not file_name or not contents.startswith(b"MsgStdBn"):
                continue
            replaced, changed = _replace_msbt(contents, archive.stem, file_name, translations)
            if changed:
                entry["contents"] = replaced
                archive_changed += changed
        if archive_changed:
            rebuilt_sarc = _build_sarc(raw, entries, endian, data_offset)
            rebuilt_szs = _yaz0_literal(rebuilt_sarc)
            destination = args.output / "romfs" / "Message" / archive.name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(rebuilt_szs)
            changed_total += archive_changed
            built_files.append(archive.name)
            for row in rows:
                if row["translation"] and row["id"].startswith(archive.stem + "/"):
                    expected[row["id"]] = row["translation"]

    if changed_total != len(translations):
        raise SystemExit(f"Only applied {changed_total} of {len(translations)} CSV translations")

    # Read the built archives back and confirm every translated string round-trips.
    verified = 0
    for archive_name in built_files:
        archive_path = args.output / "romfs" / "Message" / archive_name
        archive_rows = parse_sarc_entries(yaz0_decode(archive_path.read_bytes()))
        archive_stem = Path(archive_name).stem
        for file_name, contents in archive_rows:
            if not contents.startswith(b"MsgStdBn"):
                continue
            for row in parse_msbt(contents, archive_stem, file_name):
                if row["id"] in expected:
                    if row["source"] != expected[row["id"]]:
                        raise SystemExit(f"Round-trip mismatch: {row['id']}")
                    verified += 1
    if verified != len(translations):
        raise SystemExit(f"Verified {verified} of {len(translations)} translated strings")

    readme = f"""# {MOD_NAME}\n\nTeste local da tradução PT-BR de Splatoon 2 (build 5.5.2, idioma USen).\n\nEste pacote aplica {verified} traduções; as demais mensagens ainda ficam em inglês.\n\n## Instalação no Eden\n\nCopie esta pasta para a pasta de mods do título {TITLE_ID}, mantendo `romfs/Message/` intacta. No Eden, também é possível abrir a localização dos mods pelo menu de contexto do jogo e copiar esta pasta para lá. Ative o mod na lista de mods e reinicie o jogo.\n\nTeste somente offline/campanha. Não use mods em partidas online.\n\nEste pacote não contém dados originais do jogo: somente arquivos de mensagem do overlay; não inclui dados originais do jogo.\n"""
    (args.output / "README.md").write_text(readme, encoding="utf-8")
    report = {"title_id": TITLE_ID, "game_version": "5.5.2", "translations": verified, "archives": built_files}
    (args.output / "build-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    switch_output = args.output.parent / f"{args.output.name}-Switch"
    switch_message_dir = switch_output / "atmosphere" / "contents" / TITLE_ID / "romfs" / "Message"
    switch_message_dir.mkdir(parents=True, exist_ok=True)
    for name in built_files:
        shutil.copy2(args.output / "romfs" / "Message" / name, switch_message_dir / name)
    switch_readme = f"""Splatoon 2 PT-BR — pacote de teste para Nintendo Switch\n\nBuild: 5.5.2 | Arquivo de origem: inglês dos EUA (USen) | Entradas traduzidas: {verified}\n\nInstalação: extraia a pasta `atmosphere` deste pacote para a raiz do cartão SD que usa Atmosphere. Os arquivos devem ficar em `atmosphere/contents/{TITLE_ID}/romfs/Message/`. Reinicie o console/jogo e confirme que o idioma do jogo está em inglês dos EUA.\n\nRequer Atmosphere com LayeredFS ativo. Este pacote é parcial; o restante permanece em inglês. Teste apenas no modo offline/campanha. Não use mods em partidas online.\n"""
    (switch_output / "README.txt").write_text(switch_readme, encoding="utf-8")
    switch_zip = switch_output.with_suffix(".zip")
    with zipfile.ZipFile(switch_zip, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in switch_output.rglob("*"):
            if path.is_file():
                archive.write(path, path.relative_to(switch_output))
    print(f"Built {verified} translated strings in {len(built_files)} archives at {args.output}")
    for name in built_files:
        print(f"  {name}")
    print(f"Switch LayeredFS package: {switch_output} (ZIP: {switch_zip})")


def parse_sarc_entries(raw: bytes) -> list[tuple[str, bytes]]:
    """Return named SARC members from an already decompressed SARC."""
    bom = raw[6:8]
    endian = "<" if bom == b"\xff\xfe" else ">" if bom == b"\xfe\xff" else None
    if endian is None or raw[:4] != b"SARC":
        raise ValueError("Invalid rebuilt SARC")
    data_offset = _u32(raw, 12, endian)
    count = struct.unpack_from(endian + "H", raw, 26)[0]
    nodes_start = 32
    sfnt_start = nodes_start + count * 16
    names_start = sfnt_start + 8
    result = []
    for index in range(count):
        node_pos = nodes_start + index * 16
        _name_hash, name_info, start, end = struct.unpack_from(endian + "IIII", raw, node_pos)
        name_offset = (name_info & 0x00FFFFFF) * 4
        raw_name = raw[names_start + name_offset : data_offset]
        name = raw_name.split(b"\0", 1)[0].decode("utf-8", "replace") if name_info & 0x01000000 else ""
        result.append((name, raw[data_offset + start : data_offset + end]))
    return result


if __name__ == "__main__":
    main()
