"""Extract every source-backed 羽林宫 node and its configured spawn zones."""
from pathlib import Path
import hashlib
import json
import mmap
import re
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
TABLES = ROOT / 'tmp/yulingong_tables.json'
AREA_CFG = ROOT / 'tmp/ylg-level_025yl-planes_43001-AreaCfg.xml'
AREA_CATALOG = Path(__file__).with_name('area_catalog.json')
GROUP_RESPAWN = ROOT / 'static/npc/original_tables/GroupRespawnTable_0.xml'
NPC_DEFINITIONS = ROOT / 'static/npc/npc_xml_definitions.json'
COMMON_REWARDS = ROOT / 'static/mall/medal_resources/common_reward_ptt_decoded_20261112.json'
PLANE_TABLE = ROOT / 'static/dungeons/Data.Table.Plane.PlaneTable.PlaneTable_DLYLG_1352885954.xml'
TRANSFER_TABLE = ROOT / 'static/dungeons/Data.Table.TransferTable_91935823.xml'
EVENT_MAP = ROOT / 'static/dungeons/event_chain/GenericSceneMapCfg_2322693467.xml'
WOOD_SKILLS = ROOT / 'static/yulingong/wood_skill_source_20261126/wood_skill_contract.json'
WOOD_POINTS = {41001: 240190027, 41002: 324578406, 41003: 84886669}
WOOD_SCRIPTS = {
    41001: ROOT / 'static/dungeons/event_chain/common_logic/Common_35278230.lua',
    41002: ROOT / 'static/dungeons/event_chain/common_logic/Common_35283362.lua',
    41003: ROOT / 'static/dungeons/event_chain/common_logic/Common_35288452.lua',
}
TABLEBIN = ROOT.parent / 'server_build/out/tablebin_decomp.bin'
OUT = Path(__file__).with_name('runtime.json')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def wood_skills():
    contract = json.loads(WOOD_SKILLS.read_text(encoding='utf8'))
    rows = {row['fields']['m_nSkillID']: row['fields']
            for row in contract['selected_rows']}
    result = {}
    for skill in (341009, 341015, 341017, 341019):
        row = rows[skill]
        duration = row['m_fCDLength']
        if not duration.is_integer() or not 0 <= duration < 2**32 or row['m_nCostMP'] < 0:
            raise ValueError(f'羽林宫技能冷却或内息字段非法: {skill}')
        result[str(skill)] = dict(cooldown_ms=int(duration), cost_mp=row['m_nCostMP'])
    return result


def table_rows(document, name):
    table = next(row for row in document if row['table_class'] == name)
    return [row['attr'] for row in table['rows']]


def select_complete_table(document, table_class, required_ids, *, id_field='Id'):
    candidates = []
    for table in document:
        if table['table_class'] != table_class:
            continue
        rows = [row['attr'] for row in table['rows']]
        if not required_ids.issubset({row[id_field] for row in rows}):
            continue
        indexed = {row[id_field]: row for row in rows}
        if len(indexed) != len(rows):
            raise ValueError(f'{table_class} 含重复 {id_field}')
        candidates.append((indexed, len(rows)))
    if not candidates:
        raise ValueError(f'{table_class} 缺少被引用的记录: {",".join(sorted(required_ids))}')
    selected, source_row_count = candidates[0]
    selected_rows = {key: selected[key] for key in required_ids}
    for candidate, _ in candidates[1:]:
        if {key: candidate[key] for key in required_ids} != selected_rows:
            raise ValueError(f'{table_class} 的完整候选表对被引用记录存在冲突')
    return selected_rows, source_row_count


def forge_levels(document):
    rows, _ = select_complete_table(document, 'YulingongForgeTable',
                                    {str(level) for level in range(1, 7)}, id_field='iForgeLevel')
    required_fields = {'iForgeLevel', 'iNeedScoreToUpGrade', 'iUnlockLevel',
                       'iForgeCuiLianRate', 'iForgeCuiLianAddLevel'}
    required_fields.update(f'iForge{kind}_{element}'
                           for kind in ('Material', 'CostItem')
                           for element in ('Jin', 'Mu', 'Shui', 'Huo', 'Tu'))
    for level, row in rows.items():
        missing = required_fields - row.keys()
        if missing:
            raise ValueError(f'YulingongForgeTable 档位{level}缺少字段: {",".join(sorted(missing))}')
    return {level: rows[level] for level in sorted(rows, key=int)}


