#!/usr/bin/env python3
"""Bounded read-only path-hash probe of original villa-template SFC resources."""
import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

ROOT = Path(r"D:\天涯明月刀")
WORK_REL = Path("analysis/codex_takeover")
SEED = 0x1712E27F4D2960DB
ARCHIVES = {
    "TableBin.sfc": ("SFC/TableBin.sfc", 11011, "73ca232accb38b7e6e9f6315e62572e3480043d60d13cbb48a3ac40c1b646c21"),
    "Common.sfc": ("SFC/Common.sfc", 19189, "05c8787c3bc4b816b7be57a3a45026fd5d564ca090052656bdddeb0e88c6850f"),
    "UI.sfc": ("SFC/UI.sfc", 6669, "653d8072093554ee059a19912a3844e64e90f16fb7259bd87bdbc3f30af26d27"),
}
EVIDENCE_NAMES = [
    "villa_default_template_list_contract_20261128.json",
    "villa_entry_template_contract_20261128.json",
    "villa_template_apply_sender_contract_20261126.json",
    "villa_template_application_followup_20261126.json",
    "villa_template_book_original_assets_20261119.json",
]
STEMS = ["VillaTemplateTable", "VillaTemplateLayoutTable", "VillaTemplateEntityTable", "VillaTemplateObjectTable", "VillaTemplateDetailTable", "VillaTemplateFurnitureTable", "VillaTemplateDataTable"]
CANDIDATES = {
    "Data/Table/BuildingEntity/VillaTemplateDescTable.xml",
    "Cache/Data/Table/BuildingEntity/VillaTemplateDescTable.bin",
}
for stem in STEMS:
    CANDIDATES.update({f"Data/Table/BuildingEntity/{stem}.xml", f"Cache/Data/Table/BuildingEntity/{stem}.bin", f"Data/Table/Villa/{stem}.xml", f"Cache/Data/Table/Villa/{stem}.bin"})
CANDIDATES.update({
    "Data/Script/Logic/GamePlay/VillaMainConfig.lua",
    "Data/Script/Logic/GamePlay/Villa/VillaTemplate.lua",
    "Data/Script/Logic/GamePlay/Villa/VillaTemplateConfig.lua",
    "Data/Script/Logic/GamePlay/Villa/VillaTemplateData.lua",
    "Data/Script/Logic/GamePlay/Villa/VillaTemplateLayout.lua",
    "Data/Script/Logic/GamePlay/Villa/TemplateConfig.lua",
    "Data/Script/Logic/GamePlay/Villa/TemplateLayout.lua",
    "Data/UI/VillaTemplatePanel.swf", "Data/UI/VillaSchemePanel.swf", "Data/UI/VillaBluePrintTemplatePanel.swf",
    "Imagesets/UI/Villa/template/template_SuShi_1.png", "Imagesets/UI/Villa/template/template_HuiPai.png",
    "Imagesets/UI/Villa/template/template_GongTing.png", "Imagesets/UI/Villa/template/template_TianYuan.png",
})
CANDIDATES = sorted(CANDIDATES)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def file_digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def sfc_path_hash(name):
    value = SEED
    for byte in name.replace("/", "\\").upper().encode("ascii"):
        value = (value * 67 + byte) & 0xffffffffffffffff
    return value


