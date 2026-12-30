"""势力拾取任务原机关/群/地图点及对话，使用保存文件而不访问当前进程。"""
from compression import zstd
import hashlib
import json
from pathlib import Path
import struct
import sys
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
STATIC, ROOT = HERE.parent, HERE.parents[3]
sys.path.insert(0, str(STATIC / 'world_mobs'))
from probe_original_sources import path_hash


def build(task_id, quest_id, entity_id, flock_ids, main_point, area_id, instance_ids, *,
          quest_file='tables_force_quest_source_2349262405.xml', dialog_file='tables_force_collect241_dialog_2335987532.xml', map_id=10002,
          entity_file='tables_force_collect241_595425844.xml'):
    sources = []

    def read(path):
        raw = path.read_bytes()
        sources.append(dict(file=path.relative_to(STATIC).as_posix(), bytes=len(raw),
                            sha256=hashlib.sha256(raw).hexdigest()))
        return ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))

    binding, = [r for r in json.loads((STATIC / 'dungeons/all_map_asset_bindings.json').read_text('utf-8'))['rows']
                if r['map_id'] == map_id]
    assert binding['status'] == 'exact_original_path_hash_match'
    original = f'Data\\Server\\{binding["root_dir"]}\\{binding["config_subdir"]}\\EntityPointConfig.xml'
    archive = ROOT / 'Cache/otherbin.sfc'
    with archive.open('rb') as stream:
        magic, version, count = struct.unpack('<III', stream.read(12))
        assert (magic, version) == (0x1a434653, 4)
        index_raw = stream.read(count * 12)
        index = dict(struct.iter_unpack('<QI', index_raw))
        offset = index[path_hash(original)]
        stream.seek(offset)
        size, = struct.unpack('<I', stream.read(4))
        assert 0 < size <= 16 * 1024 * 1024
        raw = zstd.ZstdDecompressor().decompress(stream.read(size), max_length=128 * 1024 * 1024)
    file = HERE / f'tables_force_entity_map{map_id}_EntityPointConfig.xml'
    file.write_bytes(raw)
    archive_source = dict(archive='Cache/otherbin.sfc', path=original, path_hash=f'{path_hash(original):016x}',
                          offset=offset, frame=offset+4, compressed_bytes=size,
                          archive_index_sha256=hashlib.sha256(index_raw).hexdigest())
    points_tree = read(file)
    entity_tree = read(HERE / entity_file)
    entity, = [dict(n.attrib) for n in entity_tree.iter('m_vecEntity') if n.attrib.get('m_nID') == str(entity_id)]
    inventory = json.loads((STATIC / 'world_mobs/source_inventory.json').read_text('utf-8'))
    designer_source, = [r for r in inventory['rows'] if r['map_id'] == map_id and r['name'] == 'DesignerStats.xml']
    designer_tree = read(STATIC / 'world_mobs' / designer_source['file'])
    assert sources[-1]['sha256'] == designer_source['sha256']
    force_tree = read(HERE / 'protocol_force_ForceTaskTable.xml')
    force, = [dict(n.attrib) for n in force_tree.iter('m_vInfo') if n.attrib.get('iForceTaskId') == str(task_id)]
    assert (force['iQuestId'], force['iMapId'], force['teamMode']) == (
        str(quest_id), str(map_id), 'E_FORCE_TASK_TEAM_MODE_ONE_PLAYER')
    direct_points = {int(v) for v in force['iMonsterPoint'].split(';') if v}
    task_flocks = {int(v) for v in force.get('iMonsterFlock', '').split(';') if v}
    points = []
    for n in points_tree.iter('PointCfg'):
        a = n.attrib
        if a.get('TypeId') != str(entity_id):
            continue
        if (int(a['FlockID']) == 0 and int(a['InstanceID']) not in direct_points
                or int(a['FlockID']) != 0 and int(a['FlockID']) not in task_flocks):
            continue
        designer, = [dict(d.attrib) for d in designer_tree.iter('DesignerItem')
                      if d.attrib.get('InstanceID') == a['InstanceID'] and d.attrib.get('NPCID') == a['TypeId']]
        assert designer['ObjectType'] == 'EntityPoint' and designer['MapID'] == str(map_id)
        assert (a['PosX'], a['PosY']) == (designer['PosX'], designer['PosY'])
        assert a['mIsEntity'] == 'true' and int(a['FlockID']) in flock_ids and a['AlignedLayer'] in ('0', '1')
        assert a['TemplateFlag'] == 'None' and a['TemplateOffsetX'] == a['TemplateOffsetY'] == '0'
        points.append(dict(instance_id=int(a['InstanceID']), entity_id=entity_id, map_id=map_id,
                           x=int(a['PosX']), y=int(a['PosY']), z=int(a['PosZ']), plane=int(a['AlignedLayer']),
                           direction_raw=int(a['Direction']), raw=dict(a), designer_raw=designer))
    points.sort(key=lambda p: p['instance_id'])
    assert [p['instance_id'] for p in points] == instance_ids
    flock_tree = read(HERE / f'tables_force_npc_map{map_id}_EntityFlockConfig.xml')
    flocks = [dict(n.attrib) for n in flock_tree.iter() if int(n.attrib.get('ID', '0')) in set(flock_ids) - {0}]
    assert {int(r['ID']) for r in flocks} == set(flock_ids) - {0}
    quest_tree = read(HERE / quest_file)
    quest, = [n for n in quest_tree.iter('mQuests') if n.attrib.get('dwQuestID') == str(quest_id)]
    stages = [dict(raw=dict(n.attrib), request_indices=[int(r.attrib['v']) for r in n.iter('vecRequestIndex') if 'v' in r.attrib])
              for n in quest.iter('vecQiaoduan') if 'nID' in n.attrib]
    requests = [dict(n.attrib) for n in quest.iter('request') if 'requestIndex' in n.attrib]
    if entity['m_bCollectable'] == 'TRUE':
        source_index, = [int(r['requestIndex']) for r in requests if r['enumGoal'] == 'QRT_TRIG_ENTITY' and int(r['dwGoalParam1']) == entity_id]
        stage, = [s for s in stages if source_index in s['request_indices']]
        child = int(stage['raw']['nID'])
        assert entity['m_szCondition'] == f'return IsQuestAccepted({child})'
        assert entity.get('m_szVisibleCondition', '') in ('', entity['m_szCondition'])
    else:
        assert entity['m_bCollectable'] == 'FALSE'
        assert not any(r['enumGoal'] == 'QRT_TRIG_ENTITY' and int(r['dwGoalParam1']) == entity_id for r in requests)
        assert not any(entity.get(field, '') for field in ('m_szCondition', 'm_szVisibleCondition', 'm_szPreAction', 'm_szPostAction'))
        child = None
    dialog_tree = read(HERE / dialog_file)
    dialog_quest, = [n for n in dialog_tree.iter('m_vecQuestDialog') if n.attrib.get('m_nQuestID') == str(quest_id)]
    dialog = [dict(raw=dict(n.attrib), items=[dict(r.attrib) for r in n.iter('m_vecDialogItemsPhase2') if 'm_szButtonName' in r.attrib])
              for n in dialog_quest.iter('m_RequestChain') if 'm_nNPCID' in n.attrib]
    assert sorted(int(r['raw']['m_nArg']) for r in dialog) == [int(r['requestIndex']) for r in requests if r['enumGoal'] == 'QRT_NPC_TALK']
    area_source, = [r for r in json.loads((STATIC / 'identity/fishing_region_sources.json').read_text('utf-8'))['rows']
                   if r['map_id'] == map_id and r['path'].endswith('AreaCfg.xml') and len(r['path'].split('\\')) == 5]
    area_tree = read(STATIC / 'identity' / area_source['file'])
    assert sources[-1]['sha256'] == area_source['sha256']
    area, = [dict(n.attrib) for n in area_tree.iter() if n.attrib.get('AreaID') == str(area_id)]
    assert main_point in direct_points
    assert {p['instance_id'] for p in points if p['raw']['FlockID'] == '0'} <= direct_points
    if set(flock_ids) - {0}:
        assert set(flock_ids) - {0} <= task_flocks
    data = dict(schema=f'original-force-task{task_id}-entity{entity_id}-v1', task_id=task_id, quest_id=quest_id,
                map_id=map_id, entity_id=entity_id, points=points, entity_raw=entity, flocks_raw=flocks,
                quest_raw=dict(quest.attrib), force_task_raw=force, qiaoduan=stages, dialog=dialog,
                conditions=dict(referenced_qiaoduan_id=child), requests=requests,
                accept_area=dict(map_id=map_id, area_id=area_id, instance_id=int(area['InstanceID']),
                                 shape=area['AreaType'], x=int(area['PosX']), y=int(area['PosY']), z=int(area['PosZ']),
                                 radius=int(area['LRange']), half_x=int(area['LHeight']), half_y=int(area['LWidth']),
                                 group_plane=int(area['AlignedLayer']), raw=area),
                sources=sources, archive_source=archive_source,
                placement_policy=(f'offline owned solo-quest view of all{len(points)} original candidate points; native visible condition retained independently of child{child} collection condition; original global ratio-resplenish scheduling and team sharing are not asserted'
                                  if child is not None else f'offline owned view of {len(points)} task-referenced original noncollectable decorations while Task{task_id} is assigned; original empty-condition and noncollectable consumers retained'),
                original_flock_policy='Original ControlType and params preserved in flocks_raw; original server global population algorithm not recovered')
    (HERE / f'resources_force_entity_{entity_id}_catalog.json').write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(task=task_id, original_points=len(points), entity=entity_id,
                          skill=int(entity['m_nSkillsn']), duration_ms=int(entity['m_nCollectTime']),
                          dialog_source_args=[int(r['raw']['m_nArg']) for r in dialog]), ensure_ascii=False))


