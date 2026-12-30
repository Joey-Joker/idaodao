"""已恢复普通Quest的条件、编译桥段、对话索引和普通奖励。"""
import hashlib
import json
from pathlib import Path

from build_force_quick_catalog import normal

HERE = Path(__file__).resolve().parent


def build():
    paths = ('resources_force_quest_candidates.json',
             'protocol_quest_dialog_contract.json', 'resources_qiaoduan_compiled_catalog.json',
             'resources_force_entity_2430014_catalog.json', 'resources_force_entity_2430015_catalog.json',
             'resources_force_entity_30502130_catalog.json', 'resources_force_entity_30502124_catalog.json',
             'resources_force_entity_30120268_catalog.json', 'resources_force_entity_30120269_catalog.json',
             'resources_force_entity_30120271_catalog.json', 'resources_force_entity_30120270_catalog.json',
             'resources_force_entity_30120260_catalog.json', 'resources_force_entity_30120261_catalog.json',
             'resources_force_entity_30502117_catalog.json', 'resources_force_entity_30502118_catalog.json',
             'resources_force_entity_30502111_catalog.json', 'resources_force_entity_30502129_catalog.json',
             'resources_force_entity_30120253_catalog.json', 'resources_force_entity_30120254_catalog.json', 'resources_force_entity_30120255_catalog.json',
             'resources_force_entity_30502112_catalog.json', 'resources_force_entity_30502113_catalog.json',
             'resources_force_entity_30502114_catalog.json', 'resources_force_entity_30502115_catalog.json',
             'resources_force_entity_30120216_catalog.json', 'resources_force_entity_30120214_catalog.json',
             'resources_force_entity_2430013_catalog.json',
             'resources_force_entity_2430003_catalog.json', 'resources_force_entity_2430004_catalog.json',
             'resources_force_entity_2430008_catalog.json', 'resources_force_entity_2430009_catalog.json',
             'resources_force_entity_2430011_catalog.json', 'resources_force_entity_2430012_catalog.json',
             'resources_force_entity_2430007_catalog.json', 'resources_force_entity_2430010_catalog.json',
             'resources_force_entity_30502128_catalog.json', 'resources_force_entity_30502121_catalog.json',
             'resources_force_entity_30502110_catalog.json', 'resources_force_entity_30502138_catalog.json',
             'resources_force_entity_30120273_catalog.json', 'resources_force_entity_30120272_catalog.json',
             'resources_force_entity_30120274_catalog.json', 'resources_force_entity_30120240_catalog.json',
             'resources_force_entity_30502102_catalog.json', 'resources_force_entity_30502105_catalog.json',
             'resources_force_entity_30120278_catalog.json', 'resources_force_entity_30120280_catalog.json',
             'resources_force_entity_30120276_catalog.json', 'resources_force_entity_30120265_catalog.json',
             'resources_force_entity_30120266_catalog.json', 'resources_force_entity_30502123_catalog.json',
             'resources_force_entity_30502133_catalog.json', 'resources_force_entity_30502134_catalog.json')
    data, dialogs, compiled, *entity_rows = [json.loads((HERE / p).read_text('utf-8')) for p in paths]
    entities = {}
    for row in entity_rows:
        entities.setdefault(row['quest_id'], []).append(row)
    result = {}
    for tid, qid in ((115, 45185), (116, 45285), (117, 45485), (118, 45585), (119, 45685), (120, 45885), (121, 45987), (122, 46085), (207, 45001), (209, 45009), (218, 45418), (224, 45216), (225, 45221), (226, 45227), (227, 45229),
                     (229, 46008), (230, 46013), (231, 46018), (232, 46024), (236, 45603), (239, 45618), (241, 45627), (250, 45106), (252, 45115), (257, 45913), (258, 45918), (222, 45206), (265, 45516), (256, 45907), (263, 45505)):
        versions = data['all_quests'][str(qid)]
        if len(versions) != 1:
            raise ValueError('普通势力Quest定义不唯一')
        quest = versions[0]
        attrs = quest['attributes']
        if (attrs != compiled['parents'][str(qid)]['original_attributes']
                or attrs['otherCondition'] != f'return IsWingForceQuestByTaskID({tid})==true'
                or attrs['bValidOr'] != 'false' or attrs['bGiveup'] != 'false'):
            raise ValueError('普通势力任务条件变化')
        for field in ('acceptEvent', 'finishEvent', 'commitEvent', 'q_acceptEvent', 'q_finishEvent', 'q_commitEvent'):
            if attrs[field]:
                raise ValueError('普通势力任务出现未接通的服务端副作用')
        arrays = quest['arrays']
        for name in ('carryItems', 'giveItems', 'giveQuestItems', 'takeItems'):
            if any(int(r['dwItemReward']) for r in arrays[name]):
                raise ValueError('普通势力任务出现未接通的阶段道具')
        if any(int(r['m_nBuffID']) for name in ('carryBuffs', 'giveBuffs') for r in arrays[name]):
            raise ValueError('普通势力任务出现未接通的阶段Buff')
        goals = []
        for row in quest['requests']:
            index = int(row['requestIndex'])
            if index != len(goals) or row['enumGoal'] not in ('QRT_NPC_TALK', 'QRT_ENTER_AREA', 'QRT_TRIG_ENTITY'):
                raise ValueError('普通势力目标契约变化')
            if row['enumGoal'] == 'QRT_TRIG_ENTITY' and (qid not in entities
                    or int(row['dwGoalParam1']) not in {e['entity_id'] for e in entities[qid]} or int(row['nGoalParam2']) <= 0):
                raise ValueError('机关任务必须使用已恢复的原目标')
            if row['finishEvent'] or row['q_finishEvent']:
                raise ValueError('普通势力目标出现未接通副作用')
            chains = [r for r in dialogs['chains'] if r['quest_id'] == qid and r['request_index'] == index]
            if qid in entities:
                chains = [dict(condition=r['raw']['m_szCondition'], npc_template=int(r['raw']['m_nNPCID']))
                          for r in entities[qid][0]['dialog'] if int(r['raw']['m_nArg']) == index]
            if row['enumGoal'] == 'QRT_NPC_TALK':
                if len(chains) != 1 or chains[0]['condition'] or chains[0]['npc_template'] != int(row['dwGoalParam1']):
                    raise ValueError('普通势力对话目标契约变化')
            goals.append(dict(index=index, kind=row['enumGoal'], target=int(row['dwGoalParam1']),
                              area_id=int(row['nGoalParam2']),
                              count=int(row['nGoalParam2']) if row['enumGoal'] == 'QRT_TRIG_ENTITY' else 1))
        steps = []
        for child_id in compiled['parents'][str(qid)]['child_ids']:
            child = compiled['children'][str(child_id)]
            indices = child['authoring_request_indices']
            if (child['parent_quest_id'] != qid or child['group_id'] != 900000 + int(attrs['dwGroupID'])
                    or not child['bAutoAccept'] or not child['bAutoCommit'] or child['bGiveup']
                    or [r['original_request_index'] for r in child['requests']] != indices
                    or [r['local_counter_ordinal'] for r in child['requests']] != list(range(len(indices)))):
                raise ValueError('原桥段编译或计数映射变化')
            steps.append(dict(quest_id=child['quest_id'], group_id=child['group_id'], source_indices=indices))
        if sorted(i for step in steps for i in step['source_indices']) != list(range(len(goals))):
            raise ValueError('原桥段必须完整覆盖当前普通目标')
        entity_points = {}
        for entity in entities.get(qid, ()):
            places = entity['points'] if 'points' in entity else (entity['point'],)
            source_index, = [g['index'] for g in goals if g['kind'] == 'QRT_TRIG_ENTITY' and g['target'] == entity['entity_id']]
            new_points = {str(p['instance_id']): dict(source_index=source_index,
                          hide_seconds=int(entity['entity_raw']['m_iHideTime'])) for p in places}
            if entity_points.keys() & new_points.keys():
                raise ValueError('同一任务的不同机关不能覆盖相同原地图实例')
            entity_points.update(new_points)
        result[str(tid)] = dict(quest_id=qid, group_id=int(attrs['dwGroupID']), entity_points=entity_points,
            min_level=int(attrs['nLevel']), max_level=int(attrs['nMaxLevel']),
            map_id=int(attrs['dwMapIdConditon']), area_id=int(attrs['dwAreaIdCondition']),
            auto_accept=attrs['bAutoAccept'] == 'true', auto_commit=attrs['bAutoCommit'] == 'true',
            goals=goals, rewards=normal(quest),
            steps=steps)
    return dict(schema='offline-original-force-ordinary-v1', tasks=result,
                sources={p: hashlib.sha256((HERE / p).read_bytes()).hexdigest() for p in paths},
                policy='Actual assigned period; original QuestTable PostLoad sequential child prerequisites; dialog uses child ID/source arg, child counters use local ordinal; only primary Quest rewards')


if __name__ == '__main__':
    path = HERE / 'resources_force_ordinary_catalog.json'
    path.write_text(json.dumps(build(), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(path)