def probe(root, name, relative, expected_count, expected_index_sha):
    path = root / relative
    with path.open("rb") as stream:
        header = stream.read(12)
        if len(header) != 12 or header[:4] != b"SFC\x1a":
            raise ValueError(f"invalid SFC header: {path}")
        version, count = struct.unpack_from("<II", header, 4)
        if version != 4 or count != expected_count:
            raise ValueError(f"unexpected SFC identity: {path}, version={version}, count={count}")
        raw_index = stream.read(count * 12)
        index_sha = digest(raw_index)
        if len(raw_index) != count * 12 or index_sha != expected_index_sha:
            raise ValueError(f"SFC index identity mismatch: {path}, sha256={index_sha}")
        index = {}
        for ordinal, (key, offset) in enumerate(struct.iter_unpack("<QI", raw_index)):
            index.setdefault(key, []).append((ordinal, offset))
        hits = []
        for candidate in CANDIDATES:
            key = sfc_path_hash(candidate)
            for ordinal, offset in index.get(key, []):
                stream.seek(offset)
                prefix = stream.read(4)
                if len(prefix) != 4:
                    raise ValueError(f"truncated entry length at {path}:{offset}")
                packed_size = struct.unpack("<I", prefix)[0]
                packed = stream.read(packed_size)
                if len(packed) != packed_size:
                    raise ValueError(f"truncated entry at {path}:{offset}")
                row = {"candidate_path": candidate, "path_hash": f"0x{key:016x}", "index_ordinal_zero_based": ordinal, "entry_offset": offset, "compressed_bytes": packed_size, "compressed_sha256": digest(packed)}
                if candidate.endswith((".xml", ".bin", ".lua", ".swf", ".png")) and packed_size <= 8 * 1024 * 1024:
                    from compression import zstd
                    decoded = zstd.ZstdDecompressor().decompress(packed, max_length=32 * 1024 * 1024)
                    row.update(decoded_bytes=len(decoded), decoded_sha256=digest(decoded), decoded_prefix_hex=decoded[:16].hex())
                row["identity_note"] = "SFC records only the path hash; a candidate-name match is not collision-proof by itself."
                hits.append(row)
    unique_hits = {hit["candidate_path"] for hit in hits}
    return {"archive": name, "archive_size_bytes": path.stat().st_size, "version": version, "index_count": count, "index_sha256": index_sha, "candidate_path_count": len(CANDIDATES), "candidate_hash_hits": hits, "candidate_hash_miss_count": len(CANDIDATES) - len(unique_hits)}


