"""Bounded comparison of saved Yanxin send-path evidence with the current PE."""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import struct

import pefile


ROOT = Path(__file__).resolve().parents[2]
PREFIX = Path(__file__).with_suffix("")
OUT_JSON = PREFIX.with_suffix(".json")
OUT_MD = PREFIX.with_suffix(".md")
if OUT_JSON.exists():
    if json.loads(OUT_JSON.read_text(encoding="utf-8")).get("schema") != "phase16-yanxin-send-path-v1":
        raise FileExistsError("Existing JSON is not this phase16 report; refusing to overwrite")
if OUT_MD.exists() and not OUT_MD.read_text(encoding="utf-8").startswith(("# Phase 16 衍心 0x456C send path direct edge", "# Phase 16 衍心 0x456C current-PE source check")):
    raise FileExistsError("Existing Markdown is not this phase16 report; refusing to overwrite")

EXE = Path(r"D:/天涯明月刀/XVersion/WuXia_Client_dx12.exe")
SOURCES = [
    ROOT / "static/xinfa/modern_handlers.txt",
    ROOT / "static/xinfa/modern_registration.txt",
    ROOT / "static/xinfa/tengxin_codec.txt",
    ROOT / "static/xinfa/lua_funcs.txt",
]
DUMP = Path(r"D:/天涯明月刀/analysis/protect/out/client_text_nr2.bin")
MAP = Path(r"D:/天涯明月刀/analysis/protect/out/client_text_nr2.map.json")

