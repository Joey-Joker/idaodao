"""提取枭野争锋及决战的区域、传送点和首领布点。"""
from compression import zstd
from fractions import Fraction
from hashlib import sha256
import json
import mmap
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET


HERE = Path(__file__).resolve().parent
TABLES = HERE.parents[2] / 'server_build/out/tablebin_decomp.bin'
ARCHIVE = HERE.parents[3] / 'Cache/otherbin.sfc'
ALLIANCES = {'E_XIAO_YE_MENU_CATEGORY_TIANFENG': 5, 'E_XIAO_YE_MENU_CATEGORY_QINGLONG': 6}
POINT_OFFSETS = {402001: 248154370, 403001: 242502908, 405001: 112109831, 406001: 135372379,
                 407001: 142537433, 409001: 158181124, 411001: 244697808, 412001: 286643856,
                 413001: 209238108, 801001: 67169698,
                 402002: 16499796, 403002: 12152823, 405002: 209332860, 406002: 227642282,
                 407002: 235341597, 409002: 252303008, 411002: 14264080, 412002: 52897406,
                 413002: 304091667, 801002: 168309637}
ATTR_OFFSET = 1327728775  # Original template 76, row 70 in NpcAttrTmplTable.
PLANE_OFFSET = 1429857425
PRIOR_BASIC_OFFSET = 419908993
FINAL_BASIC_OFFSET = 1034925606
PRIOR_HELP_OFFSET = 1798057211
DKP_OFFSET = 1833326295
REWARD_TABLE = HERE.parent / 'mall/medal_resources/common_reward_ptt_decoded_20261112.json'


def rows(data, tag, offset, key, *, row_tag='aContainer'):
    opening, closing = f'<{tag}>'.encode(), f'</{tag}>'.encode()
    start = data.find(opening, offset, offset + 128)
    end = data.find(closing, start, start + 65536)
    if start < 0 or end < 0:
        raise ValueError(f'缺少枭野原表 {tag}')
    raw = data[start:end + len(closing)]
    pattern = fr'<{row_tag} {key}="\d+"[^<>]*/>'.encode()
    return [ET.fromstring(row).attrib for row in re.findall(pattern, raw)], dict(offset=start, sha256=sha256(raw).hexdigest())


def bosses(data, areas):
    raw = data[ATTR_OFFSET:ATTR_OFFSET + 310]
    if struct.unpack_from('<Hii', raw) != (77, 76, 70):
        raise ValueError('枭野争锋模板76的70级原属性不符')
    attr_fields = dict(nMAX_HP=0, nMAX_DINGLI=4, nNEIGONG_ATK_MAX=8, nNEIGONG_ATK_MIN=9,
                       nWAIGONG_ATK_MAX=11, nWAIGONG_ATK_MIN=12, nNEIGONG_DEF=26, nWAIGONG_DEF=28)
    base = {name: struct.unpack_from('<i', raw, 10 + index * 4)[0] for name, index in attr_fields.items()}
    plane_end = data.find(b'</PlaneTable>', PLANE_OFFSET, PLANE_OFFSET + 32000)
    if plane_end < 0:
        raise ValueError('找不到枭野争锋原位面表')
    planes = {int(row['dwPlaneId']): int(row['nSystemPlaneMaxPlayer'])
              for match in re.findall(rb'<m_Planes dwPlaneId="\d+"[^<>]*/>', data[PLANE_OFFSET:plane_end])
              for row in [ET.fromstring(match).attrib] if 'nSystemPlaneMaxPlayer' in row}
    definitions = {}
    for area in areas:
        npc, mid = int(area['boss_id']), int(area['map_id'])
        prefix = f'<mNpcProperty dwNpcID="{npc}" '.encode()
        offset = data.find(prefix, 1344756000, 1345050000)
        end = data.find(b'>', offset, offset + 8192)
        if offset < 0 or end < 0:
            raise ValueError(f'找不到枭野首领原NPC模板 {npc}')
        row = ET.fromstring(data[offset:end].rstrip(b'/') + b'/>').attrib
        if row['nTmplID'] != '76' or row['nLevel'] != '-1' or row['bUseServerLevel'] != '1':
            raise ValueError(f'枭野首领原属性模板已变化 {npc}')
        # Shared offline one-player share of the original plane's health pools.
        attrs = {name: int(value * Fraction(row.get(name, '1')) / (planes[mid] if name in ('nMAX_HP', 'nMAX_DINGLI') else 1))
                 for name, value in base.items()}
        attrs.update(dwNpcID=npc, nTmplID=0, nLevel=70, nINIT_HP=attrs['nMAX_HP'],
                     nExperience=int(row['nExperience']), dwFightingAI=int(row['dwFightingAI']),
                     iAvatarID=int(row['iAvatarID']))
        definitions[npc] = dict(name=row['szName'], camp=int(row['dwGang']), attributes=attrs, offset=offset)
    return definitions, dict(offset=ATTR_OFFSET, sha256=sha256(raw).hexdigest()), planes


