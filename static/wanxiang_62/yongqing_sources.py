"""从原始表和 SFC 精确提取山门永清；不读取玩家或运行中的进程。"""
import hashlib
import json
import mmap
from pathlib import Path
import struct
import xml.etree.ElementTree as ET

from compression import zstd


CORE = Path(__file__).resolve().parents[2]
TABLE = CORE.parent / 'server_build/out/tablebin_decomp.bin'
CACHE = CORE.parents[1] / 'Cache/otherbin.sfc'
OUTPUT = Path(__file__).with_name('yongqing_scene.json')


def xml(source):
    return ET.fromstring(source.replace('[XlsProp]', 'XlsProp'))


def path_hash(path):
    value = 0x1712e27f4d2960db
    for byte in path.upper().encode('ascii'):
        value = (value * 0x43 + byte) & ((1 << 64) - 1)
    return value


def table_row(table, tag, attribute, identity, *, entry=None):
    needle = f'{attribute}="{identity}"'.encode()
    position = table.find(needle)
    while position >= 0:
        start = table.rfind(b'<', 0, position)
        if table[start:start + len(tag) + 2] == f'<{tag} '.encode():
            head = table.find(b'>', position)
            end = head + 1 if table[head - 1:head] == b'/' else table.find(f'</{tag}>'.encode(), head) + len(tag) + 3
            source = table[start:end].decode('utf8')
            node = xml(source)
            if entry is not None and node.get('iEntryID') != str(entry):
                position = table.find(needle, position + len(needle))
                continue
            return dict(offset=start, xml=source, attributes=node.attrib,
                        sha256=hashlib.sha256(table[start:end]).hexdigest(),
                        children=[dict(tag=c.tag, attributes=c.attrib) for c in node.iter() if c is not node])
        position = table.find(needle, position + len(needle))
    raise ValueError(f'原表缺少 {tag} {attribute}={identity}')


def main():
    resources = {}
    with CACHE.open('rb') as archive:
        magic, version, count = struct.unpack('<III', archive.read(12))
        assert (magic, version) == (0x1a434653, 4)
        index = dict(struct.iter_unpack('<QI', archive.read(count * 12)))
        for name in ('DesignerStats.xml', 'MonsterPointConfig.xml'):
            original = 'Data\\Server\\level_026wx\\planes_521729\\' + name
            key = path_hash(original)
            offset = index[key]
            archive.seek(offset)
            size, = struct.unpack('<I', archive.read(4))
            raw = zstd.decompress(archive.read(size))
            resources[name] = dict(path=original, key=str(key), frame=offset + 4,
                                   xml=raw.decode('utf8'), sha256=hashlib.sha256(raw).hexdigest())
        archive.seek(300502786)
        size, = struct.unpack('<I', archive.read(4))
        raw = zstd.decompress(archive.read(size))
        assert raw == (CORE / 'static/wanxiang_61/PublicAreaCfg.xml').read_bytes()
        resources['PublicAreaCfg.xml'] = dict(frame=300502790, xml=raw.decode('utf8'),
                                            sha256=hashlib.sha256(raw).hexdigest())
    points = [p.attrib for p in xml(resources['MonsterPointConfig.xml']['xml']).iter('PointCfg') if p.get('TypeId')]
    entry, = [p.attrib for p in xml(resources['PublicAreaCfg.xml']['xml']).iter() if p.get('InstanceID') == '300042']
    with TABLE.open('rb') as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as table:
        resources['plane'] = table_row(table, 'm_Planes', 'dwPlaneId', 521729)
        resources['transfer'] = table_row(table, 'm_Items', 'TransferId', 521729)
        resources['event'] = table_row(table, 'm_Items', 'EventID', 18757)
        resources['quest'] = table_row(table, 'mQuests', 'dwQuestID', 9202)
        resources['local_quest_alias'] = dict(id=17207, original_table_quest_found=table.find(b'dwQuestID="17207"') >= 0)
        npcs = {p['TypeId']: table_row(table, 'mNpcProperty', 'dwNpcID', p['TypeId']) for p in points}
        menus = [table_row(table, 'm_NPCFunctionVector', 'iId', identity, entry=10140454)
                 for identity in (1014045400, 1014045401, 1014045402)]
    assert resources['plane']['attributes']['dwMapId'] == '521729'
    assert resources['plane']['attributes']['dwRegionId'] == entry['AreaID'] == '80037'
    friendly = [p for p in points if int(p['InstanceID']) not in range(8, 19)]
    scene_npcs = dict(npcs=[dict(instance_id=int(p['InstanceID']), template_id=int(p['TypeId']),
                                position={k:int(p['Pos' + k.upper()]) for k in ('x', 'y', 'z')},
                                layer=int(p['AlignedLayer']), direction=int(p['Direction']), fixed_height=True)
                            for p in friendly],
                      definitions={p['TypeId']:dict(id=int(p['TypeId']), name=npcs[p['TypeId']]['attributes']['szName'],
                                                   level=int(npcs[p['TypeId']]['attributes']['nLevel']),
                                                   avatar_id=int(npcs[p['TypeId']]['attributes']['iAvatarID']),
                                                   type=1, selectable=1) for p in friendly})
    combat = [dict(slot=int(p['InstanceID']), template=int(p['TypeId']),
                   **{k:int(p['Pos' + k.upper()]) for k in ('x', 'y', 'z')},
                   layer=int(p['AlignedLayer']), direction=int(p['Direction']))
              for p in points if int(p['InstanceID']) in range(8, 19)]
    assert [p['slot'] for p in combat] == list(range(8, 19))
    stage = dict(name='拒敌破阵', chapter=900000+int(resources['quest']['attributes']['dwGroupID']), map_id=10097, children=[],
                 targets=[dict(index=0, kind='QRT_COMPLETE_EVENT', target=18757, second=0, instance=300042)],
                 scene_map=521729, scene_done=2048,
                 entry_region=dict(x=int(entry['PosX']), y=int(entry['PosY']), z=int(entry['PosZ']),
                                   layer=int(entry['AlignedLayer']), shape=entry['AreaType'], radius=int(entry['LRange'])),
                 scene_npcs=scene_npcs, tracks={}, battle_waves=[])
    common = CORE / 'static/dungeons/event_chain/common_logic/Common_88247415.lua'
    result = dict(quest=17207, parent=9202, event=18757, map=521729,
                  source=dict(table=TABLE.as_posix(), cache=CACHE.as_posix(),
                              common=common.relative_to(CORE).as_posix(),
                              common_sha256=hashlib.sha256(common.read_bytes()).hexdigest()),
                  resources=resources, npcs=npcs, menus=menus, stage=stage, combat=combat,
                  scheduling=dict(checkpoints='0..2047为原11名辽军的本地击败掩码；2047询问孔清瑟，2048原末级菜单完成。',
                                  callbacks='Common_88247415.lua仅有六个环境/特效回调，无定时对白；对话完整保留原静态菜单。',
                                  combat='HP、阵营、等级和坐标来自原资源；没有为未声明FightingAI的辽军编造技能或自动死亡。',
                                  alias='17207为本地续接子阶段；原表9202仅要求完成18757，不宣称原表存在17207。'))
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(json.dumps(dict(scene_map=stage['scene_map'], scene_done=stage['scene_done'],
                          entry_region=stage['entry_region'], enemies=len(combat)), ensure_ascii=False))


if __name__ == '__main__':
    main()
