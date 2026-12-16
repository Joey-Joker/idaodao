"""提取领地雇佣守卫的费用和布点，核对24处原领地与战场。"""
from hashlib import sha256
import json
import mmap
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET


HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[2] / 'server_build/out/tablebin_decomp.bin'
OUT = HERE / 'family_manor_guards.json'
TYPES = ('E_MANOR_GUARD_A', 'E_MANOR_GUARD_B', 'E_MANOR_GUARD_C')
ATTR_FIELDS = dict(nMAX_HP=0, nINIT_HP=1, nMAX_DINGLI=4, nINIT_DINGLI=5,
                   nNEIGONG_ATK_MAX=8, nNEIGONG_ATK_MIN=9, nWAIGONG_ATK_MAX=11, nWAIGONG_ATK_MIN=12,
                   nNEIGONG_DEF=26, nWAIGONG_DEF=28)


def read_table(data, tag, offset, length):
    opening, closing = f'<{tag}>'.encode(), f'</{tag}>'.encode()
    if data[offset:offset + len(opening)] != opening:
        raise ValueError(f'找不到原表 {tag}')
    end = data.find(closing, offset, offset + length)
    if end < 0:
        raise ValueError(f'原表缺少结束标记 {tag}')
    raw = data[offset:end + len(closing)]
    xml = re.sub(rb' \[XlsProp\]="[^"]*"', b'', raw)
    return ET.fromstring(xml), dict(offset=offset, sha256=sha256(raw).hexdigest())


def read_attributes(data, npc_ids):
    offset, row_bytes = 1178642392, 310
    raw = data[offset:offset + 200 * row_bytes]
    base = {}
    for level, row in enumerate(struct.iter_unpack('<Hii75i', raw), 1):
        if row[:3] != (77, 7, level):
            raise ValueError('原守卫属性模板的等级或编号不符')
        base[level] = {name: row[3 + index] for name, index in ATTR_FIELDS.items()}
        hit, dodge = struct.unpack_from('<2f', raw, (level-1)*row_bytes + 10 + 47*4)
        base[level].update(fHitRate=hit, fDodgeRate=dodge)
    templates = {}
    for npc in sorted(npc_ids):
        start = data.find(f'<mNpcProperty dwNpcID="{npc}" '.encode(), 2200000, 2400000)
        if start < 0:
            raise ValueError(f'找不到原守卫模板 {npc}')
        end = data.find(b'>', start, start + 6000)
        if end < 0:
            raise ValueError(f'原守卫模板 {npc} 的属性不完整')
        head = data[start:end + 1]
        fields = ET.fromstring(head.rstrip(b'/>') + b'/>').attrib
        if (fields['nTmplID'], fields['nLevel'], fields['bUseServerLevel']) != ('7', '-1', '1'):
            raise ValueError(f'守卫模板 {npc} 的属性来源不符')
        templates[npc] = dict(name=fields['szName'], avatar=int(fields['iAvatarID']),
                              modifiers={name: fields[name] for name in (*ATTR_FIELDS, 'fHitRate', 'fDodgeRate')
                                         if name in fields},
                              alert=int(fields['nAlertRange']), spells=fields['astFightSpell'].split(';'),
                              source=dict(offset=start, sha256=sha256(head).hexdigest()))
    return base, templates, dict(offset=offset, sha256=sha256(raw).hexdigest())


def read_raid_commanders(data):
    npc_sources = {10124733: 2203792, 10124734: 2206454, 10124735: 2209117, 10124605: 1817744}
    base_offset = 1327016395
    raw = data[base_offset:base_offset+310]
    base_row = struct.unpack('<Hii75i', raw)
    if base_row[:3] != (77, 29, 105):
        raise ValueError('掠夺战堂主的原属性模板不符')
    base = {name: base_row[3+index] for name, index in ATTR_FIELDS.items()}
    base['fHitRate'], base['fDodgeRate'] = struct.unpack_from('<2f', raw, 10+47*4)
    templates = {}
    for npc, start in npc_sources.items():
        end = data.find(b'>', start, start+6000)
        if end < 0:
            raise ValueError(f'缺少掠夺守将 {npc} 的NPC属性')
        head = data[start:end+1]
        fields = ET.fromstring(head.rstrip(b'/>') + b'/>').attrib
        if int(fields['dwNpcID']) != npc or fields['bUseServerLevel'] != '1' or fields['nLevel'] != '-1':
            raise ValueError('掠夺守将的原模板不符')
        templates[npc] = dict(name=fields['szName'], avatar=int(fields['iAvatarID']),
                              base=int(fields['nTmplID']), alert=int(fields['nAlertRange']),
                              modifiers={name: fields[name] for name in (*ATTR_FIELDS, 'fHitRate', 'fDodgeRate')
                                         if name in fields},
                              source=dict(offset=start, sha256=sha256(head).hexdigest()))
    return dict(templates=templates, commander_base=base,
                source=dict(offset=base_offset, sha256=sha256(raw).hexdigest()))