def points(areas):
    results = {}
    with ARCHIVE.open('rb') as stream:
        for mid, offset in POINT_OFFSETS.items():
            regions = {int(row['boss_id']): int(row['area_id']) for row in areas if int(row['map_id']) == mid}
            stream.seek(offset)
            size, = struct.unpack('<I', stream.read(4))
            raw = zstd.decompress(stream.read(size))
            spawns = []
            for match in re.findall(rb'<PointCfg\s[^<>]*\bTypeId="2490(?:5\d{3}|60\d{3})"[^<>]*/>', raw):
                row = ET.fromstring(match).attrib
                npc = int(row['TypeId'])
                if row['AutoRespawn'] != '0':
                    raise ValueError(f'枭野首领 {npc} 的原复刷配置已变化')
                spawns.append([regions[npc], npc, *(int(row[key]) for key in
                              ('InstanceID', 'PosX', 'PosY', 'PosZ', 'AlignedLayer', 'Direction'))])
            if sorted(regions) != sorted(spawn[1] for spawn in spawns) or len({spawn[2] for spawn in spawns}) != len(spawns):
                raise ValueError(f'枭野首领原区域和布点不符 {mid}')
            results[mid] = dict(offset=offset, sha256=sha256(raw).hexdigest(), points=sorted(spawns))
    return results


def personal_rewards():
    raw = REWARD_TABLE.read_bytes()
    selected = set(range(1901001, 1901005)) | set(range(1901101, 1901106)) | {1901224}
    packages = {}
    for row in json.loads(raw):
        reward = row['m_nId']
        if reward not in selected:
            continue
        items = list(zip(row['m_nItemIdArray'], row['m_nItemNumArray'], row['m_nItemBindArray'], strict=True))
        amounts = row['m_nMoneyNumArray']
        if (not all(tid > 0 and count > 0 and bind == 1 for tid, count, bind in items)
                or row['m_nMoneyTypeArray'] != [1] or len(amounts) != 1 or amounts[0] <= 0):
            raise ValueError(f'无效枭野个人奖励 {reward}')
        packages[reward] = dict(items=items, bound_silver=amounts[0], offset=row['_offset'])
    if packages.keys() != selected:
        raise ValueError('缺少枭野个人奖励原表记录')
    return packages, dict(sha256=sha256(raw).hexdigest())


def moon_rules(data, prior, maps):
    configs = re.findall(rb'<aContainer ID="\d+"[^<>]*>', prior)
    groups = []
    for name in (b'one', b'two', b'three'):
        def value(field):
            original, = {v for row in configs for v in re.findall(rb'\b' + field + rb'="([^"]+)"', row)}
            return original

        candidates = list(map(int, value(b'bloodmoon_map_' + name).replace(b'planes_', b'').split(b';')))
        weights = list(map(int, value(b'bloodmoon_prob_' + name).split(b';')))
        count = int(value(b'bloodmoon_' + name + b'_num'))
        if not 0 < count <= len(candidates) or any(weight <= 0 for weight in weights):
            raise ValueError('枭野月食原权重或名额无效')
        groups.append(dict(count=count, maps=list(zip(candidates, weights, strict=True))))
    candidates = [mid for group in groups for mid, _ in group['maps']]
    if sorted(candidates) != sorted(maps):
        raise ValueError('枭野月食地图组不覆盖原争锋位面')
    end = data.find(b'/>', PRIOR_HELP_OFFSET, PRIOR_HELP_OFFSET + 8000)
    if end < 0:
        raise ValueError('缺少枭野月食原说明')
    raw = data[PRIOR_HELP_OFFSET:end + 2]
    threshold, = re.findall(r'血量下降到(\d+)%时', raw.decode())
    return dict(health_percent=int(threshold), groups=groups), dict(offset=PRIOR_HELP_OFFSET, sha256=sha256(raw).hexdigest())


