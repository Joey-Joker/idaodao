"""复现保存的QuestTable 4D14A20/4D14C40展开规则；只写静态契约。"""
from pathlib import Path
import hashlib
import json
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent


def main():
    original = json.loads((HERE / 'resources_force_minimal_contract.json').read_text('utf-8'))
    inputs = {int(t['quest']['attributes']['dwQuestID']): t['quest']['source']['file']
              for t in original['selected_tasks']}
    inputs[45485] = 'tables_force_quest_source_1026843079.xml'
    inputs[45885] = 'tables_force_quest_source_1026952441.xml'
    inputs[45627] = 'tables_force_quest_source_2349262405.xml'
    inputs[45603] = 'tables_force_quest_source_2349262405.xml'
    inputs[45216] = 'tables_force_quest_source_1254908312.xml'
    inputs[45221] = 'tables_force_quest_source_1254908312.xml'
    inputs[45106] = 'tables_force_quest_source_1255097943.xml'
    inputs[45913] = 'tables_force_quest_source_386635175.xml'
    inputs[45618] = 'tables_force_quest_source_2349262405.xml'
    inputs[45418] = 'tables_force_quest_source_2349353442.xml'
    inputs[46008] = 'tables_force_quest_source_386424747.xml'
    inputs[46013] = 'tables_force_quest_source_386424747.xml'
    inputs[45009] = 'tables_force_quest_source_1255004496.xml'
    inputs[45987] = 'tables_force_quest_source_1026982138.xml'
    inputs[45285] = 'tables_force_quest_source_1026796724.xml'
    inputs[45685] = 'tables_force_quest_source_1026904245.xml'
    inputs[46085] = 'tables_force_quest_source_1027014391.xml'
    inputs[45185] = 'tables_force_quest_source_1026765945.xml'
    inputs[45585] = 'tables_force_quest_source_1026873329.xml'
    inputs[46018] = 'tables_force_quest_source_386424747.xml'
    inputs[46024] = 'tables_force_quest_source_386424747.xml'
    inputs[45229] = 'tables_force_quest_source_1254908312.xml'
    inputs[45918] = 'tables_force_quest_source_386635175.xml'
    inputs[45206] = 'tables_force_quest_source_1254908312.xml'
    inputs[45516] = 'tables_force_quest_source_2349446138.xml'
    inputs[45907] = 'tables_force_quest_source_386635175.xml'
    inputs[45505] = 'tables_force_quest_source_2349446138.xml'
    parents, children, sources = {}, {}, []
    for qid, file in inputs.items():
        path = HERE / file
        raw = path.read_bytes()
        tree = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
        quest, = [n for n in tree.iter('mQuests') if n.attrib.get('dwQuestID') == str(qid)]
        source_requests = [dict(n.attrib) for n in quest.iter('request') if 'requestIndex' in n.attrib]
        stages = [n for n in quest.iter('vecQiaoduan') if 'nID' in n.attrib]
        group = int(quest.attrib['dwGroupID'])
        child_group = group + 900000
        ids = [int(n.attrib['nID']) for n in stages]
        main_requests = []
        for ordinal, node in enumerate(stages):
            a = dict(node.attrib)
            cid = int(a['nID'])
            indices = [int(n.attrib['v']) for n in node.iter('vecRequestIndex') if 'v' in n.attrib]
            assert all(0 <= i < len(source_requests) for i in indices)
            requests = []
            for local, index in enumerate(indices):
                req = source_requests[index]
                assert int(req['requestIndex']) == index
                requests.append(dict(local_counter_ordinal=local, original_request_index=index,
                                     dialog_wire_arg=index, raw=dict(req)))
            child = dict(quest_id=cid, parent_quest_id=qid, group_id=child_group, stage_ordinal=ordinal,
                         raw_qiaoduan=a, authoring_request_indices=indices, requests=requests,
                         bAutoAccept=True, bAutoCommit=True, bGiveup=False, bShare=False, bValidOr=False,
                         internal_flag_61a=1,
                         nRelatedHuiMuId=qid,
                         conditions=dict(nMinLevel=0, nLevel=0, nMaxLevel=0,
                                         otherCondition='', dwMapIdConditon=0, dwAreaIdCondition=0,
                                         dwForwardAcceptQuestsIdArray=[],
                                         dwForwardQuestsIdArray=[] if ordinal == 0 else [ids[ordinal-1]],
                                         dwForwardUnAcceptQuestsIdArray=[], dwAnyForwardQuestsIdArray=[],
                                         dwForwardAcceptNoCommitQuestsIdArray=[qid] if ordinal == 0 else []),
                         metadata=dict(dwGroupID=child_group, szStepName=a['szName'], szStepDialog=a['szDesc'],
                                       miDifficultyLevelId=int(a['miDifficultyLevelId'])),
                         events=dict(acceptEvent=a['acceptEvent'], q_acceptEvent=a['q_acceptEvent'],
                                     commitEvent=a['finishEvent'], finishEventClient=a.get('finishEventClient', ''),
                                     q_commitEvent=a['q_finishEvent']),
                         rewards=dict(all_scalar_rewards=0, regular_items=[], optional_items=[],
                                      source='fresh E7C2E0 default row; parent rewards are not copied'),
                         source_model='fresh row, then only writes enumerated by4D15092..4D1527B; not parent clone')
            children[str(cid)] = child
            main_requests.append(dict(local_counter_ordinal=ordinal, enumGoal='QRT_COMPLETE_QUEST', goal_type=19,
                                      dwGoalParam1=cid, nGoalParam2=1, nGoalParam3=0, nGoalParam4=0,
                                      counter_semantics='child committed boolean; source2454330 checks child runtime state4'))
        parents[str(qid)] = dict(quest_id=qid, original_group_id=group, child_group_id=child_group,
                                original_attributes=dict(quest.attrib), original_requests=source_requests,
                                generated_requests=main_requests, child_ids=ids,
                                rewards='original parent fields remain unchanged; settle once at parent commit',
                                vecQiaoduan_preserved=True,
                                synthetic_group=dict(group_id=child_group, enumGroupType=1,
                                                     enumGroupType_name='QUEST_TYPE_SEQUENCE',
                                                     enumGroupStoryType=2, enumGroupStoryType_name='QUEST_STORY_TYPE_TEMP',
                                                     source='E7CCF0 default group plus4D14CFA/D01/D0C writes',
                                                     group_committed_mask='must not index fixed256B mask using synthetic900000+ ID',
                                                     bAutoAcceptQuestGroup=False, bForceQuest=False, bSeqRepeatable=False,
                                                     bRepeatable=True, bRepeatableInPeriod=True,
                                                     explicit_GroupInst_requirement='not needed to create runtime group: ctor2F76EA0 traverses flat+90 and2F76FAA calls2F77BF0 for every source group',
                                                     group_runtime_evidence='resources_force_qiaoduan_group_consumer_code.txt'))
        sources.append(dict(file=file, sha256=hashlib.sha256(raw).hexdigest(), parent_quest_id=qid))
    assert len(parents) == 30 and len(children) == 101
    assert children['45117']['authoring_request_indices'] == [1, 2]
    assert children['45006']['requests'][0]['dialog_wire_arg'] == 4
    assert all(c['bAutoAccept'] and c['bAutoCommit'] for c in children.values())
    doc = dict(schema='original-questtable-qiaoduan-compiled-v1', parents=parents, children=children, sources=sources,
               loader=dict(type_descriptor='64933F0 QuestTable', primary_vtable='53EB960',
                           postload='vtable+148=4D156B0 ->4D14600 ->4D14A20 ->4D14C40',
                           flatten='4D14600: source groups+78/group.mQuests+F8 ->QuestTable+90, stride670',
                           append='4D15266 child->syntheticGroup.mQuests;4D1527B child->temporary vector;4D14B78->flat+90',
                           runtime='24498A0 constructs runtime object for every final flat+90 ID'),
               evidence=['resources_force_questtable_postload_code.txt', 'resources_force_questtable_reflection_code.txt',
                         'resources_force_quest_reflection_fields.json'],
               corrections=['Supersedes earlier unresolved bridge-index conclusions inresources_force_qiaoduan_initialization_findings.md.',
                            'All29 selected parents with nonempty vecQiaoduan are expanded; earlier main-direct-counter sufficiency claim is withdrawn.',
                            'Source requestIndex is preserved by whole-request copy; counter ordinal and dialog wire arg are separate.'],
               scope='static model and native code evidence only; no server or user save edits')
    (HERE / 'resources_qiaoduan_compiled_catalog.json').write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(dict(parents=len(parents), children=len(children), parent_children={k: v['child_ids'] for k, v in parents.items()}), ensure_ascii=False))


if __name__ == '__main__':
    main()
