from pathlib import Path
import hashlib
import json
import mmap
import re
import struct
import sys
from compression import zstd

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]
ROOT = CORE.parents[1]
sys.path.insert(0, str(CORE / "static/dungeons"))
from extract_single_longshoushan import xml
from build_all_map_asset_bindings import original_path_hash

OUT = HERE / "partner_promotion_event_sources_20261126"
SOURCE = ROOT / "analysis/server_build/out/tablebin_decomp.bin"
TABLES = (
    "Data.Table.TransferTable_91935823.xml",
    "Data.Table.Plane.PlaneTable.PlaneTable_XZ_1014433383.xml",
    "Data.Table.Instance.InstanceCondCheck_XH_1421418036.xml",
    "Data.Table.Instance.InstanceCondCheck_YH_1421432190.xml",
    "event_chain/EventConfigTable_3942475.xml",
    "event_chain/EventRewardCfgTable_92395530.xml",
    "event_chain/EventRewardElemTable_393175.xml",
    "event_chain/GenericSceneMapCfg_1824049530.xml",
    "event_chain/GenericSceneMapCfg_2322693467.xml",
)
PARTNERS = ((7, "曲无忆", 14063), (8, "笑道人", 14064),
            (1, "离玉堂", 14065), (4, "韩莹莹", 14066),
            (5, "蓝铮", 14067), (2, "苏小白", 14068))
LUA_FRAMES = (60972220, 97903964, 97916870, 97935668, 97945721, 97959731)


