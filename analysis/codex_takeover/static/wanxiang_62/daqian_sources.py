"""只读提取9203原表、18758位面布点及大千画境过场源证据。"""
from compression import zstd
import hashlib
import json
import mmap
from pathlib import Path
import re
import struct
import sys
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT/'static/dungeons'))
from build_all_map_asset_bindings import original_path_hash

TABLE = Path('D:/天涯明月刀/analysis/server_build/out/tablebin_decomp.bin')
CACHE = Path('D:/天涯明月刀/Cache/otherbin.sfc')
COMMON = Path('D:/天涯明月刀/SFC/Common.sfc')
CINEMATIC_ACTION_FRAMES = (232112913,237034330,250369771,250371572,250374463,250378757,
                           250379099,306892471,85302332,85302946,85303853,85304558)


def cinematic_actions(archive):
    actions = []
    marker = bytes((17,))+b'EffectEditingData'
    for position in CINEMATIC_ACTION_FRAMES:
        archive.seek(position-4)
        size, = struct.unpack('<I',archive.read(4))
        raw = zstd.decompress(archive.read(size))
        assert raw.startswith(marker+marker)
        header = 2*len(marker)
        fields,seconds = struct.unpack_from('<Hf',raw,header)
        assert fields == 7
        name = re.search(rb'wx_dqhj[0-9a-z_]*',raw)[0].decode()
        actions.append(dict(frame=position,archive_offset=position-4,compressed_length=size,
                            length=len(raw),sha256=hashlib.sha256(raw).hexdigest(),name=name,
                            duration_offset=header+2,duration=seconds,header=raw[:header+6].hex()))
    return actions


def row(source, start):
    end = source.find(b'>', start)+1
    tag = re.match(rb'<([\w]+)', source[start:end])[1]
    if source[end-2:end] != b'/>':
        end = source.find(b'</'+tag+b'>', end)+len(tag)+3
    raw = source[start:end]
    parsed = ET.fromstring(raw.decode('utf8').replace('[XlsProp]', 'XlsProp'))
    return dict(offset=start, length=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                xml=raw.decode('utf8'), attributes=parsed.attrib,
                children=[dict(tag=c.tag, attributes=c.attrib) for c in parsed.iter() if c is not parsed])


def frame(archive, position, path=None):
    archive.seek(position)
    size, = struct.unpack('<I', archive.read(4))
    raw = zstd.decompress(archive.read(size))
    result = dict(frame=position+4, archive_offset=position, compressed_length=size,
                  length=len(raw), sha256=hashlib.sha256(raw).hexdigest(), xml=raw.decode('utf8'))
    if path:
        result.update(original_path=path, path_hash=f'{original_path_hash(path):016x}')
    return result


def main():
    result = dict(table=str(TABLE), cache=str(CACHE), common_archive=str(COMMON), resources={}, npcs={}, menus=[], yells={})
    with TABLE.open('rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as source:
        patterns = dict(plane=rb'<m_Planes dwPlaneId="521730"', transfer=rb'<m_Items TransferId="521730"',
                        event=rb'<m_Items EventID="18758"', parent_quest=rb'<mQuests dwQuestID="9203"')
        for name, pattern in patterns.items():
            match = re.search(pattern, source)
            result['resources'][name] = row(source, match.start())
        for tid in range(10140456, 10140460):
            match = re.search(fr'<mNpcProperty dwNpcID="{tid}"'.encode(), source)
            result['npcs'][str(tid)] = row(source, match.start())
        for match in re.finditer(rb'<m_NPCFunctionVector iId="101404(?:56|57|58|59)\d*"', source):
            result['menus'].append(row(source, match.start()))
        for chat in range(37124, 37135):
            match = re.search(fr'<m_vecChat iID="{chat}"'.encode(), source)
            result['yells'][str(chat)] = row(source, match.start())
    with CACHE.open('rb') as f:
        magic, version, count = struct.unpack('<III', f.read(12))
        assert (magic, version) == (0x1a434653, 4)
        index = dict(struct.iter_unpack('<QI', f.read(count*12)))
        for name in ('DesignerStats', 'MonsterPointConfig', 'AreaCfg', 'SeqPathPoint'):
            path = '\\'.join(('Data', 'Server', 'level_026wx', 'planes_521730', name+'.xml'))
            result['resources'][name] = frame(f, index[original_path_hash(path)], path)
        result['resources']['public_AreaCfg'] = frame(f, 300502786)
        result['cinematic_actions'] = cinematic_actions(f)
    cinematic = []
    with COMMON.open('rb') as f:
        magic, version, count = struct.unpack('<III', f.read(12))
        assert (magic, version) == (0x1a434653, 4)
        offsets = sorted(set(offset for _, offset in struct.iter_unpack('<QI', f.read(count*12))))
        for offset in offsets:
            f.seek(offset)
            size, = struct.unpack('<I', f.read(4))
            blob = f.read(size)
            if not blob.startswith(b'\x28\xb5\x2f\xfd'):
                continue
            raw = zstd.decompress(blob)
            if b'CinematicEvent_Workspace_WX_DQHJ' in raw:
                filename = f'daqian_common_{offset+4}.lua'
                (HERE/filename).write_bytes(raw)
                cinematic.append(dict(frame=offset+4, source=filename, length=len(raw),
                                      sha256=hashlib.sha256(raw).hexdigest()))
    result['cinematic_sources'] = cinematic
    path = HERE/'daqian_sources.json'
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), 'utf8')
    print('source', path)
    print('cinematic', cinematic)
    print('yells', [r['attributes'] for r in result['yells'].values()])
    print('menus', [r['attributes'] for r in result['menus'] if 'iEntryID' in r['attributes']])


if __name__ == '__main__':
    main()