def season_catalog_variants(document):
    required_ids = {str(season) for season in range(1, 7)}
    required_fields = {'Id', 'StartTime', 'EndTime', 'ClientUIEndTime', 'StartLevel', 'MaxLevel',
                       'TeamLevelDiff', 'iActorMinLevel', 'iTiliInit', 'iTiliMax',
                       'iTiliRefreshInterval', 'iTiliRecoverPoints'}
    variants = []
    for table_index, table in enumerate(document):
        if table['table_class'] != 'YulingongSeasonTable':
            continue
        if not required_ids.issubset({row['attr']['Id'] for row in table['rows']}):
            continue
        rows, _ = select_complete_table([table], 'YulingongSeasonTable', required_ids)
        for season, row in rows.items():
            missing = required_fields - row.keys()
            if missing:
                raise ValueError(f'YulingongSeasonTable 原表[{table_index}]赛季{season}缺少字段: '
                                 f'{",".join(sorted(missing))}')
        variants.append({
            'source': {'file': TABLES.name,
                       'document_index': table_index,  # 原 JSON 数组下标，从 0 开始。
                       'metadata': {key: value for key, value in table.items() if key != 'rows'},
                       'table_sha256': hashlib.sha256(json.dumps(
                           table, ensure_ascii=False, sort_keys=True).encode('utf8')).hexdigest()},
            'seasons': {season: rows[season] for season in sorted(rows, key=int)},
        })
    if not variants:
        raise ValueError('YulingongSeasonTable 缺少被引用的记录: ' + ','.join(sorted(required_ids)))
    return variants


def season_catalog_conflicts(variants):
    conflicts = {}
    for season in variants[0]['seasons']:
        rows = [variant['seasons'][season] for variant in variants]
        fields = set().union(*(row.keys() for row in rows))
        differing = [field for field in sorted(fields)
                     if any(row.get(field) != rows[0].get(field) for row in rows[1:])]
        if differing:
            conflicts[season] = differing
    return conflicts


def split_table_values(value):
    return [part.strip() for part in value.split(';') if part.strip()]


def affix_catalog(document, node_rows):
    group_ids = {row['AffixGroupId'] for row in node_rows if row.get('AffixGroupId')}
    group_rows, group_source_count = select_complete_table(
        document, 'YulingongMapAffixGroupTable', group_ids)
    groups = {}
    affix_ids = set()
    for group_id in sorted(group_ids, key=int):
        row = group_rows[group_id]
        ids = split_table_values(row['AffixId'])
        weights = split_table_values(row['AffixWeight'])
        if len(ids) != len(weights):
            raise ValueError(f'羽林宫词缀组 Id/Weight 数量不一致: {group_id}')
        weighted_affixes = [{'affix_id': affix_id, 'weight': int(weight)}
                            for affix_id, weight in zip(ids, weights)]
        groups[group_id] = {**row, 'weighted_affixes': weighted_affixes}
        affix_ids.update(ids)

    affix_rows, affix_source_count = select_complete_table(
        document, 'YulingongMapAffixTable', affix_ids)
    return {
        'source_tables': {
            'groups': {'table_class': 'YulingongMapAffixGroupTable',
                       'source_row_count': group_source_count},
            'affixes': {'table_class': 'YulingongMapAffixTable',
                        'source_row_count': affix_source_count},
        },
        'groups': groups,
        'definitions': {affix_id: affix_rows[affix_id]
                        for affix_id in sorted(affix_ids, key=int)},
    }


def node_catalog_rows(node_rows):
    result = {}
    for row in node_rows:
        node_id = row['Id']
        if node_id in result:
            raise ValueError(f'YulingongMapNodeTable 含重复 Id: {node_id}')
        result[node_id] = dict(row)
    return result