def main():
    with TABLES.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        areas, area_source = rows(data, 'TerritoryPriorAreaTable', 1834651184, 'area_id')
        final, final_source = rows(data, 'TerritoryFinalAreaTable', 1427430209, 'area_id')
        routes, route_source = rows(data, 'TerritoryTransferTable', 1149907958, 'id')
        definitions, attributes, planes = bosses(data, areas + final)
        closing = b'</TerritoryPriorBasicTable>'
        end = data.find(closing, PRIOR_BASIC_OFFSET, PRIOR_BASIC_OFFSET + 150000)
        if end < 0:
            raise ValueError('缺少争锋基础表')
        prior_basic = data[PRIOR_BASIC_OFFSET:end + len(closing)]
        prior_gifts = {}
        for index in (1, 2):
            tids, = set(re.findall(fr'\bboss_damage_warehouse_tid_{index}="([0-9;]+)"'.encode(), prior_basic))
            rates, = set(re.findall(fr'\bboss_damage_warehouse_coeff_{index}="([0-9;]+)"'.encode(), prior_basic))
            tid, = set(map(int, tids.split(b';')))
            prior_gifts[tid] = list(map(int, rates.split(b';')))
        if any(len(rates) != 5 or min(rates) <= 0 for rates in prior_gifts.values()):
            raise ValueError('无效争锋帮派礼盒奖励')
        end = data.find(b'</TerritoryFinalBasicTable>', FINAL_BASIC_OFFSET, FINAL_BASIC_OFFSET + 65536)
        if end < 0:
            raise ValueError('缺少决战基础表')
        basic = data[FINAL_BASIC_OFFSET:end + len(b'</TerritoryFinalBasicTable>')]
        percent, = {int(value) for value in re.findall(rb'\breward_min_boss_hp_percent="(\d+)"', basic)}
        reference, = {int(value) for value in re.findall(rb'\bboss_npc_id="(\d+)"', basic)}
        if not 0 < percent <= 100 or reference not in {int(row['boss_id']) for row in final}:
            raise ValueError('无效决战榜单伤害门槛')
        final_rank_minimum = (definitions[reference]['attributes']['nMAX_HP'] * percent + 99) // 100
        moon, moon_source = moon_rules(data, prior_basic, {int(area['map_id']) for area in areas})
        dkp_rows, dkp_source = rows(data, 'FamilyDKPScoreTable', DKP_OFFSET, 'iId', row_tag='m_Info')
        dkp_by_type = {row['enumType']: row for row in dkp_rows}
        dkp = {}
        # Original enum registration 2CD60F5/2CD615F supplies the wire types.
        for battle, kind, name in ((0, 10, 'PRIOR'), (1, 11, 'FINAL')):
            row = dkp_by_type['E_FDKPST_TERRITORY_' + name]
            score = int(row['llScore'])
            if row['enumPlayType'] != 'E_FDKPPT_PVPDKP' or not 0 < score <= int(row['llScoreMax']):
                raise ValueError('无效枭野帮派DKP规则')
            dkp[battle] = [kind, score]
    paired_maps = []
    for regions in (areas, final):
        pairs = {}
        for area in regions:
            world, plane = int(area['iWorldMapId']), int(area['map_id'])
            if pairs.setdefault(world, plane) != plane:
                raise ValueError('同一枭野世界地图对应多个同阶段位面')
        paired_maps.append(pairs)
    prior_worlds, final_worlds = paired_maps
    if prior_worlds.keys() != final_worlds.keys() or len(prior_worlds) != 10:
        raise ValueError('枭野争锋与决战的世界地图无法一一对应')
    maps = {}
    for area in sorted(areas, key=lambda row: (int(row['map_id']), int(row['area_idx']))):
        map_id = int(area['map_id'])
        alliance = ALLIANCES[area['eMenuCategory']]
        row = maps.setdefault(map_id, dict(alliance=alliance, areas=[], centers={}))
        if row['alliance'] != alliance or int(area['plane_id']) != map_id:
            raise ValueError(f'枭野争锋位面配置冲突 {map_id}')
        area_id = int(area['area_id'])
        row['areas'].append(area_id)
        row['centers'][area_id] = [int(area[key]) for key in ('area_map_posx', 'area_map_posy', 'area_radius')]
    transfers = {int(row['id']): [int(row[key]) for key in ('map_id', 'transfer_map_posx', 'transfer_map_posy')]
                 for row in routes if row['battle_type'] == '0'}
    final_maps = {}
    for area in sorted(final, key=lambda row: (int(row['map_id']), int(row['area_idx']))):
        map_id = int(area['map_id'])
        if int(area['plane_id']) != map_id or area['eMenuCategory'] != 'E_XIAO_YE_MENU_CATEGORY_MELEE':
            raise ValueError(f'枭野决战位面配置冲突 {map_id}')
        row = final_maps.setdefault(map_id, dict(alliance=0, areas=[], centers={}, occupy={}))
        area_id = int(area['area_id'])
        row['areas'].append(area_id)
        row['centers'][area_id] = [int(area[key]) for key in ('area_map_posx', 'area_map_posy')]
        # Match the offline share of the original boss HP used in this plane.
        damage, capacity = int(area['own_damage']), planes[map_id]
        row['occupy'][area_id] = [int(area['own_time']), (damage + capacity - 1) // capacity]
    final_transfers = {int(row['id']): [int(row[key]) for key in ('map_id', 'transfer_map_posx', 'transfer_map_posy')]
                       for row in routes if row['battle_type'] == '1'}
    if (len(maps) != 10 or len(areas) != 36 or len({row['area_id'] for row in areas}) != 36
            or len(routes) != 54 or len(transfers) != 30 or set(maps) != {row[0] for row in transfers.values()}
            or len(final_transfers) != 24 or len(final_maps) != 10 or len(final) != 20
            or any(len(row['areas']) != 2 for row in final_maps.values()) or set(final_maps) != {row[0] for row in final_transfers.values()}
            or len({row['area_id'] for row in areas + final}) != 56 or set(maps) & set(final_maps)):
        raise ValueError('枭野原表的地图、区域或传送点数量不符')
    combat = dict(attributes=attributes, definitions=definitions, maps=points(areas + final))
    result = dict(sources=dict(areas=area_source, final_areas=final_source, transfers=route_source), maps=maps,
                  transfers=transfers, final_maps=final_maps, final_transfers=final_transfers)
    result['sources']['prior_basic'] = dict(offset=PRIOR_BASIC_OFFSET, sha256=sha256(prior_basic).hexdigest())
    result['sources']['final_basic'] = dict(offset=FINAL_BASIC_OFFSET, sha256=sha256(basic).hexdigest())
    result['prior_gifts'] = prior_gifts
    result['final_rank'] = dict(reference_boss=reference, percent=percent, minimum=final_rank_minimum)
    result['moon'], result['sources']['moon_help'] = moon, moon_source
    result['moon']['final_maps'] = {plane: final_worlds[world] for world, plane in sorted(prior_worlds.items())}
    result['dkp'], result['sources']['dkp'] = dkp, dkp_source
    result['personal_rewards'], result['sources']['personal_rewards'] = personal_rewards()
    (HERE / 'family_xiaoye_routes.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    (HERE / 'family_xiaoye_bosses.json').write_text(json.dumps(combat, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