def main():
    OUT.mkdir(exist_ok=True)
    sources = []
    trees = []
    with SOURCE.open("rb") as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as data:
        for name in TABLES:
            path = CORE / "static/dungeons" / name
            raw = path.read_bytes()
            offset = int(path.stem.rsplit("_", 1)[1])
            if data[offset:offset + len(raw)] != raw:
                raise ValueError(f"Original table source bytes changed: {name}")
            sources.append(dict(path=str(path), offset=offset, length=len(raw),
                                sha256=hashlib.sha256(raw).hexdigest()))
            trees.append(xml(raw))
        exact_script_needles = [dict(map_id=mid, offset=data.find(
            f'<m_vecMapScripts m_dwMapId="{mid}"'.encode())) for mid in range(517173, 517179)]
    transfer, plane, cond_xh, cond_yh, events, rewards, elements, generic_a, generic_b = trees
    rows = []
    for partner_id, name, event_id in PARTNERS:
        map_id = event_id + 503110
        def one(tree, tag, key, value):
            matches = [n for n in tree.iter(tag) if n.get(key) == str(value)]
            if len(matches) != 1:
                raise ValueError(f"Expected exactly one {tag}.{key}={value}: {len(matches)}")
            return matches[0]
        p = one(plane, "m_Planes", "dwPlaneId", map_id)
        t = one(transfer, "m_Items", "TransferId", map_id)
        event = one(events, "m_Items", "EventID", event_id)
        for generic in (generic_a, generic_b):
            links = [n.findtext("logic_id") for n in generic.iter("generic_sc_map")
                     if n.findtext("map_id") == str(map_id)]
            if links != [str(event_id)]:
                raise ValueError(f"Independent generic scene link differs: {map_id}")
        if p.get("dwMapId") != str(map_id) or t.get("MapId") != str(map_id) or event.get("MapID") != str(map_id):
            raise ValueError(f"Event/plane/transfer map differs: {map_id}")
        check_id = p.attrib["dwEnterCheckIndex"]
        checks = [n for tree in (cond_xh, cond_yh) for n in tree.iter("m_Items") if n.get("ID") == check_id]
        if len(checks) != 1:
            raise ValueError(f"Original entry check missing/duplicated: {check_id}")
        reward = one(rewards, "m_Items", "iId", event_id)
        reward_ids = [n.attrib["v"] for n in reward.iter("iRewardElemIdArray") if "v" in n.attrib]
        expected_ids = [s for s in reward.attrib["iRewardElemId"].split(";") if s]
        if reward_ids != expected_ids:
            raise ValueError(f"Original event reward vector differs: {event_id}")
        reward_elements = [dict(one(elements, "m_Items", "iId", rid).attrib) for rid in reward_ids]
        rows.append(dict(partner_id=partner_id, name=name, event_id=event_id, map_id=map_id,
                         transfer=dict(t.attrib), plane=dict(p.attrib), entry_check=dict(checks[0].attrib),
                         event=dict(event.attrib), reward=dict(reward.attrib), reward_elements=reward_elements))
    package = ROOT / "Cache/otherbin.sfc"
    candidates = []
    attempts = []
    roots = sorted(p.name for p in (ROOT / "Cache/data/world").iterdir()
                   if p.is_dir() and p.name.lower().startswith("level_"))
    with package.open("rb") as handle:
        magic, version, count = struct.unpack("<III", handle.read(12))
        if (magic, version) != (0x1a434653, 4):
            raise ValueError("Original package header differs")
        raw_index = handle.read(count * 12)
        if len(raw_index) != count * 12:
            raise ValueError("Original package index truncated")
        index = dict(struct.iter_unpack("<QI", raw_index))
        for row in rows:
            for root in roots:
                path = f'Data\\Server\\{root}\\planes_{row["map_id"]}\\DesignerStats.xml'
                key = original_path_hash(path)
                offset = index.get(key)
                attempts.append(dict(map_id=row["map_id"], path=path, path_hash=f"{key:016x}", offset=offset))
                if offset is None:
                    continue
                handle.seek(offset)
                size = struct.unpack("<I", handle.read(4))[0]
                if not 0 < size <= 16 * 1024 * 1024:
                    raise ValueError("Original candidate compressed size outside decoder bound")
                compressed = handle.read(size)
                if len(compressed) != size:
                    raise ValueError("Original candidate compressed bytes truncated")
                raw = zstd.ZstdDecompressor().decompress(compressed, max_length=128 * 1024 * 1024)
                parsed = xml(raw)
                if parsed.tag != "DesignerStats":
                    raise ValueError("Exact package path candidate is not DesignerStats")
                name = f'designer_{row["map_id"]}_{offset}.xml'
                (OUT / name).write_bytes(raw)
                candidates.append(dict(map_id=row["map_id"], path=path, path_hash=f"{key:016x}",
                                       archive_offset=offset, compressed_bytes=size,
                                       compressed_sha256=hashlib.sha256(compressed).hexdigest(),
                                       bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(), file=name,
                                       points=[dict(n.attrib) for n in parsed.iter("DesignerItem")],
                                       status="exact_package_path_candidate_not_runtime_MapConfig_binding"))
    lua_root = CORE / "static/dungeons/event_chain/common_logic"
    lua_index = json.loads((lua_root / "index.json").read_text(encoding="utf-8"))
    indexed = {r["frame"]: r for r in lua_index["lua_sources"]
               if r["frame"] in LUA_FRAMES and Path(r["archive"]).name.lower() == "common.sfc"}
    scripts = []
    with (ROOT / "SFC/Common.sfc").open("rb") as handle:
        for frame in LUA_FRAMES:
            reference = indexed[frame]
            path = lua_root / reference["file"]
            local = path.read_bytes()
            handle.seek(frame - 4)
            size = struct.unpack("<I", handle.read(4))[0]
            if not 0 < size <= 16 * 1024 * 1024:
                raise ValueError("Original Lua compressed size outside decoder bound")
            compressed = handle.read(size)
            if len(compressed) != size:
                raise ValueError("Original Lua compressed bytes truncated")
            raw = zstd.ZstdDecompressor().decompress(compressed, max_length=128 * 1024 * 1024)
            digest = hashlib.sha256(raw).hexdigest()
            if raw != local or digest != reference["sha256"] or len(raw) != reference["bytes"]:
                raise ValueError(f"Original event Lua differs from retained extraction: {frame}")
            event_ids = re.findall(rb'DEventInstance\("INSTANCE\.(\d+)"\)', raw)
            if len(event_ids) != 1 or int(event_ids[0]) not in range(14063, 14069):
                raise ValueError(f"Original Lua event identity differs: {frame}")
            event_id = int(event_ids[0])
            if re.findall(rb"^__eventId\s*=\s*(\d+)", raw, re.M) != event_ids:
                raise ValueError(f"Original Lua event IDs disagree: {frame}")
            definitions = re.findall(rb"^ClientFuncTable\.(\w+) = function\(", raw, re.M)
            registrations = re.findall(rb"^\s*\[(\d+)\] = ClientFuncTable\.(\w+)", raw, re.M)
            if len(definitions) != len(set(definitions)) or set(definitions) != {name for _, name in registrations}:
                raise ValueError(f"Original event callback definition/registration differs: {frame}")
            if len(registrations) != len({key for key, _ in registrations}):
                raise ValueError(f"Original event callback ID duplicated: {frame}")
            statements = []
            for match in re.finditer(rb"^\s*(?:__self:|qs\.)([A-Za-z_]\w*)\([^\r\n]*", raw, re.M):
                statements.append(dict(offset=match.start(), line=raw.count(b"\n", 0, match.start()) + 1,
                                       method=match[1].decode("ascii"), literal=match[0].strip().decode("utf-8")))
            scripts.append(dict(event_id=event_id, path=str(path), archive="SFC/Common.sfc", frame=frame,
                                bytes=len(raw), sha256=digest, compressed_bytes=size,
                                compressed_sha256=hashlib.sha256(compressed).hexdigest(),
                                callbacks=[dict(id=int(key), name=name.decode("ascii")) for key, name in registrations],
                                panel_statements=[r for r in statements if r["method"] == "RegEventPanel"],
                                reward_statements=[r for r in statements if r["method"] == "AddRewardID"],
                                statements=statements))
    if {r["event_id"] for r in scripts} != set(range(14063, 14069)):
        raise ValueError("Original Lua scripts do not cover all six event IDs")
    result = dict(schema="original-partner-promotion-event-resources-20261126",
                  source=dict(path=str(SOURCE), bytes=SOURCE.stat().st_size), tables=sources, rows=rows,
                  exact_map_script_needle_search=exact_script_needles,
                  archive_index=dict(path=str(package), bytes=package.stat().st_size, entries=count,
                                     index_bytes=len(raw_index), sha256=hashlib.sha256(raw_index).hexdigest()),
                  designer_path_attempts=attempts, designer_candidates=candidates, client_event_scripts=scripts, limits=[
                      "Original entry metadata does not prove event completion or network requests.",
                      "Plane normal-map field and package path existence do not replace runtime MapConfig bindings.",
                      "Original event reward items are distinct from the third promotion quest reward; no extra book source is inferred.",
                      "Exact map-script needle misses do not prove absence of differently structured/compressed scene logic.",
                      "Client event panels and callback registrations do not establish server stage scheduling or completion gates.",
                      "No game/service/GM/Ghidra started, and no production source or save changed."])
    target = OUT / "evidence.json"
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(dict(tables_verified=len(sources), partners=len(rows),
                          exact_designer_candidates=len(candidates), path_attempts=len(attempts),
                          designer_points=sum(len(r["points"]) for r in candidates),
                          client_scripts=len(scripts), callbacks=sum(len(r["callbacks"]) for r in scripts),
                          panels=sum(len(r["panel_statements"]) for r in scripts),
                          evidence=str(target)), ensure_ascii=False))


if __name__ == "__main__":
    main()