def npc_attributes(source, template_id):
    marker = ('"dwNpcID":"%s"' % template_id).encode()
    offset = source.find(marker)
    if offset < 0:
        raise ValueError('NPC template missing from source index: ' + template_id)
    start = source.rfind(b'"attributes":', max(0, offset - 512), offset)
    start = source.find(b'{', start)
    attrs, _ = json.JSONDecoder().raw_decode(source[start:start + 8192].decode('utf8', errors='ignore'))
    if attrs['dwNpcID'] != template_id:
        raise ValueError('NPC template index mismatch: ' + template_id)
    return {'attributes': attrs,
            'row_sha256': hashlib.sha256(json.dumps(attrs, ensure_ascii=False, sort_keys=True).encode()).hexdigest()}


def group_definitions(mm, group_ids):
    wanted = set(group_ids)
    result = {}
    marker = b'<m_Items nID="'
    offset = 0
    while wanted:
        start = mm.find(marker, offset)
        if start < 0:
            raise ValueError('NPC groups missing from TableBin: ' + ','.join(sorted(wanted)))
        id_start = start + len(marker)
        id_end = mm.find(b'"', id_start)
        group_id = mm[id_start:id_end].decode('ascii')
        end = mm.find(b'</m_Items>', id_end)
        if group_id in wanted:
            row_bytes = mm[start:end + len(b'</m_Items>')]
            row = ET.fromstring(b'<root>' + row_bytes.replace(b'[XlsProp]', b'XlsProp') + b'</root>')[0]
            attrs = row.attrib
            templates = attrs['nNpc'].split(';')
            rates = [int(value) for value in attrs['nRate'].split(';')]
            if len(templates) != len(rates):
                raise ValueError('NPC group rates differ from source: ' + group_id)
            result[group_id] = {'id': int(group_id), 'total': int(attrs['nTotalNum']),
                'source_sha256': hashlib.sha256(row_bytes).hexdigest(),
                'templates': [{'template_id': int(tid), 'rate': rate}
                              for tid, rate in zip(templates, rates)]}
            wanted.remove(group_id)
        offset = start + len(marker)
    return result


def wood_events(npc_source):
    links = ET.parse(EVENT_MAP).getroot()
    events = {int(row.findtext('map_id')): int(row.findtext('logic_id'))
              for row in links.findall('generic_sc_map')
              if row.findtext('map_id') in ('41001', '41002', '41003')}
    result = {}
    for map_id, frame in WOOD_POINTS.items():
        points_file = ROOT / f'static/npc/otherbin_designer_{frame}.bin'
        points = {}
        for point in ET.parse(points_file).getroot().iter('DesignerItem'):
            if point.attrib['ObjectType'] != 'MonsterPoint':
                continue
            slot = point.attrib['InstanceID']
            if point.attrib['MapID'] != '13977' or slot in points:
                raise ValueError(f'震木布点不匹配: {map_id}, {slot}')
            points[slot] = dict(template_id=int(point.attrib['NPCID']),
                                x=int(point.attrib['PosX']), y=int(point.attrib['PosY']))
        templates = {str(point['template_id']) for point in points.values()}
        npcs = {tid: npc_attributes(npc_source, tid) for tid in sorted(templates)}
        for tier, slot in enumerate(('21', '22', '23'), 1):
            attrs = npcs[str(points[slot]['template_id'])]['attributes']
            if attrs['dwNpcIDName'] != f'MONSTER_YLG_S4_mu_diaoluo_1_{map_id - 41000}_{tier}':
                raise ValueError(f'震木奖励点不匹配: {map_id}, {slot}')
        script = WOOD_SCRIPTS[map_id]
        callbacks = {}
        function_pattern = re.compile(
            r'ClientFuncTable\.\w+_EventFunc_(\d+)\s*=\s*function\([^)]*\)(.*?)\nend\s',
            re.DOTALL)
        markers = {
            'enter': 'qs.EnterYuLinGong()',
            'capture_panel': '乾金环使用次数',
            'show_capture_bar': 'qs.ShowYulinGongWoodBar(true)',
            'capture_start': '开始捕捉',
            'rings_empty': '乾金圈使用次数已尽',
            'boss_start': '即将与树人战斗',
            'boss_reveal': '树人已被击败，可以领取奖励',
            'reward_panel': '拾取捕获树人的奖励',
            'time_expired': '位面时间耗尽',
            'leave': 'qs.LeaveYuLinGong()',
        }
        for callback_id, body in function_pattern.findall(script.read_text(encoding='utf8')):
            for name, marker in markers.items():
                if marker in body:
                    callbacks[name] = int(callback_id)
        if callbacks.keys() != markers.keys():
            raise ValueError(f'震木事件回调缺失: {map_id}, {sorted(markers.keys() - callbacks.keys())}')
        result[str(map_id)] = dict(logic_id=events[map_id], source=points_file.name,
                                  source_sha256=digest(points_file),
                                  event_script=script.name, event_script_sha256=digest(script),
                                  callbacks=callbacks, points=points, npcs=npcs)
    return result