def build(root, script_path):
    work = root / WORK_REL
    mall = work / "static/mall"
    sys.path.insert(0, str(work))
    default = json.loads((mall / EVIDENCE_NAMES[0]).read_text(encoding="utf-8"))
    entry = json.loads((mall / EVIDENCE_NAMES[1]).read_text(encoding="utf-8"))
    desc = default["original_descriptor"]
    increment = entry["template_layout_source_increment"]
    target_ids = [1, 5, 6, 7]
    rows = [item for item in desc["rows"] if item["row"]["Id"] in target_ids]
    if len(rows) != 4:
        raise ValueError("existing extracted descriptor evidence is missing a requested template ID")
    archive_results = [probe(root, name, *spec) for name, spec in ARCHIVES.items()]
    table_result = next(item for item in archive_results if item["archive"] == "TableBin.sfc")
    observed = {hit["candidate_path"]: hit for hit in table_result["candidate_hash_hits"]}
    descriptor_sources = []
    for meta in (desc["xml"], desc["cache_bin"]):
        row = observed.get(meta["member_path"])
        if row is None:
            raise ValueError(f"descriptor source path hash missing: {meta['member_path']}")
        expected = {"path_hash": meta["path_hash"], "entry_offset": meta["entry_offset"], "compressed_bytes": meta["compressed_bytes"], "compressed_sha256": meta["compressed_sha256"], "decoded_bytes": meta["decoded_bytes"], "decoded_sha256": meta["decoded_sha256"]}
        for key in ("path_hash", "entry_offset", "compressed_bytes", "compressed_sha256"):
            if row[key] != expected[key]:
                raise ValueError(f"descriptor source mismatch: {meta['member_path']} {key}")
        if row.get("decoded_bytes") != expected["decoded_bytes"] or row.get("decoded_sha256") != expected["decoded_sha256"]:
            raise ValueError(f"descriptor decompression mismatch: {meta['member_path']}")
        descriptor_sources.append({"archive": meta["archive"], "member_path": meta["member_path"], **expected})
    evidence_ids = []
    for name in EVIDENCE_NAMES:
        path = mall / name
        evidence_ids.append({"path": f"static/mall/{name}", "bytes": path.stat().st_size, "sha256": file_digest(path)})
    previous = {
        "report": EVIDENCE_NAMES[1], "target_template_ids": increment["target_template_ids"],
        "actual_layouts_acquired": increment["actual_layouts_acquired"],
        "candidate_paths_tested_per_archive": increment["sfc_index_format"]["bounded_candidate_count"],
        "candidate_hits": [{"archive": a["archive"], "paths": [h["path_candidate"] for h in a["hits"]]} for a in increment["archive_candidate_matches"]],
        "source_assessment": increment["source_assessment"],
    }
    return {
        "schema": "villa-default-template-layout-bounded-probe-v1", "as_of_date": "2026-12-01",
        "scope": {"target_template_ids": target_ids, "question": "Whether original local SFC resources recover entity IDs, parent references, XYZ (including Z), and rotation for default villa templates 1/5/6/7.", "read_only": True, "game_started": False, "official_service_accessed": False, "character_data_modified": False, "whole_archive_payload_scan_by_this_script": False, "archives": list(ARCHIVES), "candidate_path_count_per_archive": len(CANDIDATES), "candidate_path_policy": "Finite explicit table/script/known preview paths; no globbing or archive-wide payload scan."},
        "decision": {"status": "layout_not_recovered_from_bounded_local_resource_evidence", "layout_records": [], "finding": "The current SFC index and descriptor compressed/decompressed hashes verify the existing VillaTemplateDescTable extraction. That table contains display/unlock fields and preview image paths. The prior bounded 566-name probe found descriptor table/cache, related Villa scripts, and UI panels; neither report identifies an entity-placement record.", "boundary": "Bounded negative result: the index contains path hashes only; these finite candidates and the prior finite 566-name candidate set do not exclude unknown filenames or server-supplied mappings."},
        "descriptor_rows_from_existing_extraction": [{"row": item["row"], "serialized_byte_range": item["serialized_byte_range"], "row_sha256": item["sha256"]} for item in rows],
        "verified_descriptor_source_entries": descriptor_sources,
        "current_sfc_probe": {"path_hash_algorithm": "normalize / to \\, uppercase ASCII; seed 0x1712e27f4d2960db; h=(h*67+byte) mod 2^64", "candidate_paths": CANDIDATES, "archives": archive_results},
        "reused_prior_bounded_probe": previous,
        "evidence_file_identities": evidence_ids,
        "missing_input_and_next_static_path": {"missing_input": "An authoritative 1/5/6/7 entity manifest or resource path mapping entity ID to parent, XYZ and rotation; alternatively original server 7291 application mapping or the resulting 7211/7212/7213 entity snapshot.", "local_static_followup": ["Resolve the consumer/semantics of the up-to-11 728E stBase.detail_array QWORD values; current evidence does not establish them as coordinates or entity rows.", "Resolve the actual consumer/decoder of 728E stClient.stPhoto before assuming it is preview-only.", "Once an authoritative path list is known, hash-query and extract only those exact SFC entries."], "excluded_source": "analysis/server_build is a local reconstruction with placeholder data; it is not evidence of shipped original layouts."},
        "producer": {"path": str(script_path), "sha256": file_digest(script_path), "python_standard_library_plus_existing_zstd": True},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="game root containing SFC/ and analysis/codex_takeover/")
    parser.add_argument("--output", default=None, help="JSON output path; defaults beside this script, or '-' for stdout")
    args = parser.parse_args()
    script_path = Path(__file__).resolve()
    result = build(args.root.resolve(), script_path)
    encoded = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output == "-":
        sys.stdout.write(encoded)
    else:
        output = Path(args.output) if args.output else script_path.with_suffix(".json")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(encoded, encoding="utf-8", newline="\n")
        print(json.dumps({"output": str(output.resolve()), "status": result["decision"]["status"], "candidate_paths": len(CANDIDATES), "archive_index_counts": {item["archive"]: item["index_count"] for item in result["current_sfc_probe"]["archives"]}, "current_hits": {item["archive"]: [hit["candidate_path"] for hit in item["candidate_hash_hits"]] for item in result["current_sfc_probe"]["archives"]}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
