"""仅追既有字段引用的直接边；不运行目标、不重扫旧18函数或全代码。"""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import re
import sys

import capstone
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_IMM


ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
DUMP = ROOT.parents[1] / "analysis/protect/out/client_text_nr2.bin"
EXE = ROOT.parents[1] / "XVersion/WuXia_Client_dx12.exe"
PARENT = OUT / "special_offer_indep_limitplay25_consumers_20261126.json"
PARENT_LOG = PARENT.with_suffix(".log")
OLD_LOG = OUT / "special_offer_native_consumers_20261126.log"
STEM = "special_offer_direct_consumer_closure_20261126"
REPORT = OUT / (STEM + ".json")
LOG = OUT / (STEM + ".log")
BASE = 0x401000
EXPECTED_DUMP = "f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061"

# 仅为旧manifest直接未展开边及其必要被调；与旧18函数范围强制不相交。
NEW_RANGES = [
    (0x70BF50, 0x70C014, "旧字段注册0x4b0befd/0x4b0c631的直接被调"),
    (0xC8B000, 0xC8B031, "旧0xc8784e直接被调"),
    (0xC8CE70, 0xC8CEF0, "0xc8b027直接被调，按0x58元素复制"),
    (0xC52FF0, 0xC530A6, "0xc8cedf直接被调，parcel赋值；停止此赋值分支"),
    (0xC729D0, 0xC72A46, "旧0xc64750直接被调，parcel+0x40容器复制构造"),
    (0xC7FFD0, 0xC8005B, "0xc72a2e直接被调，容器首尾指针转发"),
    (0xC849F0, 0xC84A92, "0xc80044直接被调，item_group构造循环"),
    (0xC64580, 0xC64690, "0xc84a74直接被调，item_group复制构造"),
    (0xC5D420, 0xC5D496, "0xc64640直接被调，items容器复制构造"),
    (0xC7ADF0, 0xC7AE7B, "0xc5d47e直接被调，节点首尾指针转发"),
    (0xC81AF0, 0xC81B92, "0xc7ae64直接被调，node构造循环"),
    (0xC64470, 0xC64577, "0xc81b74直接被调；typed node+0x40实际读取"),
    (0x7B0A50, 0x7B0A70, "上述首尾指针转发直接依赖；叶函数"),
    (0x7BA040, 0x7BA05F, "0xc81b19/0xc81b23直接依赖，迭代指针+0x58；叶函数"),
    (0x7B9000, 0x7B9050, "0xc81b32直接依赖，指针相异比较"),
    (0x77E8D0, 0x77E8DE, "0xc81b43/0xc81b67直接依赖，返回[rcx]；叶函数"),
    (0x77E990, 0x77E99B, "0x7b9013/0x7b9022等直接依赖，返回rcx；叶函数"),
]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def parse_saved_log(data):
    rows = {}
    for number, line in enumerate(data.decode("utf-8-sig").splitlines(), 1):
        match = re.match(r"^([0-9a-fA-F]{8})\s+([0-9a-fA-F]+)\s+(\w+)\s*(.*)$", line)
        if match:
            address = int(match[1], 16)
            rows[address] = {"address": address, "bytes": match[2], "mnemonic": match[3],
                             "operands": match[4], "source_line": number, "text": line}
    return rows


