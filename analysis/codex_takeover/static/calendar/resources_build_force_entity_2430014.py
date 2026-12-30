"""山寺秘宝两项机关：只读原XML与精确地图资源，保留各自桥段条件。"""
from pathlib import Path
import hashlib
import json
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
STATIC = HERE.parent


def build(task_id, quest_id, entity_id, instance_id, quest_file, dialog_file):
    sources = []

    def read(path):
        raw = path.read_bytes()
        sources.append(dict(file=str(path.relative_to(STATIC)), bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest()))
        return ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))

    entity_tree = read(HERE / 'tables_force_entity_2430014_source_1682456308.xml')
    entity, = [dict(n.attrib) for n in entity_tree.iter('m_vecEntity') if n.attrib.get('m_nID') == str(entity_id)]
    point_tree = read(HERE / 'tables_force_entity_map10001_EntityPointConfig.xml')
    point, = [dict(n.attrib) for n in point_tree.iter('PointCfg') if n.attrib.get('TypeId') == str(entity_id)]
    inventory = json.loads((STATIC / 'world_mobs/source_inventory.json').read_text('utf-8'))
    designer_source, = [s for s in inventory['rows'] if s['map_id'] == 10001 and s['name'] == 'DesignerStats.xml']
    designer_tree = read(STATIC / 'world_mobs' / designer_source['file'])
    assert sources[-1]['sha256'] == designer_source['sha256']
    designer, = [dict(n.attrib) for n in designer_tree.iter('DesignerItem')
                 if n.attrib.get('NPCID') == str(entity_id) and n.attrib.get('InstanceID') == str(instance_id)]
    assert designer['ObjectType'] == 'EntityPoint'
    assert point['InstanceID'] == designer['InstanceID'] == str(instance_id)
    assert point['mIsEntity'] == 'true'
    assert (point['PosX'], point['PosY']) == (designer['PosX'], designer['PosY'])
    bindings = json.loads((STATIC / 'dungeons/all_map_asset_bindings.json').read_text('utf-8'))
    binding, = [b for b in bindings['rows'] if b['map_id'] == 10001]
    assert binding['status'] == 'exact_original_path_hash_match'
    assert binding['root_dir'] == 'level_001JH' and binding['config_subdir'] == '001JH_001'
    quest_tree = read(HERE / quest_file)
    quest, = [n for n in quest_tree.iter('mQuests') if n.attrib.get('dwQuestID') == str(quest_id)]
    requests = [dict(n.attrib) for n in quest.iter('request') if 'requestIndex' in n.attrib]
    qiaoduan = [dict(raw=dict(n.attrib), request_indices=[int(i.attrib['v']) for i in n.iter('vecRequestIndex') if 'v' in i.attrib])
                for n in quest.iter('vecQiaoduan') if 'nID' in n.attrib]
    child = int(qiaoduan[1]['raw']['nID'])
    assert entity['m_szCondition'] == entity['m_szVisibleCondition'] == f'return IsQuestAccepted({child})'
    assert qiaoduan[1]['request_indices'] == [1]
    assert requests[1]['enumGoal'] == 'QRT_TRIG_ENTITY' and requests[1]['dwGoalParam1'] == str(entity_id)
    rewards = [dict(n.attrib) for n in quest.iter('regularItemReward') if int(n.attrib.get('dwItemReward', '0'))]
    dialog_tree = read(HERE / dialog_file)
    assert any(n.attrib.get('m_nQuestID') == str(quest_id) for n in dialog_tree.iter('m_vecQuestDialog'))
    dialog = [dict(raw=dict(n.attrib), items=[dict(x.attrib) for x in n.iter('m_vecDialogItemsPhase2') if 'm_szButtonName' in x.attrib])
              for n in dialog_tree.iter('m_RequestChain') if 'm_nNPCID' in n.attrib]
    area_tree = read(STATIC / 'identity/fishing_regions/map10001_AreaCfg.xml_320183108.bin')
    area, = [dict(n.attrib) for n in area_tree.iter() if n.attrib.get('AreaID') == '80417']
    force_tree = read(HERE / 'protocol_force_ForceTaskTable.xml')
    force, = [dict(n.attrib) for n in force_tree.iter('m_vInfo') if n.attrib.get('iForceTaskId') == str(task_id)]
    assert force['iMonsterPoint'] == f'{instance_id};' and force['iQuestId'] == str(quest_id)
    data = dict(schema=f'original-force-task{task_id}-entity{entity_id}-contract-v1', task_id=task_id, quest_id=quest_id,
                map_id=10001, entity_id=entity_id, instance_id=instance_id,
                entity_raw=entity, point_raw=point, designer_raw=designer,
                point=dict(map_id=10001, instance_id=instance_id, entity_id=entity_id,
                           x=int(point['PosX']), y=int(point['PosY']), z=int(point['PosZ']),
                           direction_raw=int(point['Direction']), plane=int(point['AlignedLayer'])),
                force_task_raw=force, quest_raw=dict(quest.attrib), requests=requests, qiaoduan=qiaoduan,
                dialog=dialog,
                rewards=dict(active=int(quest.attrib['nRewardActive']), force_id=int(quest.attrib['nForceIdReward']),
                             force_amount=int(quest.attrib['nForceNumReward']), tiankui=int(quest.attrib['nTianKui']),
                             items=rewards, source=f'current Quest{quest_id} only; no old ForceQuestRewardTable added'),
                accept_area=dict(map_id=10001,area_id=80417,instance_id=int(area['InstanceID']),
                                 shape=area['AreaType'],x=int(area['PosX']),y=int(area['PosY']),z=int(area['PosZ']),
                                 radius=int(area['LRange']),half_x=int(area['LHeight']),half_y=int(area['LWidth']),
                                 group_plane=int(area['AlignedLayer']),raw=area),
                current_map_binding={k: binding[k] for k in ('map_id','root_dir','config_subdir','status','original_designer_path','source','sha256')},
                archive_sources=json.loads((HERE / 'resources_force_entity_2430014_sources.json').read_text('utf-8')),
                sources=sources,
                conditions=dict(expression=entity['m_szCondition'],visible_expression=entity['m_szVisibleCondition'],
                                referenced_qiaoduan_id=child, main_quest_id=quest_id,
                                getter_binding='216D940 -> 2F72560; qs.IsQuestAccepted=25A5300 inline equivalent',
                                getter='global6EE5058+22B0, hash+40/+48 keyed by input ID; value+24 states 0/1/5/6/7/8 accepted',
                                bridge_index_insertion=f'QuestTable PostLoad4D156B0->4D14A20->4D14C40 creates child{quest_id+1}/{child} and appends flat+90;24498A0 creates runtime entries',
                                compiled_model='resources_qiaoduan_compiled_catalog.json'),
                limitations=['AutoRespawn=0 and IgnoreAutoRespawn=true require explicit placement activation.',
                             f'Entity conditions reference original Qiaoduan{child}; do not silently substitute Quest{quest_id}.',
                             'CollectTime=3000ms and op distances120/200 are raw configuration; distance hysteresis/cancel consumer not proven here.',
                             'NpcTable and EntityTable are different namespaces; this point is mIsEntity=true.',
                             'No runtime table version claim or live interaction verification.'])
    out = HERE / f'resources_force_entity_{entity_id}_catalog.json'
    out.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(entity=entity_id,instance=instance_id,xyz=[data['point'][k] for k in ('x','y','z')],
                          collect_ms=int(entity['m_nCollectTime']),condition=entity['m_szCondition'],
                          sources=len(sources),designer_join=True),ensure_ascii=False))


if __name__ == '__main__':
    build(117, 45485, 2430014, 40944, 'tables_force_quest_source_1026843079.xml', 'tables_force_entity_dialog1998_442267724.xml')
    build(120, 45885, 2430015, 40945, 'tables_force_quest_source_1026952441.xml', 'tables_force_entity_dialog2078_442282501.xml')
