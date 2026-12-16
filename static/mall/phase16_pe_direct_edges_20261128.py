"""Phase 16: current PE-only byte, boundary and direct-call evidence.

This is read-only. It does not execute the client, attach to it, or modify
production/test sources. It records only observations tied to the current PE
digest: file mappings, bounded linear decode windows, direct CALL references,
and literal-byte occurrences for the three unresolved gift IDs.
"""
from datetime import datetime
import hashlib
import json
import struct
from pathlib import Path

import capstone
import pefile

ROOT = Path(__file__).resolve().parents[2]
PE_PATH = ROOT.parents[1] / "XVersion/WuXia_Client_dx12.exe"
EXPECTED_PE = "e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063"
TARGETS = {
    "seal_candidate_callee": 0x1912000,
    "dual_slot_candidate": 0x71D9C0,
    "paint_consumer": 0x3203000,
}
TABLE = 0x535D058
GIFT_IDS = [10631, 9684, 9388]

def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def mapping(pe: pefile.PE, va: int, size: int) -> dict:
    rva = va - pe.OPTIONAL_HEADER.ImageBase
    section = next(section for section in pe.sections if section.VirtualAddress <= rva and rva + size <= section.VirtualAddress + section.SizeOfRawData)
    offset = section.PointerToRawData + rva - section.VirtualAddress
    if pe.get_offset_from_rva(rva) != offset:
        raise ValueError(f"PE mapping mismatch at {va:#x}")
    return {
        "va": hex(va), "rva": hex(rva), "size": size, "file_offset": offset,
        "section": section.Name.rstrip(b"\0").decode("ascii"),
        "section_va": hex(section.VirtualAddress),
        "section_raw_offset": section.PointerToRawData,
        "section_raw_size": section.SizeOfRawData,
        "section_characteristics": hex(section.Characteristics),
    }

def read_at(path: Path, offset: int, size: int) -> bytes:
    with path.open("rb") as stream:
        stream.seek(offset)
        value = stream.read(size)
    if len(value) != size:
        raise ValueError("short PE read")
    return value

def decode_window(pe: pefile.PE, path: Path, start: int, requested: int = 0x400) -> dict:
    window_map = mapping(pe, start, requested)
    data = read_at(path, window_map["file_offset"], requested)
    decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    instructions = [{"address": hex(ins.address), "size": ins.size, "bytes": ins.bytes.hex(), "mnemonic": ins.mnemonic, "operands": ins.op_str} for ins in decoder.disasm(data, start)]
    first_ret = next((index for index, ins in enumerate(instructions) if ins["mnemonic"] == "ret"), None)
    return {
        "mapping": window_map,
        "window_sha256": hashlib.sha256(data).hexdigest(),
        "decoded_instruction_count": len(instructions),
        "first_ret_index": first_ret,
        "first_ret_address": instructions[first_ret]["address"] if first_ret is not None else None,
        "decode_ends_at_ret": first_ret is not None and first_ret == len(instructions) - 1,
        "instructions": instructions,
    }

def direct_call_xrefs(pe: pefile.PE, target: int) -> list[dict]:
    text = next(section for section in pe.sections if section.Characteristics & 0x20000000)
    data = bytes(text.get_data())
    start = pe.OPTIONAL_HEADER.ImageBase + text.VirtualAddress
    decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    decoder.detail = True
    result = []
    for ins in decoder.disasm(data, start):
        if ins.mnemonic != "call" or not ins.operands:
            continue
        operand = ins.operands[0]
        if operand.type == capstone.x86.X86_OP_IMM and operand.imm == target:
            result.append({"source": hex(ins.address), "target": hex(target), "bytes": ins.bytes.hex(), "operands": ins.op_str, "source_rva": hex(ins.address - pe.OPTIONAL_HEADER.ImageBase)})
    return result

def literal_occurrences(pe: pefile.PE, value: int) -> list[dict]:
    needle = struct.pack("<I", value)
    result = []
    for section in pe.sections:
        raw = bytes(section.get_data())
        cursor = 0
        while True:
            index = raw.find(needle, cursor)
            if index < 0:
                break
            va = pe.OPTIONAL_HEADER.ImageBase + section.VirtualAddress + index
            result.append({"va": hex(va), "rva": hex(va - pe.OPTIONAL_HEADER.ImageBase), "file_offset": section.PointerToRawData + index, "section": section.Name.rstrip(b"\0").decode("ascii"), "raw_hex": needle.hex()})
            cursor = index + 1
    return result

def main() -> None:
    actual = sha256(PE_PATH)
    if actual != EXPECTED_PE:
        raise ValueError(f"PE identity changed: {actual}")
    pe = pefile.PE(str(PE_PATH), fast_load=True)
    try:
        table_mapping = mapping(pe, TABLE, 24)
        table_bytes = read_at(PE_PATH, table_mapping["file_offset"], 24)
        slots = list(struct.unpack("<3Q", table_bytes))
        targets = {name: {"address": hex(address), "window": decode_window(pe, PE_PATH, address), "direct_call_xrefs": direct_call_xrefs(pe, address)} for name, address in TARGETS.items()}
        gifts = {str(value): literal_occurrences(pe, value) for value in GIFT_IDS}
        report = {
            "schema": "phase16-current-pe-direct-edges-v1",
            "recorded_at": datetime.now().astimezone().isoformat(),
            "authority": "current shipped client PE; static bytes only",
            "identity": {"path": str(PE_PATH), "sha256": actual, "size": PE_PATH.stat().st_size, "image_base": hex(pe.OPTIONAL_HEADER.ImageBase), "machine": hex(pe.FILE_HEADER.Machine)},
            "table_0x535D058": {"mapping": table_mapping, "raw_hex": table_bytes.hex(), "slots": [hex(value) for value in slots]},
            "targets": targets,
            "gift_id_literal_occurrences": gifts,
            "conclusion": "This report authenticates current-PE mappings, bounded byte decodes, direct CALL references, and literal occurrences only. It does not establish server eligibility, runtime activity state, random rules, or a complete consumer contract.",
            "scope": {"executed_client": False, "attached_client": False, "service_control": False, "production_writes": [], "test_writes": [], "mcp_provider": "ida-open-failed-for-function-fetch"},
        }
    finally:
        pe.close()
    output = Path(__file__).with_suffix(".json")
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"sha256": actual, "targets": {key: {"first_ret_address": value["window"]["first_ret_address"], "decode_ends_at_ret": value["window"]["decode_ends_at_ret"], "direct_call_xrefs": len(value["direct_call_xrefs"])} for key, value in targets.items()}, "gift_literal_counts": {key: len(value) for key, value in gifts.items()}}, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