if __name__ == '__main__':
    build(256,45907,30502123,(60028,),4821,80545,
          [40656,40657,40658,40659,40660,40662,40664,40666,40668,40669,40670,40672,40673,40674,40675,40676,40677,40678,40679,40680,40847,40848,40849,40850,40851],
          map_id=10011,quest_file='tables_force_quest_source_386635175.xml',dialog_file='tables_force_collect257_dialog_2488779882.xml')
    for entity,flocks,points in ((30120276,(60035,),list(range(40776,40797))),
                               (30120265,(0,),[40798,40799,40800]),(30120266,(0,),[40801,40802])):
        build(265,45516,entity,flocks,4905,80551,points,map_id=10011,
              quest_file='tables_force_quest_source_2349446138.xml',dialog_file='tables_force_collect265_dialog_2336012718.xml')
    for entity,flock,points in ((30120278,60040,[*range(40788,40803),*range(41305,41310)]),
                               (30120280,60041,[*range(40809,40819),41262,41263,*range(41310,41317)])):
        build(222,45206,entity,(flock,),5536,80345,points,
              quest_file='tables_force_quest_source_1254908312.xml',dialog_file='tables_force_dialog_45227.xml')
    for entity,points in (
            (30120273,[*range(40940,40946),40948,40949,*range(41329,41333)]),
            (30120272,[40937,40938,40939,40946,40947,40950,40951,41336,41337,41338]),
            (30120274,[40953]),(30120275,[40952])):
        build(227,45229,entity,(0,),5542,80349,points,
              quest_file='tables_force_quest_source_1254908312.xml',dialog_file='tables_force_dialog_45227.xml')
    for entity,groups,points in (
            (30120240,(60022,),[*range(40523,40535),*range(40805,40814)]),
            (30502102,(0,),[40522,40538,40839,40841,40886,40887,40888,40889]),
            (30502105,(0,),[40803,40804,40817,40819,40821,40823]),
            (30502103,(0,),[40521,40537,40838,40840]),
            (30502104,(0,),[40535,40539,40816,40818,40820,40822])):
        build(258,45918,entity,groups,4906,80547,points,map_id=10011,
              quest_file='tables_force_quest_source_386635175.xml',dialog_file='tables_force_collect257_dialog_2488779882.xml')
    for task,quest,entity,flocks,main,area,points in (
            (231,46018,30502128,(60064,),5721,80340,[*range(41170,41180),*range(41264,41269)]),
            (231,46018,30502121,(60063,),5721,80340,[*range(41155,41164),41169,*range(41269,41272)]),
            (232,46024,30502110,(60065,),5715,80341,[*range(41184,41195),*range(41257,41262)]),
            (232,46024,30502138,(0,),5715,80341,[41197,41201,41202,41277,41281,41282,41287,41288]),
            (232,46024,30502139,(0,),5715,80341,[41198,41199,41200,41278,41279,41280,41285,41286])):
        build(task,quest,entity,flocks,main,area,points,
              quest_file='tables_force_quest_source_386424747.xml',
              dialog_file='tables_force_collect229_230_dialog_2488740030.xml')
    for task,quest,entity,main,point,file,dialog in (
            (115,45185,2430007,4574,40464,'tables_force_quest_source_1026765945.xml','resources_force_collect115_dialog_source.xml'),
            (118,45585,2430010,4575,40465,'tables_force_quest_source_1026873329.xml','resources_force_collect118_dialog_source.xml')):
        build(task,quest,entity,(0,),main,80536,[point],map_id=10011,quest_file=file,dialog_file=dialog,
              entity_file='tables_force_entity_2430014_source_1682456308.xml')
    for task,quest,main,area,entity,point,file,dialog in (
            (116,45285,5481,80335,2430003,40780,'tables_force_quest_source_1026796724.xml','tables_force_collect45285_dialog_442261234.xml'),
            (116,45285,5481,80335,2430004,40781,'tables_force_quest_source_1026796724.xml','tables_force_collect45285_dialog_442261234.xml'),
            (119,45685,5482,80336,2430008,40782,'tables_force_quest_source_1026904245.xml','tables_force_collect45685_dialog_442275864.xml'),
            (119,45685,5482,80336,2430009,40783,'tables_force_quest_source_1026904245.xml','tables_force_collect45685_dialog_442275864.xml'),
            (122,46085,5483,80337,2430011,40784,'tables_force_quest_source_1027014391.xml','tables_force_collect46085_dialog_442292608.xml'),
            (122,46085,5483,80337,2430012,40785,'tables_force_quest_source_1027014391.xml','tables_force_collect46085_dialog_442292608.xml')):
        build(task,quest,entity,(0,),main,area,[point],quest_file=file,dialog_file=dialog,
              entity_file='tables_force_entity_2430014_source_1682456308.xml')
    build(121,45987,2430013,(0,),4576,80537,[40466,40467],map_id=10011,
          quest_file='tables_force_quest_source_1026982138.xml',dialog_file='resources_force_collect121_dialog_source.xml',
          entity_file='tables_force_entity_2430014_source_1682456308.xml')
    build(209,45009,30120216,(60120,60122),2254,80426,
          [40843,40845,40847,40848,40851,40853,40854,40856,40857,40973,40974,40975,40976,41171,41172,41173,41174,41175],
          map_id=10001,quest_file='tables_force_quest_source_1255004496.xml',dialog_file='tables_force_dialog_45001.xml')
    build(209,45009,30120214,(60118,),2254,80426,
          [40840,*range(40858,40864),*range(41164,41171),*range(41270,41276)],
          map_id=10001,quest_file='tables_force_quest_source_1255004496.xml',dialog_file='tables_force_dialog_45001.xml')
    build(241, 45627, 30502130, (60068,), 5718, 80353, list(range(41230, 41245)))
    build(236, 45603, 30502124, (60053,), 5566, 80350, list(range(40955, 40965)) + list(range(41339, 41344)))
    build(224, 45216, 30120268, (60043,60044,60045), 5538, 80346,
          [i for i in range(40819,40853) if i not in (40834,40836)],
          quest_file='tables_force_quest_source_1254908312.xml', dialog_file='tables_force_collect224_1440970021.xml')
    build(224, 45216, 30120269, (60042,60046,60047,60048,60049,60050,60051), 5538, 80346,
          [i for i in range(40853,40912) if i not in (*range(40854,40861),40883,40884,40885,40894,40898,40906)] + list(range(41245,41257)),
          quest_file='tables_force_quest_source_1254908312.xml', dialog_file='tables_force_collect224_1440970021.xml')
    for entity_id, groups, ids in ((30120271,(60052,),list(range(40912,40932))+list(range(41325,41329))),
                                   (30120270,(0,),[40932,40933,40936,*range(41321,41325)])):
        build(225,45221,entity_id,groups,5539,80347,ids,
              quest_file='tables_force_quest_source_1254908312.xml',dialog_file='tables_force_dialog_45227.xml')
    for entity_id, groups, ids in ((30120260,(60019,),[i for i in range(40468,40490) if i not in (40471,40479)]+list(range(40880,40884))),
                                   (30120261,(60020,),[i for i in range(40490,40511) if i != 40491]+list(range(40876,40880)))):
        build(250,45106,entity_id,groups,4908,80543,ids,map_id=10011,
              quest_file='tables_force_quest_source_1255097943.xml',dialog_file='tables_force_dialog_45115.xml')
    for entity_id, groups, ids in ((30502117,(60026,),list(range(40615,40635))+list(range(40852,40857))),
                                   (30502118,(60027,),list(range(40635,40655))+list(range(40857,40863)))):
        build(257,45913,entity_id,groups,4820,80546,ids,map_id=10011,
              quest_file='tables_force_quest_source_386635175.xml',dialog_file='tables_force_collect257_dialog_2488779882.xml')
    for entity_id, groups, ids in ((30502111,(60056,),[i for i in range(40995,41018) if i not in (41005,41011,41015)]),
                                   (30502129,(60057,),list(range(41018,41038)))):
        build(239,45618,entity_id,groups,5666,80352,ids)
    for entity_id, groups, ids in ((30120253,(60130,),[40925,40931,40932,40933,40934,*range(41339,41348)]),
                                   (30120254,(60131,),[40926,40928,40929,40930,40937,*range(41330,41339)]),
                                   (30120255,(60132,),[40927,40936,40938,*range(41348,41358)])):
        build(218,45418,entity_id,groups,2136,80435,ids,map_id=10001,
              quest_file='tables_force_quest_source_2349353442.xml',dialog_file='tables_force_collect218_dialog_2336000817.xml')
    for entity_id, groups, ids in ((30502112,(60059,),list(range(41071,41091))),
                                   (30502113,(60060,),[41091,*range(41094,41113)])):
        build(229,46008,entity_id,groups,5711,80343,ids,
              quest_file='tables_force_quest_source_386424747.xml',dialog_file='tables_force_collect229_230_dialog_2488740030.xml')
    for entity_id, groups, ids in ((30502114,(60061,),list(range(41113,41129))),
                                   (30502115,(60062,),list(range(41129,41155)))):
        build(230,46013,entity_id,groups,5712,80344,ids,
              quest_file='tables_force_quest_source_386424747.xml',dialog_file='tables_force_collect229_230_dialog_2488740030.xml')
