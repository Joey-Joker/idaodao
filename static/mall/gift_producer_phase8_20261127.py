from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import struct


ROOT = Path("D:/天涯明月刀")
OUT = Path(__file__).with_suffix(".json")
NAME = "ItemGiftDropReward"
CASE = "analysis/server_build/case/"
INVENTORY = "analysis/server_build/docs/INVENTORY.md"
SOURCES = [
    CASE + "MANIFEST.json",
    CASE + "RESOURCE_INDEX.md",
    CASE + "_hashes_partial.json",
    INVENTORY,
    "analysis/codex_takeover/static/mall/house_authority_phase7_20261127.json",
]
# 只使用case明确列名的模块及其INVENTORY中的确定路径，不递归发现文件。
TARGETS = [
    ("XVersion/WuXia_Client_dx12.exe", "original_pe", "client_dx12", CASE + "_hashes_partial.json:client_dx12"),
    ("WuXia_Client_x64.exe", "original_pe", "client_x64", CASE + "_hashes_partial.json:client_x64"),
    ("XVersion/WuXia_Client_dx12Base.dll", "original_pe", None, INVENTORY + ":42,107"),
    ("WuXia_Client_x64Base.dll", "original_pe", None, INVENTORY + ":29"),
    ("XVersion/ProtocalHandler.dll", "original_pe", "protocalhandler", CASE + "_hashes_partial.json:protocalhandler"),
    ("DLL_X64/ProtocalHandler.dll", "original_pe", None, INVENTORY + ":118"),
    ("ProtocalHandler.dll", "original_pe", None, INVENTORY + ":31,120"),
    ("TCLS/Tenio/ProtocalHandler.dll", "original_pe", None, INVENTORY + ":39,119"),
    ("XVersion/AntiCheatExpert/ACE-Base64.dll", "original_pe", "ace_base64", CASE + "_hashes_partial.json:ace_base64"),
    ("analysis/protect/out/client_text_nr2.bin", "historical_decrypted_text", None, INVENTORY + ":197"),
    ("analysis/unpack/dumps/base_dll/base_dll_all.bin", "historical_module_memory_image", None, INVENTORY + ":198"),
    ("analysis/static/ls/out/img.bin", "historical_static_image", None, INVENTORY + ":200"),
]


def main():
    baseline = json.loads((ROOT / (CASE + "_hashes_partial.json")).read_text(encoding="utf-8-sig"))
    patterns = {encoding: NAME.encode(encoding) for encoding in ("ascii", "utf-16-le", "utf-16-be")}
    modules = []
    for rel, kind, baseline_key, reference in TARGETS:
        path = ROOT / rel
        row = {"path": path.as_posix(), "kind": kind, "case_reference": reference}
        if not path.is_file():
            row["status"] = "not_present_at_case_path_not_scanned"
            modules.append(row)
            continue
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        row.update(status="scanned", bytes=len(data), sha256=digest)
        if baseline_key is not None:
            expected = baseline[baseline_key]
            row["case_identity"] = {
                "key": baseline_key,
                "expected_bytes": expected["size"],
                "expected_sha256": expected["sha256"],
                "matches": len(data) == expected["size"] and digest == expected["sha256"],
            }
        else:
            row["case_identity"] = {
                "matches": None,
                "reason": "case只给出路径/历史大小，未给出该文件基线哈希；本次实测身份不证明同版本。",
            }
        if kind == "original_pe":
            assert data[:2] == b"MZ", rel
            pe = struct.unpack_from("<I", data, 0x3C)[0]
            assert data[pe:pe + 4] == b"PE\0\0", rel
            machine, section_count, stamp = struct.unpack_from("<HHI", data, pe + 4)
            row["pe"] = {"machine": hex(machine), "section_count": section_count, "coff_timestamp": stamp}
        results = {}
        for encoding, needle in patterns.items():
            hits = []
            pos = data.find(needle)
            while pos != -1:
                hits.append({
                    "file_offset": pos,
                    "file_offset_hex": hex(pos),
                    "context_start": max(0, pos - 16),
                    "context_hex": data[max(0, pos - 16):pos + len(needle) + 16].hex(),
                })
                pos = data.find(needle, pos + 1)
            results[encoding] = {"hit_count": len(hits), "hits": hits}
        row["exact_name_search"] = results
        modules.append(row)

    scanned = [m for m in modules if m["status"] == "scanned"]
    hits = sum(r["hit_count"] for m in scanned for r in m["exact_name_search"].values())
    fingerprints = []
    for rel in SOURCES:
        payload = (ROOT / rel).read_bytes()
        fingerprints.append({"path": (ROOT / rel).as_posix(), "bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest()})
    report = {
        "schema": "gift-producer-original-name-check/phase8",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "一次有界、区分大小写的完整原始字节子串搜索；不要求NUL边界，UTF16搜索不限制奇偶对齐。",
        "symbol": NAME,
        "patterns": {k: v.hex() for k, v in patterns.items()},
        "generator": {"path": Path(__file__).as_posix(), "sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()},
        "source_fingerprints": fingerprints,
        "summary": {
            "listed_paths": len(TARGETS),
            "scanned_files": len(scanned),
            "original_pe_files": sum(m["kind"] == "original_pe" for m in scanned),
            "historical_image_files": sum(m["kind"] != "original_pe" for m in scanned),
            "scanned_bytes_including_overlapping_snapshots": sum(m["bytes"] for m in scanned),
            "encoding_file_checks": len(scanned) * len(patterns),
            "exact_name_hits": hits,
            "case_hash_matches": sum(m["case_identity"]["matches"] is True for m in scanned),
            "case_hash_mismatches": sum(m["case_identity"]["matches"] is False for m in scanned),
        },
        "modules": modules,
        "registration_xref": {"status": "name_hit_requires_follow_up" if hits else "not_started_no_name_hit", "registration_address": None, "c_wrapper_address": None},
        "conclusion": "存在名字命中，须单独追注册与直接封装，不能仅凭名字认定生产者。" if hits else "这些确定身份的已读字节中未出现该名字；未建立ItemGiftDropReward注册映射或C封装，按本轮边界停止。",
        "limits": [
            "原PE只搜索本次磁盘字节，未解密受保护页；历史镜像单列，未声称与当前原EXE逐字节同源。",
            "无名字不能推出整个服务端没有该函数、没有1010/type3生产者，或该调用只发请求。",
            "未读ext_srv、VFS索引/载荷、Common/UI；未查lookup/0x24782d0，未重复8项闭合取证。",
        ],
        "historical_server_lead": {
            "source": SOURCES[-1], "finding": "P7-F4",
            "fact": "既有报告登记data_bas_0.vfs内7个跨服帮战/押镖场景Lua；不是本轮新取得的ItemGiftDropReward注册或实现。",
            "action_this_batch": "仅复用报告；原文ext_srv由Anscombe读取、VFS索引由父侧读取，本轮均未打开。",
        },
        "remaining_direct_gap": "仍缺同版本原Lua到ItemGiftDropReward的注册映射及对应C封装/1010原type3计数生产函数；现有配置、请求和同步消费者不足以恢复递增、重置与提交语义。",
        "next_discriminating_evidence": "等待父侧VFS索引或Anscombe提供带出处的直接名字/注册/调用命中，再仅追该命中的直接执行边；无新锚点不继续扫描。",
        "execution": {"native_or_game_execution": False, "transaction_tests": False, "production_files_changed": False, "prior_tests_rerun": False},
    }
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"report": OUT.as_posix(), "summary": report["summary"], "hit_modules": [m["path"] for m in scanned if any(r["hit_count"] for r in m["exact_name_search"].values())]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
