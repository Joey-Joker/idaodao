"""特惠礼包定点静态续查；只读原输入，不启动游戏或修改生产。"""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import struct
import sys

import capstone
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_IMM


ROOT = Path(__file__).resolve().parents[2]
GAME = ROOT.parents[1]
OUT = Path(__file__).resolve().parent
STEM = "special_offer_indep_limitplay25_consumers_20261126"
REPORT = OUT / (STEM + ".json")
LOG = OUT / (STEM + ".log")
DUMP = GAME / "analysis/protect/out/client_text_nr2.bin"
EXE = GAME / "XVersion/WuXia_Client_dx12.exe"
MAP = GAME / "analysis/protect/out/client_text_nr2.map.json"
BASE = 0x401000
RESOURCE = ROOT / "static/gifts/npc401_resources_20261112"
EXPECTED = {
    DUMP: "f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061",
    EXE: "e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063",
    MAP: "b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638",
    RESOURCE / "NpcDropTableClient_Retail_rows.json": "e98448250de5a5c0d88446aa57678c65a316c835d015514f45f16603360b5a13",
    RESOURCE / "decode_npc_drop_client.py": "95a8752360ac92e0f198ebecff356af70cdd075112596a33eac95d4dbb06aa5c",
    ROOT / "static/mall/original_resource_audit_20261111.json": "96a9e2296379bc2b0431f796479382e6cfa81643719ce198598b3f368cf94622",
}
# 仅沿旧报告的已定位边继续；不进行全.text、字符串、注册表或位移扫描。
RANGES = [
    (0x8A1210, 0x8A122D, "旧0x233708a调用的组向量索引器；无.pdata项的叶函数"),
    (0xC3B580, 0xC3B6BA, "旧0x4b093fc调用：匹配组的赋值"),
    (0xC43000, 0xC43085, "旧0x4b09414调用：插入新组"),
    (0xC46200, 0xC46354, "0xc4306a及0xc609a5调用：组复制构造"),
    (0x2C58B80, 0x2C58F1B, "旧holder+0x970候选：此前未保存完整指令的枚举路径"),
    (0xC42EB0, 0xC42F20, "0xc3b65f调用：组+0x48子容器赋值"),
    (0xC60790, 0xC607C7, "0xc42f11直接调用"),
    (0xC7ED60, 0xC7EF3D, "0xc607bd直接调用：0x58元素容器赋值"),
    (0xC82FE0, 0xC8302B, "0xc7eea1/0xc7ef12直接调用"),
    (0xC87800, 0xC87858, "0xc83021直接调用；停在0xc8784e下一层边"),
    (0xC5DAF0, 0xC5DB66, "0xc462f8调用：组+0x48子容器复制构造"),
    (0xC7B810, 0xC7B89B, "0xc5db4e/0xc7ef2a直接调用"),
    (0xC81F30, 0xC81FD2, "0xc7b884直接调用：子容器元素构造循环"),
    (0xC64690, 0xC64760, "0xc81fb4直接调用：parcel复制构造"),
    (0xC60910, 0xC60A4E, "0xc4307b调用：扩容后仍转组复制构造"),
    (0x791600, 0x791643, "0xc3b598调用：基对象+8/+0x10/+0x18复制；无.pdata叶函数"),
    (0x784110, 0x784172, "0xc46221/0xc646b1调用：基对象复制构造"),
    (0x7A0790, 0x7A07E3, "0x2c58cac候选实际上位于空表失败分支，实参为输出及本地向量"),
]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    if REPORT.exists() or LOG.exists():
        raise FileExistsError("专项产物已存在，不覆盖")
    input_paths = list(EXPECTED) + [
        RESOURCE / "decoding_progress.json",
        OUT / "special_offer_original_rule_evidence_20261126.json",
        OUT / "special_offer_native_consumers_20261126.json",
        OUT / "special_offer_native_consumers_20261126.log",
        OUT / "special_offer_gift_paths_followup_20261126.json",
        Path(__file__),
    ]
    source = {p: p.read_bytes() for p in input_paths}
    for p, expected in EXPECTED.items():
        if sha(source[p]) != expected:
            raise ValueError("输入身份变化：" + str(p))
    manifest = [{"path": str(p), "bytes": len(b), "sha256": sha(b)} for p, b in source.items()]
    mapping = json.loads(source[MAP].decode("utf-8-sig"))
    exe = source[EXE]
    nt = struct.unpack_from("<I", exe, 0x3C)[0]
    opt = nt + 24
    stab = opt + struct.unpack_from("<H", exe, nt + 20)[0]
    sections = [struct.unpack_from("<IIII", exe, stab + 40 * i + 8)
                for i in range(struct.unpack_from("<H", exe, nt + 6)[0])]

    def disk_offset(address):
        return next(f + address - 0x400000 - r for s, r, n, f in sections
                    if r <= address - 0x400000 < r + n)

    md = Cs(CS_ARCH_X86, CS_MODE_64)
    md.detail = True
    dump = source[DUMP]
    decoded = {}
    lines = [
        "特惠礼包528-538 / typed limitplay25：定点静态续查",
        "静态结果，不是本轮原游戏执行记录。没有运行游戏或原服务器。",
        "历史代码SHA256=" + sha(dump),
        "当前磁盘PE SHA256=" + sha(exe),
        "Capstone=" + capstone.__version__,
        "不扫random注册；不重跑旧3324条schema校验、全.text位移扫描或消费组测试。",
        "地址为历史转储VA；当前PE仅用于定位参考和差异对比，不作同版指令/数据补齐。",
        "",
    ]
    function_manifest = []
    for start, end, reason in RANGES:
        raw = dump[start - BASE:end - BASE]
        ins = list(md.disasm(raw, start))
        if not ins or ins[-1].address + ins[-1].size != end or ins[-1].mnemonic != "ret":
            raise ValueError("定点边界未完整解码：" + hex(start))
        decoded[start] = ins
        first_line = len(lines) + 1
        lines.append(f"FUNCTION {start:#x} .. {end:#x}: {reason}")
        for i in ins:
            lines.append(f"{i.address:08x} {bytes(i.bytes).hex():30} {i.mnemonic:8} {i.op_str}")
        lines.append("")
        dstart = disk_offset(start)
        disk = exe[dstart:dstart + len(raw)]
        function_manifest.append({
            "entry": hex(start), "end_exclusive": hex(end), "why_selected": reason,
            "historical_offset": start - BASE, "bytes": len(raw), "sha256": sha(raw),
            "instructions": len(ins), "full_range_decoded": True,
            "direct_calls": [{"site": hex(i.address), "target": hex(i.operands[0].imm)}
                             for i in ins if i.mnemonic == "call" and i.operands[0].type == X86_OP_IMM],
            "log_lines": [first_line, len(lines) - 1],
            "disk_comparison": {"file_offset": dstart, "sha256": sha(disk),
                                "same_bytes": raw == disk},
        })

    old_log = source[OUT / "special_offer_native_consumers_20261126.log"].decode("utf-8-sig").splitlines()
    # 复用已保存指令文本，不重新解码旧完整函数。
    old_windows = []
    for lo, hi, role in [
        (10922, 10948, "组向量取元素及group+0x48；0x2336d40旧片段"),
        (10485, 10499, "0x4b09370旧合并调用点；精确地址以保存行文本为准"),
        (12060, 12096, "0x29c6da0旧路径：节点type/money/count读取"),
        (12227, 12239, "上述旧循环的边界由容器长度控制"),
        (12527, 12541, "0x336be80旧路径：group+0x48，不是group+0x78"),
        (12564, 12591, "上述旧节点money_type=23查询；不是528-538控制查表"),
    ]:
        old_windows.append({"source": "special_offer_native_consumers_20261126.log",
                            "line_range": [lo, hi], "role": role})
        lines.append(f"REUSED OLD LOG lines {lo}..{hi}: {role}")
        lines.extend(f"OLD:{i + 1}:{old_log[i]}" for i in range(lo - 1, hi))
        lines.append("")

    audit_path = ROOT / "static/mall/original_resource_audit_20261111.json"
    audit = json.loads(source[audit_path].decode("utf-8-sig"))
    rows = json.loads(source[RESOURCE / "NpcDropTableClient_Retail_rows.json"].decode("utf-8-sig"))
    pools = {r["m_nId"]: r for r in rows if r["m_nId"] in (30324, 30325)}
    snapshots = {r["id"]: r for r in audit["npc_drop_client"]["matches"] if r["id"] in pools}
    snapshot_evidence = []
    ctrl_ids = []
    for pool_id, pool in pools.items():
        snap = snapshots[pool_id]
        raw = bytes.fromhex(snap["raw_hex"])
        record = {"pool": pool_id, "snapshot_group_raw_hex": raw.hex(),
                  "snapshot_group_raw_sha256": sha(raw),
                  "vtable_pointer": hex(struct.unpack_from("<Q", raw)[0]),
                  "limitplay_bytes": raw[0x78:0x7c].hex(),
                  "limitplay_signed_i32": struct.unpack_from("<i", raw, 0x78)[0],
                  "decoded_limitplay": pool["is_limitplay"], "nodes": []}
        assert record["limitplay_signed_i32"] == pool["is_limitplay"] == 25
        for pi, parcel in enumerate(pool["m_vecNpcDropParcels"]):
            for gi, group in enumerate(parcel["m_vecNpcDropItemGroups"]):
                for ni, item in enumerate(group["m_vecNpcDropItems"]):
                    if item["m_nIndepDropCtrlId"] not in range(528, 539):
                        continue
                    node = bytes.fromhex(snap["parcels"][pi]["item_groups"][gi]["items"][ni]["raw_hex"])
                    cid = struct.unpack_from("<i", node, 0x40)[0]
                    assert cid == item["m_nIndepDropCtrlId"]
                    assert struct.unpack_from("<i", node, 0x28)[0] == item["m_nItemId"]
                    ctrl_ids.append(cid)
                    record["nodes"].append({"indices": [pi, gi, ni], "control_id": cid,
                                            "item_id": item["m_nItemId"],
                                            "raw_field_40_hex": node[0x40:0x44].hex(),
                                            "raw_hex": node.hex(), "raw_sha256": sha(node)})
        snapshot_evidence.append(record)
        lines.append("TARGET DATA " + json.dumps(record, ensure_ascii=False))
    assert sorted(ctrl_ids) == list(range(528, 539))

    # 将复制构造的虚表常量与已存原对象指针核对；不读取或拼接未捕获的虚表内容。
    ctor = next(i for i in decoded[0xC46200] if i.address == 0xC4622C)
    vtable_literal = ctor.address + ctor.size + ctor.operands[1].mem.disp
    assert all(r["vtable_pointer"] == hex(vtable_literal) for r in snapshot_evidence)
    findings = [
        {"id": "T01", "state": "observed", "question": "typed limitplay25读取",
         "conclusion": "0x4b09370旧合并路径的匹配组走0xc3b580，不匹配组走0xc43000后调用0xc46200；两条路径均把group+0x78按4字节原样复制。",
         "sites": ["0x4b093fc", "0xc3b688", "0xc3b68b", "0x4b09414", "0xc4306a", "0xc46322", "0xc46325"],
         "typed_basis": "0xc4622c的虚表常量0x53b7ee8与30324/30325历史原对象一致；相邻字段+0x20..+0x44/+0x48/+0x60/+0x7c/+0x7d与已确认schema吻合。",
         "boundary": "这是实际的typed字段读取/写入，不再仅是名称反射；但该值本地直接存储、未与25比较，不证明掉落执行、限额读取或周期重置。嵌套容器复制不据此认定为游戏执行。"},
        {"id": "T02", "state": "observed", "question": "表+0x78与组+0x78",
         "conclusion": "0x233708a使用的0x8a1210实际返回[vector]+uint32(index)*0x80；旧调用处基址先是NpcDropTable+0x78，返回值才是NpcDropGroup。",
         "sites": ["0x2337071", "0x233708a", "0x8a121d", "0x8a1229", "0x233708f", "0x2337096", "0x23370b2"],
         "boundary": "0x8a1210无覆盖它的.pdata项，不能把前一项0x8a11d0..0x8a1209误作该调用目标；本报告直接从精确call目标顺序解码至ret。旧函数指令仅复用保存日志。"},
        {"id": "T03", "state": "observed", "question": "尚未判型的holder+0x970候选",
         "conclusion": "0x2c58b80从GameObjRes+0x970取表，在表+0x78容器按group+0x20查ID；随后沿group+0x48首parcel、parcel+0x40的item_groups、item_group+0x40的items遍历，节点步长0x58。",
         "sites": ["0x2c58c92", "0x2c58c99", "0x2c58cd7", "0x2c58cf6", "0x2c58cfb", "0x2c58d19", "0x2c58d2a", "0x2c58d54", "0x2c58e88"],
         "boundary": "0x2c58cac的0x7a0790位于表为空的失败分支，实参RCX为r15输出，RDX为本地向量，不是NpcDropTable查表接口。该路径不读取typed group+0x78或node+0x40。"},
        {"id": "T04", "state": "observed_with_unresolved_multiplier", "question": "批量候选排除",
         "conclusion": "0x2c58b80的type=0分支收集node+0x28物品ID；type=2分支按node+0x2c的1或10把node+0x30累加到输出，末尾再乘本地[rbp-0x50]。该乘数在0x2c58cd1从另一对象+0x20取得。",
         "sites": ["0x2c58cd1", "0x2c58cd4", "0x2c58d90", "0x2c58da9", "0x2c58e62", "0x2c58e67", "0x2c58e6f", "0x2c58e7d", "0x2c58ebb", "0x2c58ecb"],
         "boundary": "没有LuaActorUseRandomBox/GetItemBatchUseCount注册或调用关系，不能把该乘数解释为礼包批量次数，也不能据此解释true、round、概率、限额耗尽和回滚。这里只观察到输出收集/算术，不称其为原抽奖消费者。"},
        {"id": "T05", "state": "observed", "question": "同源目标数据",
         "conclusion": "只核对30324/30325两池：历史原对象group+0x78的19000000与解码int32值25一致；11个目标节点+0x40分别为528-538并与解码奖励模板相符。",
         "boundary": "旧资源审计的客户端EXE SHA与本轮磁盘PE一致，复制构造虚表字面量与历史对象一致；这些是版本相容证据，不是同次完整代码/数据抓取的证明。表数据没有周期、共享键或重置算法。"},
    ]
    pending = [
        {"id": "controls_528_538", "status": "pending_original_behavior_consumer_not_recovered",
         "stopped_at": "目标节点+0x40值已恢复；新增枚举路径0x2c58d90..0x2c58e88只使用type/item/money/count，未把该字段传到控制查表/计数接口。没有定位原独立控制执行函数。",
         "missing": ["528-538对应原独立控制记录及其真实表/类型身份", "控制ID到计数所有者/共享主键的代码", "限额单位、周期锚点/清零路径、耗尽处理及提交时点"],
         "minimum_acquisition": "同版本实际读取NpcDropItem+0x40的原执行函数及直接查表/计数/重置调用；配置仅需528-538的11行及直接依赖。不能用已证实无这些ID的169行GiftDropControlCfgTable替代。"},
        {"id": "typed_limitplay25", "status": "pending_behavior_branch_not_recovered",
         "stopped_at": "typed读取已缩小至0xc3b688/0xc46322，但均原样复制；没有25分支、分发表项、计数读取或重置调用。",
         "missing": ["原执行消费者对group+0x78的分支/分发", "值25对应的直接配置/处理器", "该处理器与528-538/组概率/round的执行关系"],
         "minimum_acquisition": "包含NpcDropGroup实际执行的同版本模块/分析库，提供typed +0x78读取到比较或分发表目标及直接处理函数。仅复制函数/名称反射/同值池名单不足。"},
        {"id": "special_batch", "status": "pending_original_entry_contract_not_recovered",
         "stopped_at": "0x2c58ebf/0x2c58ecb只是未接通原Lua入口的乘法；两父模板的原脚本调用字面量仍是唯一已恢复调用契约。",
         "missing": ["同版本LuaActorUseRandomBox的原名称到C封装映射", "第二实参true和第三实参batch读取", "实际循环/概率/round/中途耗尽/固定奖励失败的分支"],
         "minimum_acquisition": "取得注册LuaActorUseRandomBox的同版本原模块、该封装及只服务30324/30325的直接抽取/计数调用。优先提供这些函数和关联数据；不需全服务器或再扫random注册。"},
    ]
    report = {
        "schema": "special-offer-indep-limitplay25-targeted-consumers-v1",
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "pending_original_execution_contract_not_recovered",
        "conclusion": "新增typed复制读取和一个确切表枚举消费者证据；未恢复528-538计数/重置或25执行分支，原批量接口仍未接通。不能确立原契约与当前实现错配，生产不改。",
        "read_only_target_analysis": True, "game_executed": False, "production_modified_paths": [],
        "input_manifest": manifest,
        "tool": {"name": "Capstone offline", "version": capstone.__version__, "python": sys.version,
                 "rea_provider_retried": False,
                 "provider_note": "复用旧provider fetch failed边界；本轮直接解析已有历史字节，不安装/修复/绕过provider。"},
        "mapping": {"map_document": mapping, "code_va_base": hex(BASE),
                    "code_source": str(DUMP), "disk_data_spliced_into_snapshot": False,
                    "qualification": "仅从历史首代码区读取上述18个预定短函数；当前PE只比较同VA字节。叶函数按精确目标解码至ret。不得把磁盘.rdata/虚表补入历史对象或声明同次快照。"},
        "retained_function_manifest": function_manifest,
        "reused_old_log_windows": old_windows,
        "target_data_snapshot_evidence": snapshot_evidence,
        "typed_copy_vtable_literal": hex(vtable_literal),
        "findings": findings, "pending_evidence": pending,
        "decision": {"original_behavior_contract_established": False,
                     "current_behavior_mismatch_reproduced": False,
                     "production_change_justified": False,
                     "purchase_guard_change": False,
                     "reason": "缺的是原执行消费者，不把字段值、复制、客户端奖励枚举或未接通入口的乘法升格为限额/重置/批量规则。"},
        "search_boundary": {
            "selection": "只沿旧0x4b09370合并调用、0x233708a索引调用、0x2c58c99 holder候选和必要直接复制辅助函数。复制链不再泛化追所有模板/分配器。",
            "new_retained_function_count": len(function_manifest),
            "new_retained_instruction_count": sum(r["instructions"] for r in function_manifest),
            "old_full_function_redisassembly": False, "random_registration_scan": False,
            "old_3324_instruction_scan_repeated": False, "full_text_offset_scan": False,
            "all_pool_reference_rescan": False,
            "not_claimed": ["全客户端不存在原执行消费者", "复制链所有子调用均已穷尽", "25的枚举含义", "按日/周/角色/账号/服务器的共享规则", "输入资源与代码来自同一次完整抓取"],
        },
        "verification_this_pass": {"kind": "static_identity_and_targeted_byte_checks",
                                   "runtime_tests_run": 0, "previous_passed_groups_rerun": False,
                                   "full_decodes_end_in_ret": len(function_manifest),
                                   "target_pool_count": len(snapshot_evidence),
                                   "raw_limitplay25_matches": 2, "raw_control_id_matches": len(ctrl_ids)},
        "actual_modified_paths": [str(Path(__file__)), str(REPORT), str(LOG)],
        "existing_files_modified": [],
    }
    lines.append("PENDING " + json.dumps(pending, ensure_ascii=False))
    lines.append("VERIFICATION " + json.dumps(report["verification_this_pass"], ensure_ascii=False))
    checks = [{"path": str(p), "sha256": sha(p.read_bytes()), "unchanged": sha(p.read_bytes()) == sha(b)}
              for p, b in source.items()]
    if not all(r["unchanged"] for r in checks):
        raise RuntimeError("输入在分析中变化，停止发布报告")
    report["input_hashes_verified_after_analysis"] = checks
    with LOG.open("x", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    report["log_sha256"] = sha(LOG.read_bytes())
    with REPORT.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(json.dumps({"status": report["status"], "functions": len(function_manifest),
                      "retained_instructions": report["search_boundary"]["new_retained_instruction_count"],
                      "raw_control_matches": len(ctrl_ids), "inputs_unchanged": True,
                      "report": str(REPORT), "log": str(LOG)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
