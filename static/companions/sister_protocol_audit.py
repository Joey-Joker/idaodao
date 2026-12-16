"""Reproduce Sister package IDs and scalar debug-decoder evidence.

Reads the saved historical DX12 text through current_listen_static; it never
loads or executes the game. Static output does not establish live wire framing.
"""
from pathlib import Path
import hashlib
import json
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import current_listen_static as n

BASE = 0x400000
NAME_SWITCH_BASE = 0x32CA
NAME_BYTE_TABLE = BASE + 0x392D400
NAME_JUMP_TABLE = BASE + 0x392D3AC
SELECTOR_TABLE = 0x3BD486C

SISTER_CASES = {
    0x3D22776: "CS_MSGID_SISTER_FULL_DATA_REQ",
    0x3D2277E: "CS_MSGID_SISTER_FULL_DATA_SYNC",
    0x3D22786: "CS_MSGID_SISTER_FASHION_CHANGE_REQ",
    0x3D2278E: "CS_MSGID_SISTER_FASHION_CHANGE_RSP",
    0x3D22796: "CS_MSGID_SISTER_MODEL_CHANGE_REQ",
    0x3D2279E: "CS_MSGID_SISTER_MODEL_CHANGE_RSP",
    0x3D227A6: "CS_MSGID_SISTER_RESPAWN_NTF",
    0x3D227AE: "CS_MSGID_SISTER_ENTER_SEA",
    0x3D227B6: "CS_MSGID_SISTER_LEAVE_SEA",
    0x3D227BE: "CS_MSGID_SISTER_AVATAR_FLAG_CHANGE_REQ",
    0x3D227C6: "CS_MSGID_SISTER_AVATAR_FLAG_CHANGE_RSP",
}


def name_to_id():
    found = {}
    for index in range(0xD1):
        case_index = n.rd(NAME_BYTE_TABLE + index, 1)[0]
        target = BASE + struct.unpack("<i", n.rd(NAME_JUMP_TABLE + case_index * 4, 4))[0]
        if target in SISTER_CASES:
            found[SISTER_CASES[target]] = NAME_SWITCH_BASE + index
    return found


def selector_targets():
    return [BASE + struct.unpack("<i", n.rd(SELECTOR_TABLE + i * 4, 4))[0]
            for i in range(11)]


def main():
    ids = name_to_id()
    targets = selector_targets()
    rows = []
    for index, target in enumerate(targets):
        msg_id = 0x3390 + index
        rows.append({"id": hex(msg_id), "name": SISTER_CASES.get(
            {0x3BD452F: 0x3D22776, 0x3BD457F: 0x3D2277E,
             0x3BD45CF: 0x3D22786, 0x3BD461F: 0x3D2278E,
             0x3BD466F: 0x3D22796, 0x3BD46BF: 0x3D2279E,
             0x3BD470F: 0x3D227A6, 0x3BD475F: 0x3D227AE,
             0x3BD47AF: 0x3D227B6, 0x3BD47F8: 0x3D227BE,
             0x3BD4810: 0x3D227C6}[target]),
            "selector_index": index, "selector_case_va": hex(target)})
    result = {
        "evidence_kind": "static historical DX12 text; not live runtime evidence",
        "exe": str(n.EXE_PATH),
        "exe_sha256": hashlib.sha256(n.EXE_PATH.read_bytes()).hexdigest(),
        "text_dump": str(n.DUMP_PATH),
        "text_dump_sha256": hashlib.sha256(n.DUMP).hexdigest(),
        "name_switch": {"function_va": "0x3d226ec", "byte_table_va": hex(NAME_BYTE_TABLE),
                        "relative_jump_table_va": hex(NAME_JUMP_TABLE),
                        "case_base_id": hex(NAME_SWITCH_BASE),
                        "decoded_ids": ids},
        "selector": {"function_va": "0x3bd44f0", "table_va": hex(SELECTOR_TABLE),
                     "dispatch_id_base": "0x3390", "max_selector_index": 10,
                     "messages": rows},
        "full_data_struct_debug_fields": {
            "request": {"message_id": "0x3390", "formatter_va": "0x39f74b0",
                        "field_offset": 0, "field_width_bytes": 1,
                        "field_name_va": "0x57b9758", "field_name": "b_reserve"},
            "sync": {"message_id": "0x3391", "formatter_va": "0x391dcd0",
                     "field_offset": 0, "field_width_bytes": 4,
                     "field_name_va": "0x57b183c", "field_name": "iRet"},
            "interpretation": "Generated static debug-format callbacks expose these scalar fields. They do not prove complete live wire framing or server behavior."},
        "cultivation_gap": "The bounded CS_MSGID_SISTER name set is limited to the 11 messages above; no feed, level, attribute, skill, or cultivation mutation message is identified by this package mapping. Client-side QSSister* classes and Logic.GamePlay.SisterConfig show client feature logic/config, not a corresponding server contract."
    }
    if set(ids.values()) != {0x3390 + i for i in range(11)}:
        raise RuntimeError(f"unexpected sister message mapping: {ids}")
    if [r["id"] for r in rows] != [hex(0x3390 + i) for i in range(11)]:
        raise RuntimeError("selector ID mapping is inconsistent")
    out = HERE / "sister_protocol_audit.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