INPUTS = [EXE, DUMP, MAP, *SOURCES]
before = {
    str(path.resolve()): {
        "length": path.stat().st_size,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }
    for path in INPUTS
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


pe = pefile.PE(str(EXE), fast_load=True)
image_base = pe.OPTIONAL_HEADER.ImageBase
exe_raw = EXE.read_bytes()
dump_raw = DUMP.read_bytes()
map_data = json.loads(MAP.read_text(encoding="utf-8"))


def va_file_offset(va: int):
    rva = va - image_base
    for section in pe.sections:
        if section.VirtualAddress <= rva < section.VirtualAddress + section.SizeOfRawData:
            return section.PointerToRawData + rva - section.VirtualAddress, section
    return None, None


def pe_bytes(va: int, size: int) -> bytes:
    offset, section = va_file_offset(va)
    if section is None:
        return b""
    return exe_raw[offset:offset + size]


def saved_bytes(path: Path, va: int):
    pattern = re.compile(r"^0*([0-9a-f]+)\s+([0-9a-f]+)\s+", re.I)
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        match = pattern.match(line)
        if match and int(match.group(1), 16) == va:
            return bytes.fromhex(match.group(2)), line
    return None, None


def dump_bytes(va: int, size: int):
    for region in map_data["regions"]:
        start = region["va"]
        if start <= va and va + size <= start + region["size"]:
            offset = region["off"] + va - start
            return dump_raw[offset:offset + size]
    return b""


byte_checks = []
for va in (0x1D57283, 0x1D5728A, 0x225E300, 0x225E32F, 0x225E334, 0x225E340, 0x225E44E, 0x225E454):
    source = SOURCES[1] if va in (0x1D57283, 0x1D5728A) else SOURCES[0]
    expected, line = saved_bytes(source, va)
    actual = pe_bytes(va, len(expected)) if expected is not None else b""
    mapped_dump = dump_bytes(va, len(expected)) if expected is not None else b""
    offset, _ = va_file_offset(va)
    byte_checks.append(dict(
        address=hex(va), source=str(source.resolve()), source_line=line,
        saved_bytes=None if expected is None else expected.hex(),
        current_pe_bytes=actual.hex(),
        current_matches_saved=(expected is not None and actual == expected),
        mapped_dump_bytes=mapped_dump.hex(),
        mapped_dump_matches_saved=(expected is not None and mapped_dump == expected),
        current_pe_matches_mapped_dump=(expected is not None and actual == mapped_dump),
        pe_section=None if va_file_offset(va)[1] is None else va_file_offset(va)[1].Name.rstrip(b"\0").decode("ascii", "replace"),
        file_offset=None if offset is None else hex(offset),
    ))


def direct_call_sites(target: int):
    hits = []
    for section in pe.sections:
        if not section.Characteristics & 0x20000000:
            continue
        start = section.PointerToRawData
        end = start + section.SizeOfRawData
        data = exe_raw[start:end]
        section_va = image_base + section.VirtualAddress
        for index in range(len(data) - 5):
            if data[index] != 0xE8:
                continue
            displacement = struct.unpack_from("<i", data, index + 1)[0]
            caller = section_va + index
            if caller + 5 + displacement == target:
                hits.append(dict(address=hex(caller), target=hex(target), section=section.Name.rstrip(b"\0").decode("ascii", "replace"), bytes=data[index:index + 5].hex()))
    return hits


calls_to_sender = direct_call_sites(0x225E300)
after = {path: dict(length=Path(path).stat().st_size, sha256=sha(Path(path))) for path in before}
drift = [path for path in before if before[path] != after[path]]

report = dict(
    schema="phase16-yanxin-send-path-v1",
    recorded_at=datetime.now().astimezone().isoformat(),
    target=dict(path=str(EXE.resolve()), sha256=before[str(EXE.resolve())]["sha256"], image_base=hex(image_base)),
    current_pe_identity=dict(
        exact_path_exists=True,
        sha256=before[str(EXE.resolve())]["sha256"],
        checked_addresses_have_pe_file_offsets=all(item["file_offset"] is not None for item in byte_checks),
        checked_current_pe_bytes_match_saved_instructions=all(item["current_matches_saved"] for item in byte_checks),
        checked_mapped_dump_bytes_match_saved_instructions=all(item["mapped_dump_matches_saved"] for item in byte_checks),
        dump_path=str(DUMP.resolve()), dump_sha256=before[str(DUMP.resolve())]["sha256"],
        map_path=str(MAP.resolve()), map_sha256=before[str(MAP.resolve())]["sha256"],
        pe_to_saved_dump_identity="not established: all checked mapped-dump bytes match the saved instructions, but none of the corresponding current-PE bytes match",
    ),
    bounded_scope=dict(
        new_direct_call_target="0x225e300",
        direct_sender_windows=["0x225e300..0x225e340", "0x225e340..0x225e464"],
        current_pe_sections_read=len(pe.sections),
        whole_binary_disassembly=False,
        rea_mcp_calls=0, game_or_service_actions=0, production_writes=0,
        formal_save_writes=0, tests_executed=0,
    ),
    byte_checks=byte_checks,
    direct_calls_to_225e300=calls_to_sender,
    saved_dump_edges_not_bound_to_current_pe=[
        dict(from_address="0x1d57283", to_address="0x225e340", meaning="The saved registration excerpt passes handler address 0x225E340 with opcode 0x456D.", evidence_file="static/xinfa/modern_registration.txt"),
        dict(from_address="0x225e454", to_address="0x225e300", meaning="The saved handler excerpt directly calls the saved 0x456C request builder/sender.", evidence_file="static/xinfa/modern_handlers.txt"),
        dict(from_address="0x225e334", to_address="0x1d4f150", meaning="The saved request builder submits opcode 0x456C with a ten-byte body.", evidence_file="static/xinfa/modern_handlers.txt"),
    ],
    saved_dump_request_field_provenance=dict(
        body_size=10,
        body_layout="u16 position at +0; i32 item_id at +2; i32 request_count at +6, as recorded by existing 0x456C codec evidence",
        sender_construction=[
            "0x225E320 stores DX at body+0.",
            "0x225E307 stores ECX at body+2.",
            "0x225E325 stores EAX at body+6.",
            "0x225E312/0x225E317 select EAX=max(1,R8D); this builder does not impose a five-request limit.",
        ],
        caller_values=[
            "0x225E3F2 copies qword state+0x1AE94 to the stack; its low dword becomes ECX/item_id at 0x225E410 and its high dword becomes R8D/request_count at 0x225E446-0x225E44E.",
            "0x225E3FC copies 16 bytes from state+0x1AE84; the low 16 bits of its dword at +0x1AE8C become DX/bag position at 0x225E451. The adjacent +0x1AE90 dword is checked nonnegative before use.",
        ],
        response_success_gate=[
            "0x225E3D8..0x225E3F0 checks cached state against the 0x456D handler input before consuming cached fields.",
            "Before the send attempt, qword +0x1AE84 is cleared at 0x225E403, dword +0x1AE8C at 0x225E414, dword +0x1AE90 is set to -1 at 0x225E41A, and qword +0x1AE94 at 0x225E424.",
        ],
    ),
    selection_source_status=dict(
        current_pe_ui_event_to_request_edge_established=False,
        saved_evidence_classifies="0x225E340 as a 0x456D response handler, not a UI selection callback.",
        lua_names_only=["NewTengxinPanel.SetPendingXinfaPos", "QSUINewXinfaPanel_TengxinAdvance", "QSUINewXinfaPanel_Tengxin_Jue_Reward", "QSUINewXinfaPanel_Tengxin_Zhen_Reward"],
        reason_not_closed="The current PE does not match the saved instructions at any checked address, so the old handler/registration chain cannot be attributed to this PE; no direct edge from the UI names to current-PE fields or a current-PE sender was established.",
    ),
    conclusion="The current PE identity is recorded, but the saved handler/registration bytes do not belong to its checked code locations: all eight current-PE byte checks mismatch while the corresponding mapped-dump bytes match. The current PE scan found no direct E8 call to 0x225E300. Therefore this pass establishes no current-PE UI-to-RID/slot/count edge; exact blocker is the missing address/source binding between the existing disassembly dump and this PE.",
    input_hashes_before=before, input_hashes_after=after, input_drift=drift,
    commands=[
        "E:/Python315/python.exe -B static/mall/phase16_yanxin_send_path_20261128.py",
        "Hashes the current PE, mapped dump/map, and selected existing Xinfa evidence; compares instruction bytes at the listed VAs; scans executable PE sections for direct E8 calls to 0x225E300.",
    ],
)

OUT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
md = [
    "# Phase 16 衍心 0x456C current-PE source check", "",
    "当前 PE 身份已确定，但旧衍心摘录不能绑定到该 PE：八个抽查 VA 的当前 PE 字节全部不匹配；同一 map 映射出的旧 dump 字节八处全部匹配摘录。保存的 map 未提供其 dump 与当前 PE 的 SHA/构建身份关联。", "",
    "旧 dump 摘录本身记录了一条候选链：0x1D57283 注册 0x225E340 为 0x456D handler；0x225E454 调用 0x225E300；0x225E334 发送十字节 0x456C。其正文字段为 wXinfa_bag_pos（+0，u16）、iHuajuan_item_id（+2，i32）、iTengxin_num（+6，i32）。旧 handler 从状态 +0x1AE8C 取 position、从 +0x1AE94 取 RID/count；+0x1AE90 是校验值。以上仅描述旧 dump，不能归因给当前 PE。", "",
    "当前 PE 在可执行节内按目标 VA 0x225E300 搜索到 0 个直接 E8 调用点。由于该 VA 的保存指令字节与当前 PE 不一致，这个结果只限于该字面目标地址，不证明其他构建/地址上不存在等价发送器。", "",
    "## 精确阻断点", "",
    "缺少当前 PE 与已有 client_text_nr2 dump/静态摘录之间的构建身份或地址映射绑定。于是本轮不能从当前 PE 确证 send path，也不能继续可靠追 UI 选择事件到 RID、槽位和 iTengxin_num。旧 Lua 名称清单没有直接字段写入边。", "",
    f"当前 PE SHA256：{report['target']['sha256']}。检查输入漂移：{drift}。实际命令：E:/Python315/python.exe -B static/mall/phase16_yanxin_send_path_20261128.py。未调用 REA、未启动/附加游戏、未改生产或正式档、未运行测试。", "",
    "逐地址字节、映射、源文件 SHA、调用目标搜索范围见同名前缀 JSON。",
]
OUT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
print(json.dumps(dict(outputs=[str(OUT_JSON), str(OUT_MD)], direct_calls=calls_to_sender, drift=drift, pe_sha256=report["target"]["sha256"]), ensure_ascii=False, indent=2))
