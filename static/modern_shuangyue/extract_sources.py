"""只读取已定位的原表行与SFC帧，重建双月逢燕的来源记录。"""
import hashlib
import json
import mmap
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET

from compression import zstd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TABLE = ROOT.parent / "server_build/out/tablebin_decomp.bin"
CACHE = ROOT.parents[1] / "Cache/otherbin.sfc"
COMMON = ROOT.parents[1] / "SFC/Common.sfc"


def parse(raw):
    return ET.fromstring(raw.replace("[XlsProp]", "XlsProp"))


def row(source, start):
    assert start >= 0, "原表行未定位"
    end = source.find(b">", start) + 1
    tag = re.match(rb"<([A-Za-z0-9_]+)", source[start:end])[1]
    if source[end-2:end] != b"/>":
        end = source.find(b"</"+tag+b">", end) + len(tag) + 3
    raw = source[start:end]
    node = parse(raw.decode("utf8"))
    return dict(offset=start, length=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                xml=raw.decode("utf8"), attributes=node.attrib,
                children=[dict(tag=c.tag, attributes=c.attrib) for c in node.iter() if c is not node])


def path_hash(path):
    value = 0x1712e27f4d2960db
    for byte in path.upper().encode("ascii"):
        value = (value*0x43+byte) & ((1 << 64)-1)
    return value


def frame(archive, offset, path=None):
    archive.seek(offset)
    size, = struct.unpack("<I", archive.read(4))
    raw = zstd.decompress(archive.read(size))
    return dict(archive_offset=offset, frame=offset+4, compressed_length=size, length=len(raw),
                sha256=hashlib.sha256(raw).hexdigest(), xml=raw.decode("utf8"), original_path=path)


def main():
    resources = {}
    with CACHE.open("rb") as archive:
        magic, version, count = struct.unpack("<III", archive.read(12))
        assert (magic, version) == (0x1a434653, 4)
        index = dict(struct.iter_unpack("<QI", archive.read(count*12)))
        for name in ("DesignerStats", "MonsterPointConfig", "AreaCfg", "SeqPathPoint"):
            original = chr(92).join(("Data", "Server", "level_005BS", "planes_515314", name+".xml"))
            resources[name] = frame(archive, index[path_hash(original)], original)
            (HERE/(name+".xml")).write_bytes(resources[name]["xml"].encode("utf8"))
    with COMMON.open("rb") as archive:
        resources["Common"] = frame(archive, 68082533)
    raw_common = (ROOT/"static/dungeons/event_chain/common_logic/Common_68082537.lua").read_bytes()
    assert resources["Common"]["xml"].encode("utf8") == raw_common
    (HERE/"Common_68082537.lua").write_bytes(raw_common)
    with TABLE.open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as source:
        for name, offset in (("quest", 2503041428), ("event", 4360076),
                             ("plane", 1014247250), ("transfer", 92207068), ("npc", 43726506)):
            resources[name] = row(source, offset)
        # 独立定位得到18238=1512627242；此后仅查同表相邻行。
        chats = {}
        for chat in range(18238, 18247):
            offset = source.find(f'<m_vecChat iID="{chat}"'.encode(), 1512627242, 1512647242)
            chats[str(chat)] = row(source, offset)
    public_file = ROOT/"static/identity/fishing_regions/map10005_AreaCfg.xml_274597566.bin"
    public_raw = public_file.read_bytes()
    public = next(n.attrib for n in parse(public_raw.decode("utf8")).iter() if n.get("InstanceID") == "300694")
    resources["public_area"] = dict(file=public_file.relative_to(ROOT).as_posix(),
        sha256=hashlib.sha256(public_raw).hexdigest(), attributes=public)
    entries_file = ROOT/"static/npc/NpcFuncEntryTable.json"
    entries = json.loads(entries_file.read_text("utf8"))
    menus = [r for r in entries["rows"] if r["id"] == 10116292]
    result = dict(quest=27203, event=12011, map=12314, plane=515314,
        source=dict(table=TABLE.as_posix(), cache=CACHE.as_posix(), common_archive=COMMON.as_posix()),
        resources=resources, chats=chats, menus=menus,
        menu_source={k:v for k,v in entries.items() if k != "rows"},
        coverage=dict(chat_search=[1512627242,1512647242], server_transition_graph="not_recovered"))
    (HERE/"source.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", "utf8")
    print(json.dumps(dict(quest=27203, event=12011, map=12314, plane=515314,
        chats={k:v["attributes"] for k,v in chats.items()}, menus=menus), ensure_ascii=False))


if __name__ == "__main__":
    main()