def extract(data):
    costs, cost_source = read_table(data, 'ManorHireGuardTable', 1345050737, 12000)
    positions, position_source = read_table(data, 'ManorHirePositionTable', 1603460899, 220000)
    manors, manor_source = read_table(data, 'ManorTable', 1117563176, 400000)
    battles, battle_source = read_table(data, 'ManorBattleTable', 1427560079, 48000)
    planes, plane_source = read_table(data, 'PlaneTable', 181283078, 150000)
    original_maps = {int(node.attrib['iManorID']): int(node.attrib['iMapID'])
                     for node in manors.findall('.//m_Manor[@iMapID]')}
    original_planes = {int(node.attrib['iManorID']): int(node.attrib['iPlaneMapID'])
                       for node in battles.findall('.//m_vInfo[@iPlaneMapID]')}
    plane_maps = {int(node.attrib['dwPlaneId']): (int(node.attrib['dwMapId']), int(node.attrib['dwNormalMapId']))
                  for node in planes.findall('.//m_Planes[@dwPlaneType="E_PLANETYPE_MANOR_BATTLE"]')}
    battle_routes = {row['site']: row for row in json.loads((HERE / 'family_manor_battle_routes.json').read_bytes())}
    if original_maps.keys() != original_planes.keys() or original_maps.keys() != battle_routes.keys():
        raise ValueError('领地与战场编号不一致')
    if any(original_planes[site] != row['plane'] or plane_maps[row['plane']] != (row['map'], original_maps[site])
           for site, row in battle_routes.items()):
        raise ValueError('传送路线的战场位面或父地图与原表不符')

    levels = {level: {} for level in range(1, 11)}
    for node in costs.findall('.//m_Info[@iBdLevel]'):
        row = node.attrib
        level = int(row['iBdLevel'])
        kind = TYPES.index(row['iNpcType'])
        if kind in levels[level]:
            raise ValueError('重复的守卫雇佣档位')
        levels[level][kind] = dict(template=int(row['iNpcId']), maximum=int(row['iNpcCountMax']),
                                   silver=int(row['iActorPrice']), funds=int(row['iFamilyPrice']))
    if any(rows.keys() != {0, 1, 2} for rows in levels.values()):
        raise ValueError('守卫雇佣档位不全')

    sites = {site: dict(map=map_id, battle_map=battle_routes[site]['map'], points={})
             for site, map_id in original_maps.items()}
    for node in positions.findall('.//mManorHireGuards[@iManorID]'):
        site = sites[int(node.attrib['iManorID'])]
        kind = TYPES.index(node.attrib['iGuardType'])
        if int(node.attrib['iMapId']) != site['map'] or kind in site['points']:
            raise ValueError('无效的原守卫地图或重复兵种布点')
        rows = node.findall('.//arrHireGuardInfo[@posX]')
        points = [[float(row.attrib[key]) for key in ('posX', 'posY', 'PosZ')]
                  + [int(row.attrib['Layer']), int(row.attrib['Direction'])] for row in rows]
        if int(node[0].attrib['ArrayCount']) != len(points):
            raise ValueError('守卫布点数量与原表不符')
        site['points'][kind] = points
    if any(row['points'].keys() != {0, 1, 2} for row in sites.values()):
        raise ValueError('领地守卫兵种布点不全')
    base, templates, attr_source = read_attributes(data, {row['template'] for entries in levels.values()
                                                          for row in entries.values()})
    return dict(sources=dict(costs=cost_source, positions=position_source, manors=manor_source,
                             battles=battle_source, planes=plane_source, attributes=attr_source),
                levels=levels, sites=sites, base_attributes=base, templates=templates,
                raid=read_raid_commanders(data))


def main():
    with SOURCE.open('rb') as source, mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) as data:
        result = extract(data)
    OUT.write_bytes((json.dumps(result, separators=(',', ':'), sort_keys=True) + '\n').encode('utf-8'))
    print('据点数', len(result['sites']))
    print('档位数', sum(len(rows) for rows in result['levels'].values()))
    print('布点数', sum(len(points) for row in result['sites'].values() for points in row['points'].values()))


if __name__ == '__main__':
    main()