def build(output=OUT):
    document = json.loads(TABLES.read_text(encoding='utf8'))
    forges = forge_levels(document)
    seasons = season_catalog_variants(document)
    node_rows = table_rows(document, 'YulingongMapNodeTable')
    affixes = affix_catalog(document, node_rows)
    qualities, _ = select_complete_table(document, 'YulingongMapQualityTable',
                                         {str(quality) for quality in range(1, 6)})
    node_catalog = node_catalog_rows(node_rows)
    reward_ids = {int(value) for node in node_catalog.values()
                  for key in ('RewardId', 'RandomReward1Id', 'RandomReward2Id')
                  for value in node.get(key, '').split(';') if value}
    reward_rows = {row['m_nId']: row for row in json.loads(COMMON_REWARDS.read_text(encoding='utf8'))}
    common_rewards = {}
    for reward_id in sorted(reward_ids):
        row = reward_rows.get(reward_id)
        if row is None:
            raise ValueError(f'羽林宫奖励引用缺少 CommonReward 记录: {reward_id}')
        common_rewards[str(reward_id)] = {key: row[key] for key in
            ('m_nId', 'm_nItemIdArray', 'm_nItemNumArray', 'm_nItemBindArray',
             'm_nMoneyTypeArray', 'm_nMoneyNumArray', 'RemarkForArt')}
    fixed_reward_ids = {int(node['RewardId']) for node in node_catalog.values() if node.get('RewardId')}
    unsupported_reward_fields = ('m_nFriendlyValue', 'm_eFriendlyValueOpType', 'm_iFriendlyValueOpId',
        'm_nXiuwei', 'm_nTitleIdArray', 'm_nAchvIdArray', 'm_nForceIdArray',
        'm_nForcePointArray', 'm_nTongXinExp', 'm_nMentorPointForAllMaster',
        'm_nScoreTypeArray', 'm_nScoreNumArray', 'm_bNeedNotify')
    for reward_id in fixed_reward_ids:
        source = reward_rows[reward_id]
        reward = common_rewards[str(reward_id)]
        if (any(source[key] for key in unsupported_reward_fields)
                or reward['m_nItemIdArray'] or reward['m_nItemNumArray'] or reward['m_nItemBindArray']
                or reward['m_nMoneyTypeArray'] != [27]
                or len(reward['m_nMoneyNumArray']) != 1
                or reward['m_nMoneyNumArray'][0] <= 0):
            raise ValueError(f'羽林宫固定奖励尚无完整发放规则: {reward_id}')
    level_nodes = {}
    route_levels = {}
    for row in table_rows(document, 'YulingongMapTable'):
        slots = [int(value) for value in row['MapNodes'].split(';')]
        for slot, node_id in enumerate(slots):
            if node_id and str(node_id) not in node_catalog:
                raise ValueError('Yulingong map references an absent node: ' + str(node_id))
        level_nodes[row['Id']] = slots
        route_levels[row['Id']] = int(row['Level'])
    plane_root = ET.fromstring(PLANE_TABLE.read_bytes().replace(b'[XlsProp]', b'XlsProp'))
    planes = {row.get('dwPlaneId'): row.attrib for row in plane_root.iter('m_Planes')}
    transfer_root = ET.fromstring(TRANSFER_TABLE.read_bytes().replace(b'[XlsProp]', b'XlsProp'))
    transfers = {row.get('TransferId'): row.attrib for row in transfer_root.iter('m_Items')}

    group_document = ET.fromstring(GROUP_RESPAWN.read_bytes().replace(b'[XlsProp]', b'XlsProp'))
    respawns = {row.get('nID'): row for row in group_document.iter('m_Items')}
    area_root = ET.fromstring(AREA_CFG.read_bytes().replace(b'[XlsProp]', b'XlsProp'))
    areas = {row.get('AreaID'): dict(shape='circle', x=int(row.get('PosX')),
             y=int(row.get('PosY')), z=int(row.get('PosZ')), radius=int(row.get('LRange')),
             width=int(row.get('LWidth')), height=int(row.get('LHeight')),
             layer=int(row.get('AlignedLayer'))) for row in area_root.iter('m_vecArea')
             if row.get('AreaID') is not None}
    area_catalog = json.loads(AREA_CATALOG.read_text(encoding='utf8'))
    level_respawns = {}
    for row in table_rows(document, 'YulingongLevelRespawnTable'):
        level_respawns.setdefault(row.get('nPlaneID'), []).append(row)

    maps = {}
    route_expected_planes = {}
    woods = wood_events(NPC_DEFINITIONS.read_bytes())
    map_specs = []
    npc_group_ids = set()
    for route_id, slots in level_nodes.items():
        level_maps = maps.setdefault(route_id, {})
        level_name = str(route_levels[route_id])
        expected_planes = {node_catalog[str(node_id)]['PlaneId']
                           for node_id in slots if node_id}
        route_expected_planes[route_id] = expected_planes
        for node_id in slots:
            if not node_id:
                continue
            node = node_catalog[str(node_id)]
            plane_id = node['PlaneId']
            if plane_id in level_maps:
                continue
            plane = planes.get(plane_id)
            transfer = transfers.get(node['TransferId'])
            candidates = level_respawns.get(plane_id, [])
            specific = [row for row in candidates if row.get('nMapNodeId') == str(node_id)]
            if specific:
                matching = [(row, 0) for row in specific]
            elif plane_id in ('40050', '40051', '40052'):
                first_wave = route_levels[route_id] * 1000
                matching = [(row, int(row['nLevel']) - first_wave)
                            for row in candidates
                            if first_wave <= int(row['nLevel']) < first_wave + 12
                            and row.get('nGroupRespawnID')]
            else:
                matching = [(row, 0) for row in candidates
                            if int(row['nLevel']) == route_levels[route_id]
                            and (row.get('nGroupRespawnID') or row.get('nBossGroupRespawnID'))]
            if (plane is None or transfer is None
                    or (plane['dwMapId'], node['MapId'], node['TransferId'])
                    != (node['MapId'], node['MapId'], plane_id)
                    or int(transfer['MapId']) != int(plane['dwMapId'])):
                continue
            if plane_id in woods:
                level_maps[plane_id] = dict(activity_map_id=int(plane_id),
                    scene_map_id=int(plane['dwNormalMapId']), plane_id=int(plane_id),
                    transfer_id=int(node['TransferId']), entry=entry_point(transfer),
                    node_id=int(node_id), title=node['strNodeTitle'], level=int(level_name),
                    route_id=int(route_id), stamina_cost=int(node['Tili']),
                    event_id=woods[plane_id]['logic_id'])
                continue
            if not matching:
                continue
            groups = []
            boss_wave = max((wave for row, wave in matching if row.get('nGroupRespawnID')),
                            default=-1) + 1
            for level_respawn, wave in matching:
                for field in ('nGroupRespawnID', 'nBossGroupRespawnID'):
                    group_wave = boss_wave if field == 'nBossGroupRespawnID' and not specific else wave
                    for group_id in filter(None, level_respawn.get(field, '').split(';')):
                        group = respawns[group_id]
                        region_id = group.get('nRegionID')
                        area = area_catalog['planes'].get(plane_id, {}).get('areas', {}).get(region_id)
                        if area is None and plane_id == '43001':
                            area = areas.get(region_id)
                        if area is None:
                            raise ValueError(f'羽林宫刷怪区域缺失: plane={plane_id}, area={region_id}')
                        groups.append((group, group_wave, area))
            if not groups:
                continue
            map_specs.append((route_id, level_name, plane_id, node, plane, transfer, groups))
            npc_group_ids.update(group.get('nNpcGroup') for group, _, _ in groups)
        if not level_maps:
            del maps[route_id]

    with TABLEBIN.open('rb') as source, mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) as mm:
        definitions = group_definitions(mm, npc_group_ids)
        npc_source = NPC_DEFINITIONS.read_bytes()
        for route_id, level_name, plane_id, node, plane, transfer, respawn_groups in map_specs:
            spawn_groups = []
            npcs = {}
            for respawn, wave, area in respawn_groups:
                group_id = respawn.get('nID')
                group = dict(definitions[respawn.get('nNpcGroup')])
                group['respawn_id'] = int(group_id)
                group['wave'] = wave
                group['region'] = dict(id=int(respawn.get('nRegionID')), **area)
                spawn_groups.append(group)
                for member in group['templates']:
                    tid = str(member['template_id'])
                    if tid not in npcs:
                        npcs[tid] = npc_attributes(npc_source, tid)
            maps.setdefault(route_id, {})[plane_id] = {
                'activity_map_id': int(plane['dwMapId']),
                'scene_map_id': int(plane['dwNormalMapId']),
                'plane_id': int(plane_id), 'transfer_id': int(node['TransferId']),
                'entry': entry_point(transfer),
                'node_id': int(node['Id']), 'title': node['strNodeTitle'],
                'level': int(level_name), 'route_id': int(route_id),
                'stamina_cost': int(node['Tili']),
                'spawn_coordinates': 'sampled within each source-configured circular or rectangular region; no per-NPC spawn points are asserted',
                'groups': spawn_groups, 'npcs': npcs}

    for route_id, expected_planes in route_expected_planes.items():
        route_maps = maps.get(route_id, {})
        missing = expected_planes - set(route_maps)
        if missing:
            raise ValueError(f'羽林宫路线缺少完整场景资源: route={route_id}, planes={sorted(missing)}')
        for plane_id, scene in route_maps.items():
            if (scene['route_id'] != int(route_id)
                    or scene['node_id'] not in level_nodes[route_id]
                    or node_catalog[str(scene['node_id'])]['PlaneId'] != plane_id):
                raise ValueError(f'羽林宫路线节点与场景资源不匹配: route={route_id}, plane={plane_id}')
            if (plane_id in woods) != ('event_id' in scene):
                raise ValueError(f'羽林宫场景事件资源不匹配: route={route_id}, plane={plane_id}')
            if plane_id not in woods and not scene.get('groups'):
                raise ValueError(f'羽林宫战斗场景缺少刷怪组: route={route_id}, plane={plane_id}')

    result = {'schema': 'yulingong-source-catalog-v4',
              'sources': {path.name: digest(path) for path in
                          (TABLES, COMMON_REWARDS, AREA_CFG, AREA_CATALOG, GROUP_RESPAWN, NPC_DEFINITIONS,
                           PLANE_TABLE, TRANSFER_TABLE, EVENT_MAP, WOOD_SKILLS, *WOOD_SCRIPTS.values())},
              'forge_levels': forges,
              'season_catalog_variants': seasons,
              'season_catalog_conflicts': season_catalog_conflicts(seasons),
              'node_catalog': node_catalog,
              'node_qualities': qualities,
              'affix_catalog': affixes,
              'common_rewards': common_rewards,
              'level_nodes': level_nodes,
              'route_levels': route_levels,
              'maps': maps, 'wood_events': woods, 'wood_skills': wood_skills()}
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    return result


def entry_point(transfer):
    return dict(x=int(transfer['PosX']), y=int(transfer['PosY']),
                z=int(transfer.get('PosZ', '0')), layer=int(transfer.get('Layer', '0')),
                direction=float(transfer.get('Direction', '0')))


if __name__ == '__main__':
    catalog = build()
    print(f"已生成 {sum(map(len, catalog['maps'].values()))} 个路线节点，"
          f"{len(catalog['wood_events'])} 个震木事件资源。")
    if catalog['season_catalog_conflicts']:
        print(f"保留 {len(catalog['season_catalog_variants'])} 份季表原表，"
              f"{len(catalog['season_catalog_conflicts'])} 个赛季存在字段冲突；未选择赛季政策。")
