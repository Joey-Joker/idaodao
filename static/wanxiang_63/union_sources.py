"""按原路径与已知 Common 帧定点提取18773，不扫描整个SFC。"""
import json
import mmap
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET

from static.wanxiang_62.daqian_sources import TABLE, CACHE, COMMON, row, frame, original_path_hash

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def main():
    result = dict(quest=17259, parent=9901, event=18773, map=521744,
                  source=dict(table=str(TABLE), cache=str(CACHE), common_archive=str(COMMON)),
                  resources={}, npcs={}, menus=[], yells={})
    with CACHE.open('rb') as archive:
        magic, version, count = struct.unpack('<III', archive.read(12))
        assert (magic, version) == (0x1a434653, 4)
        index = dict(struct.iter_unpack('<QI', archive.read(count*12)))
        for name in ('DesignerStats', 'MonsterPointConfig', 'AreaCfg', 'SeqPathPoint'):
            path = '\\'.join(('Data', 'Server', 'level_026wx', 'planes_521744', name+'.xml'))
            resource = frame(archive, index[original_path_hash(path)], path)
            result['resources'][name] = resource
            (HERE/('union_'+name+'.xml')).write_bytes(resource['xml'].encode('utf8'))
        result['resources']['public_AreaCfg'] = frame(archive, 300502786)
    with COMMON.open('rb') as archive:
        resource = frame(archive, 169777508)
        assert 'DEventInstance("INSTANCE.18773")' in resource['xml']
        common_file = HERE/'union_common_169777512.lua'
        common_file.write_bytes(resource['xml'].encode('utf8'))
        result['source']['common'] = common_file.relative_to(ROOT).as_posix()
        result['resources']['common'] = resource
    points = [n.attrib for n in ET.fromstring(result['resources']['MonsterPointConfig']['xml'].replace('[XlsProp]','XlsProp')).iter('PointCfg') if n.get('TypeId')]
    with TABLE.open('rb') as handle, mmap.mmap(handle.fileno(),0,access=mmap.ACCESS_READ) as source:
        for name, needle in dict(plane=b'<m_Planes dwPlaneId="521744"', transfer=b'<m_Items TransferId="521744"',
                                 event=b'<m_Items EventID="18773"', parent_quest=b'<mQuests dwQuestID="9901"').items():
            position = source.find(needle)
            assert position >= 0, needle
            result['resources'][name] = row(source, position)
        for tid in sorted({p['TypeId'] for p in points}):
            position = source.find(f'<mNpcProperty dwNpcID="{tid}"'.encode())
            assert position >= 0, tid
            result['npcs'][tid] = row(source, position)
            for match in re.finditer(fr'<m_NPCFunctionVector iId="{tid}\d*"'.encode(),source):
                result['menus'].append(row(source,match.start()))
        for chat in set(re.findall(r'NPCQuestYell\(param1, (\d+)\)',resource['xml'])):
            position = source.find(f'<m_vecChat iID="{chat}"'.encode())
            assert position >= 0, chat
            result['yells'][chat] = row(source,position)
    (HERE/'union_sources.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf8')
    print('plane',result['resources']['plane']['attributes'])
    print('points',len(points))
    print('menus',[r['attributes']['iId'] for r in result['menus'] if 'iEntryID' in r['attributes']])


if __name__ == '__main__':
    main()