def main():
    if REPORT.exists() or LOG.exists():
        raise FileExistsError("产物已存在，不覆盖")
    inputs = {p: p.read_bytes() for p in [DUMP, EXE, PARENT, PARENT_LOG, OLD_LOG, Path(__file__)]}
    if sha(inputs[DUMP]) != EXPECTED_DUMP:
        raise ValueError("历史代码身份变化")
    if sha(inputs[EXE]) != "e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063":
        raise ValueError("用于探索范围提示的磁盘PE身份变化")
    parent = json.loads(inputs[PARENT].decode("utf-8-sig"))
    if sha(inputs[PARENT_LOG]) != parent["log_sha256"]:
        raise ValueError("旧定点日志与报告不符")
    old_manifest = {int(r["entry"], 16): r for r in parent["retained_function_manifest"]}
    assert len(old_manifest) == 18
    for start, end, _ in NEW_RANGES:
        for old in old_manifest.values():
            assert end <= int(old["entry"], 16) or start >= int(old["end_exclusive"], 16)
    dump = inputs[DUMP]
    # 只验证4个具体种子函数的原字节SHA，不反汇编/重复列出18个旧函数。
    seed_checks = []
    for start in [0xC3B580, 0xC46200, 0xC64690, 0xC87800]:
        old = old_manifest[start]
        end = int(old["end_exclusive"], 16)
        actual = sha(dump[start - BASE:end - BASE])
        assert actual == old["sha256"]
        seed_checks.append({"entry": hex(start), "sha256": actual,
                            "matches_retained_manifest": True, "redisassembled": False})
    retained = parse_saved_log(inputs[PARENT_LOG])
    registration = parse_saved_log(inputs[OLD_LOG])
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    md.detail = True
    decoded = {}
    lines = [
        "528-538/group+0x78：既有引用的直接调用限定深挖",
        "只读静态；没有运行游戏、角色档、生产resolver或回归测试。",
        "历史代码SHA256=" + EXPECTED_DUMP,
        "旧18函数：复用其manifest及保存日志，本轮不重新反汇编。",
        "本日志只新增直接未展开边及必要容器/迭代调用，不作新全局扫描。",
        "",
    ]
    manifest = []
    for start, end, why in NEW_RANGES:
        raw = dump[start - BASE:end - BASE]
        ins = list(md.disasm(raw, start))
        assert ins[-1].address + ins[-1].size == end and ins[-1].mnemonic == "ret"
        decoded[start] = ins
        lo = len(lines) + 1
        lines.append(f"NEW DIRECT FUNCTION {start:#x} .. {end:#x}: {why}")
        for i in ins:
            lines.append(f"{i.address:08x} {bytes(i.bytes).hex():30} {i.mnemonic:8} {i.op_str}")
        manifest.append({"entry": hex(start), "end_exclusive": hex(end), "why": why,
                         "historical_offset": start - BASE, "bytes": len(raw), "sha256": sha(raw),
                         "instructions": len(ins), "decoded_to_ret": True,
                         "log_lines": [lo, len(lines)],
                         "direct_calls": [{"site": hex(i.address), "target": hex(i.operands[0].imm)}
                                          for i in ins if i.mnemonic == "call" and i.operands[0].type == X86_OP_IMM]})
        lines.append("")

    reused = []
    for source, rows, lo, hi, why in [
        (PARENT_LOG, retained, 0xC3B67E, 0xC3B6BA, "已存group+0x78赋值尾部"),
        (PARENT_LOG, retained, 0xC46318, 0xC46354, "已存group+0x78复制构造尾部"),
        (PARENT_LOG, retained, 0xC6473B, 0xC64760, "已存parcel+0x40直接调用种子"),
        (PARENT_LOG, retained, 0xC8783B, 0xC87858, "已存容器赋值直接调用种子"),
        (OLD_LOG, registration, 0x4B0BE9C, 0x4B0BF02, "已存node+0x40字段描述注册"),
        (OLD_LOG, registration, 0x4B0C5D0, 0x4B0C636, "已存group+0x78字段描述注册"),
    ]:
        selected = [r for a, r in sorted(rows.items()) if lo <= a < hi]
        assert selected
        for r in selected:
            raw = bytes.fromhex(r["bytes"])
            assert dump[r["address"] - BASE:r["address"] - BASE + len(raw)] == raw
        reused.append({"source": str(source), "range": [hex(lo), hex(hi)],
                       "why": why, "instructions_reused": len(selected),
                       "source_lines": [r["source_line"] for r in selected]})
        lines.append("REUSED " + why + " FROM " + str(source))
        lines.extend("OLD:" + str(r["source_line"]) + ":" + r["text"] for r in selected)
        lines.append("")

    terminals = []
    for function, read, write, offset, rows in [
        (0xC3B580, 0xC3B688, 0xC3B68B, 0x78, retained),
        (0xC46200, 0xC46322, 0xC46325, 0x78, retained),
    ]:
        end = int(old_manifest[function]["end_exclusive"], 16)
        after = [r for a, r in sorted(rows.items()) if read <= a < end]
        assert after[0]["mnemonic"] == "mov" and after[-1]["mnemonic"] == "ret"
        assert rows[write]["bytes"] == "894878"
        assert not any(r["mnemonic"] == "call" or r["mnemonic"].startswith("j") for r in after)
        terminals.append({"function": hex(function), "field_offset": hex(offset),
                          "read_site": hex(read), "store_site": hex(write),
                          "value_destination": "[destination_group+0x78]", "calls_or_branches_after_read": 0,
                          "result": "读取值被复制，后续RCX被重新装入源指针，RAX返回目标组地址。"})
    node_ins = decoded[0xC64470]
    read = next(i for i in node_ins if i.address == 0xC64527)
    store = next(i for i in node_ins if i.address == 0xC6452A)
    assert bytes(read.bytes).hex() == "8b4940" and bytes(store.bytes).hex() == "894840"
    after = [i for i in node_ins if i.address >= read.address]
    assert not any(i.mnemonic == "call" or i.mnemonic.startswith("j") for i in after)
    vt = next(i for i in node_ins if i.address == 0xC64492)
    vtable_literal = vt.address + vt.size + vt.operands[1].mem.disp
    node_raw = [bytes.fromhex(n["raw_hex"]) for pool in parent["target_data_snapshot_evidence"] for n in pool["nodes"]]
    assert len(node_raw) == 11
    assert all(int.from_bytes(raw[:8], "little") == vtable_literal for raw in node_raw)
    terminals.append({"function": "0xc64470", "field_offset": "0x40", "read_site": "0xc64527",
                      "store_site": "0xc6452a", "value_destination": "[destination_node+0x40]",
                      "calls_or_branches_after_read": 0, "vtable_literal": hex(vtable_literal),
                      "matches_target_11_node_vtables": True,
                      "result": "节点控制ID被复制；下一字段重载RCX，RAX返回目标节点地址，不返回控制ID或更新计数。"})

    findings = [
        {"id": "C01", "state": "observed_local_valueflow_closed",
         "conclusion": "group+0x78已记录两处读取的局部值流均结束于原样存储；读取之后没有call、条件跳转或25比较。没有可从这两条已读标量继续追的直接消费边。",
         "evidence": ["0xc3b688->0xc3b68b", "0xc46322->0xc46325"],
         "abi": "入参RCX=目标组、RDX=源组；入口home slot保存两指针，字段加载时ECX只是临时值，返回RAX=目标组。此前容器调用发生在该字段加载之前。"},
        {"id": "C02", "state": "observed_typed_node_copy_chain",
         "conclusion": "从旧parcel复制构造的0xc64750直接边追到节点复制构造0xc64470；其0xc64527真实读取node+0x40，0xc6452a原样写回另一节点。虚表常量0x53b7bc0与两目标池11个节点历史对象一致。",
         "chain": ["0xc64690:0xc64750 -> 0xc729d0", "0xc72a2e -> 0xc7ffd0", "0xc80044 -> 0xc849f0",
                   "0xc84a74 -> 0xc64580", "0xc64640 -> 0xc5d420", "0xc5d47e -> 0xc7adf0",
                   "0xc7ae64 -> 0xc81af0", "0xc81b74 -> 0xc64470"],
         "abi": "0xc64470的RCX=目标节点、RDX=源节点、RAX=目标节点返回；控制值只经ECX临时寄存器到目标+0x40，读取后无函数调用或分支。",
         "boundary": "这是可证明的配置复制链，不能提升为528-538计数、共享、重置或耗尽处理的执行链。"},
        {"id": "C03", "state": "observed_container_iteration_not_original_batch_contract",
         "conclusion": "0xc5d420从源容器+0/+8和目标容器+0传递begin/end/output；0x7b0a50仅包装指针，0xc81af0按指针相异循环，0x7ba040每次把迭代指针加0x58，每个元素调用节点复制构造。",
         "evidence": ["0xc5d46a..0xc5d47e", "0xc7ae4c..0xc7ae64", "0x7b0a64..0x7b0a67",
                      "0x7b9027..0x7b902f", "0x7ba04d", "0xc81b53..0xc81b74"],
         "boundary": "此循环的边界来自配置节点首尾地址；未接到LuaActorUseRandomBox或GetItemBatchUseCount，不能解释礼包批量、true、概率、round或限额中断。"},
        {"id": "C04", "state": "observed_metadata_boundary",
         "conclusion": "旧0x4b0befd/0x4b0c631交给0x70bf50的是字段描述上下文、EDX=0x40/0x78、R8D=4、R9=字段地址；被调分配0x50字节元数据并按4字节元素配置。0x70bffa的[rbx+0x40]属于新元数据，不是NpcDropItem。",
         "evidence": ["0x4b0bef0..0x4b0befd", "0x4b0c624..0x4b0c631", "0x70bf89", "0x70bfb0..0x70bfbb", "0x70bfea..0x70bffa"],
         "boundary": "0x70bfe3是元数据虚调用，0x70bad0/0x70cb30是此元数据对象的直接依赖。本轮在类型边界停止，未拿当前磁盘虚表补历史缺页，也未把元数据+0x40当作业务计数读取。"},
        {"id": "C05", "state": "observed_assignment_edge_stops_at_more_copying",
         "conclusion": "另一条旧0xc8784e边经0xc8b000、0xc8ce70到0xc52ff0；循环按0x58步长调用parcel赋值，随后仅向parcel+0x40子容器赋值转发。",
         "evidence": ["0xc8784e -> 0xc8b000", "0xc8b027 -> 0xc8ce70", "0xc8cedf -> 0xc52ff0", "0xc53097 -> 0xc5d7e0"],
         "boundary": "parcel+0x40在该类型是子容器，不是node控制ID。本轮到0xc5d7e0停止此支，不再枚举其分配器/所有赋值变体；用复制构造单支核对到typed节点即可。"},
    ]
    for row in terminals:
        lines.append("FIELD TERMINAL " + json.dumps(row, ensure_ascii=False))
    for row in findings:
        lines.append("FINDING " + json.dumps(row, ensure_ascii=False))
    report = {
        "schema": "special-offer-recorded-direct-consumer-closure-v1",
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "bounded_negative_stop_pending_original_consumer",
        "conclusion": "已沿既有引用追通配置复制到typed node+0x40；group+0x78两处局部值流也只复制。没有闭环到计数、重置、25处理分支或原Lua批量入口，按本轮授权在此停止，不改生产。",
        "parent_report": str(PARENT), "code_sha256": EXPECTED_DUMP,
        "input_manifest": [{"path": str(p), "sha256": sha(b), "bytes": len(b)} for p, b in inputs.items()],
        "tool": {"name": "offline Capstone", "version": capstone.__version__, "python": sys.version,
                 "target_executed": False, "provider_connection_retry": False},
        "new_direct_function_manifest": manifest, "selected_retained_seed_checks": seed_checks,
        "reused_saved_log_fragments": reused, "field_value_terminals": terminals, "findings": findings,
        "coverage": {"new_direct_functions": len(manifest), "new_retained_instructions": sum(r["instructions"] for r in manifest),
                     "old_18_functions_redisassembled": 0, "new_ranges_overlap_old_18": False,
                     "new_global_scans": 0, "old_3324_scan_repeated": False, "random_registration_scans": 0,
                     "source": "只使用已选历史首代码区VA映射；不拼接磁盘.rdata或假设不同快照同一版本。探索时当前PE的.pdata仅作范围提示，最终逐个从历史起点顺序解码至已记录ret；叶函数不使用前一.pdata项冒充边界。"},
        "negative_result_boundary": {
            "proved": ["两处group+0x78标量读取后只有复制", "typed node+0x40读取可沿直接复制构造边到达，值也只复制", "该构造循环处理配置节点指针区间"],
            "not_proved": ["全客户端/原服务器没有其他消费者", "所有间接调用/赋值分支均已覆盖", "528-538任何限额或共享规则", "25的原执行含义", "原礼包批量或失败原子性"],
            "minimum_missing": ["同版本读取node+0x40后进入计数/共享键/重置/耗尽处理的原执行consumer", "同版本group+0x78值25的执行分支或分发表目标", "LuaActorUseRandomBox原注册封装及批量执行调用"],
            "stop_decision": "当前已记录数据引用在限定直接边内闭合为配置复制；其余边停在元数据/容器赋值。没有新业务执行种子，不扩大扫描。"},
        "production_modified_paths": [], "role_files_accessed": [], "runtime_tests_run": 0,
        "actual_modified_paths": [str(Path(__file__)), str(REPORT), str(LOG)],
        "existing_files_modified": [],
    }
    checks = [{"path": str(p), "sha256": sha(p.read_bytes()), "unchanged": sha(p.read_bytes()) == sha(b)}
              for p, b in inputs.items()]
    assert all(r["unchanged"] for r in checks)
    report["input_hashes_verified_after_analysis"] = checks
    report["verification"] = {"input_identities_unchanged": len(checks), "new_ranges_end_in_ret": len(manifest),
                              "node_vtable_matches": 11, "field_tails_without_calls_or_branches": 3,
                              "retained_seed_hash_matches": len(seed_checks)}
    with LOG.open("x", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    report["log_sha256"] = sha(LOG.read_bytes())
    with REPORT.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(json.dumps({"status": report["status"], "coverage": report["coverage"],
                      "verification": report["verification"], "report": str(REPORT), "log": str(LOG)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
