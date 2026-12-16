"""固定原始切片；refresh-parent仅同步父级证据，verify不写文件。"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

CANONICAL = Path(__file__).resolve().parents[1]
WORKSPACE = CANONICAL.parents[1]
TABLE = WORKSPACE/'analysis/server_build/out/tablebin_decomp.bin'
OUTPUT = CANONICAL/'static/story_xueyi_fresh_combat_source_audit.json'
BUFF_IDS = (19014,5004,202101159,20210008,20210009,20210030,8523,3801,3202,2551)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def parse(raw):
    return ET.fromstring(re.sub(rb'\[([A-Za-z][A-Za-z0-9]*)\]',rb'\1',raw))


def main(mode):
    sources = {}
    evidence = []

    def load(relative):
        path = CANONICAL/relative
        raw = path.read_bytes()
        sources[path.relative_to(WORKSPACE).as_posix()] = dict(length=len(raw),sha256=digest(raw))
        return json.loads(raw)

    def record(name,path,offset,length):
        with path.open('rb') as handle:
            handle.seek(offset)
            raw = handle.read(length)
        assert len(raw)==length
        evidence.append(dict(id=name,file=path.relative_to(WORKSPACE).as_posix(),
                             offset=offset,length=length,sha256=digest(raw)))
        return raw

    parent = load('static/story_xueyi_fresh_chain_audit.json')
    assert TABLE.stat().st_size==parent['original_source']['size']==2505141371
    map_ref = parent['original_source']['map_script']
    map_raw = record('map13950',TABLE,map_ref['offset'],map_ref['length'])
    assert digest(map_raw)==map_ref['sha256']
    map_row = parse(map_raw)
    enter = map_row.find('./EnterMapFunc/NewObj/QSCompiledExpression/mCommands/mCommands')
    enter_actions = [dict(action=a.attrib,params={p.get('mName'):p.get('mValue')
                     for p in a.findall('./mParams/mParams')})
                     for a in enter.findall('./mAction/mAction')]
    added = [a for a in enter_actions if a['action']['mName']=='AddBuff']
    ids = [int(a['params']['sBuffID'])for a in added]
    assert ids==[19014,5004,202101159,20210008,20210009,20210030]
    symbols = re.findall(r'AddBuff\(EventSource,EventSource,([^,]+),0\)',map_row.get('EnterMap'))
    assert len(symbols)==len(ids)==6
    bindings = [dict(symbol=s,buff_id=i,compiled_params=a['params'])
                for s,i,a in zip(symbols,ids,added,strict=True)]
    leave = [dict(action=a.get('mName'),params={p.get('mName'):p.get('mValue')
             for p in a.findall('./mParams/mParams')})
             for a in map_row.findall('./LeaveMapFunc/NewObj/QSCompiledExpression/mCommands/mCommands/mAction/mAction')]

    quests = []
    for ref in parent['original_source']['quest_rows']:
        raw = record(f'quest{ref["quest"]}',TABLE,ref['offset'],ref['length'])
        assert digest(raw)==ref['sha256']
        row = parse(raw)
        quests.append(dict(quest=ref['quest'],attributes={k:v for k,v in row.attrib.items()
                          if k in ('nExpReward','nRewardLevel','acceptEvent','finishEvent','commitEvent')},
                          children=[n.attrib for n in row.findall('./vecQiaoduan/vecQiaoduan')]))
    assert all(q['attributes']['nExpReward']=='0'for q in quests)

    init_raw = record('role_runtime_config',TABLE,1785861818,990)
    init = parse(init_raw).find('.//mRoleInit')
    assert init.attrib==dict(nLevel='1',nMapId='10001',nXueyiMapId='13950')
    newbie_raw = record('newbie_award_table',TABLE,1068657875,45115)
    newbie_rows = [r for r in parse(newbie_raw).iter('m_Items')if r.get('nCareer')is not None]
    newbie, = [r for r in newbie_rows if r.get('nCareer')=='11']
    arrays = {r.tag:[int(n.get('v'))for n in r]for r in newbie}
    assert arrays['dwBodyItemID1Array']==[7301001,7302001,7304001,7305001,7308001]
    assert arrays['dwSkillIDArray'][0]==11141018
    quick_raw = record('quick_level_up_xueyi',TABLE,1876915109,89994)
    quick = [n.attrib for n in parse(quick_raw).iter('m_Items')if n.get('iId')]
    assert len(quick)==155 and all(n['Career']=='AC_XUEYI'for n in quick)
    opening_ids = {2700,2661,2662,2663,2664,16822,16816,16817,16818,16819,13950}
    quick_links = [n for n in quick if any(int(v)in opening_ids
                   for key in ('iEventId','iPlotId')if key in n
                   for v in n[key].split(';')if v)]
    assert not quick_links

    npc_raw = record('npc10160019',TABLE,52059094,4998)
    npc = parse(npc_raw)
    npc_actions = [dict(action=a.get('mName'),params={p.get('mName'):p.get('mValue')
                   for p in a.findall('./mParams/mParams')})for a in npc.findall('.//mAction/mAction')]
    assert npc.get('nLevel')=='120'and npc.get('nMAX_HP')=='35000'
    assert npc_actions[0]['params']['sBuffID']=='2551'

    buffs = load('static/combat/shared_buff_resources.json')
    membership = {r['id']:(i,r)for i,r in enumerate(buffs['membership_index'])}
    buff_rows = []
    for bid in BUFF_IDS:
        index,member = membership[bid]
        definition = buffs['definitions'].get(str(bid))
        functions = []
        if definition is not None:
            assert digest(bytes.fromhex(definition['raw_hex']))==definition['raw_sha256']
            functions = [dict(function=fn,frames=[dict(conditions=[
                dict(operation=o['operation_name'],arguments=[v['value']for v in o['arguments']])
                for o in frame['conditions']],operations=[
                dict(operation=o['operation_name'],arguments=[v['value']for v in o['arguments']])
                for o in frame['operations']])for frame in body['frames']])
                for fn,body in definition['functions'].items()if body['frames']]
        buff_rows.append(dict(id=bid,membership=member,membership_json_pointer=f'/membership_index/{index}',
                         definition_present=definition is not None,
                         definition_json_pointer=f'/definitions/{bid}'if definition is not None else None,
                         raw_sha256=definition['raw_sha256']if definition is not None else None,
                         retained_functions=functions))
    assert [r['id']for r in buff_rows if r['definition_present']]==[19014,20210009]
    opaque = record('packed_buff_header_example',TABLE,19067699,64)
    assert opaque.startswith(b'\x0bstBuffTable')
    fallback_raw = record('legacy_plain_buff_object',TABLE,782914059,51945)
    fallback = parse(fallback_raw)
    fallback_ids = [int(n.get('dwBuffID'))for n in fallback.iter('m_vecBuff')if n.get('dwBuffID')]
    assert not set(fallback_ids)&set(BUFF_IDS)

    attr_path = CANONICAL/'static/attr_level_original.xml'
    level_raw = record('xueyi_level1_attributes',attr_path,5430204,2413)
    level = parse(level_raw)
    assert (level.get('Id'),level.get('career'),level.get('level'),level.get('addi_attr_id'))==('12001','AC_XUEYI','1','3101')
    additional = load('static/xinfa/additional_attribute_rows.json')
    additional_index,additional_row = next((i,r)for i,r in enumerate(additional)if r['id']==3101)
    equipment = load('static/careers/equipment_profiles.json')['profiles']['11']
    item_catalog = load('static/equipment/catalog.json')
    items = {str(i):{k:r[k]for k in ('id','name','allowed_slots','level_min','property1','property2','property3','raw_sha256')}
             for i in arrays['dwBodyItemID1Array']for r in [item_catalog['items'][str(i)]]}
    assert all(r['property1']==r['property2']==r['property3']==0 for r in items.values())
    runtime_profile = load('static/careers/career_runtime_profiles.json')['profiles']['11']
    basic, = [r for r in runtime_profile['resources']['rows']if r['id']==11141018]
    skills = arrays['dwSkillIDArray']
    skills_missing = sorted(set(skills)-set(runtime_profile['skills']))
    report = dict(
        schema='story-xueyi-fresh-combat-source-audit-v1',date='2026-11-25',
        workspace=str(WORKSPACE),canonical=str(CANONICAL),
        path_convention='file和sources键相对于workspace；offset零基原始字节偏移；JSON pointer相对所引用JSON。',
        scope='仅已有tablebin固定切片及已保存JSON/XML；无外网、连接、游戏启动/注入或角色/存档操作。',
        observation=dict(parent_source='analysis/codex_takeover/static/story_xueyi_fresh_chain_audit.json',
            coverage=parent['coverage'],history=parent['investigation_history'],test=parent['test'],
            validation_history=parent['validation_history'],
            attribution='父级已执行结果，本任务未重跑；16次HP35000→34974只证明已有伤害及未完成不推进，128次未击败不构成生产缺陷或定因。'),
        map_entry=dict(map_id=13950,evidence='map13950',condition=[n.attrib for n in enter.findall('./mCondition/mCondition')],
            bindings=bindings,leave_actions=leave,
            boundary='编译动作证明数值ID/参数，不证明原服务器执行时机、None语义、persist=0寿命或属性增幅。'),
        quest_hooks=dict(evidence=[f'quest{q["quest"]}'for q in quests],rows=quests,
            actor_add_buff_calls=[dict(quest=2700,buff_id=8523,second_argument=3),
                                 dict(quest=16816,buff_id=3801,second_argument=10),
                                 dict(quest=16816,buff_id=3202,second_argument=10)],
            boundary='5原父Quest行阅历均0；ActorAddBuff第二参数保留原值，不将其解释成未核实的成长或永久加成。'),
        role_start=dict(evidence='role_runtime_config',role_init=init.attrib,
            xueyi_position=init.find('mXueyiInitPos').attrib,
            level1_evidence='xueyi_level1_attributes',level1_attributes=level.attrib,
            additional_source='analysis/codex_takeover/static/xinfa/additional_attribute_rows.json',
            additional_pointer=f'/{additional_index}',additional_3101=additional_row,
            conclusion='原起始等级明确为1；等级属性行12001及additional3101可证，不支持因NPC120级而给新角色升级。'),
        newbie_award=dict(evidence='newbie_award_table',actual_career_rows=len(newbie_rows),
            row_attributes=newbie.attrib,arrays=arrays,
            current_equipment_projection=equipment['equipment'],current_runtime_skills=runtime_profile['skills'],
            starter_skills_absent_from_runtime_list=skills_missing,items=items,
            boundary='原数组5件/30个技能条目不等于已核实自动穿戴5件或所有技能均为可释放战斗技能。现投影装备只取主副武器；3件衣装property1/2/3均0，不能据差异认定缺少攻击属性。'),
        basic_attack=dict(source='analysis/codex_takeover/static/careers/career_runtime_profiles.json',
            root=11141018,subskills=basic['subSkills']['values'],
            boundary='根节点存在子技能分派，根行零伤害系数不能作为无伤害缺陷；本次未重算正式伤害链。'),
        quick_level_up=dict(evidence='quick_level_up_xueyi',row_count=len(quick),
            first_rows=quick[:3],opening_event_or_plot_matches=quick_links,
            boundary='只核对雪衣专表155行event/plot字段，无开场链直接关联；未证明原服务端没有其他成长入口，未展开奖励或其他门派。'),
        npc=dict(evidence='npc10160019',attributes=npc.attrib,born_actions=npc_actions,
            boundary='BornEvent给自身2551，符号ReduceSkillDamage2不证明具体减伤比例；未恢复2551完整效果与当前运行时应用状态。'),
        buffs=dict(source='analysis/codex_takeover/static/combat/shared_buff_resources.json',
            rows=buff_rows,plain_fallback_evidence='legacy_plain_buff_object',plain_fallback_ids=fallback_ids,
            packed_example_evidence='packed_buff_header_example',
            boundary='历史membership证明这些ID在该快照表内，不能代替完整定义或实际活动Buff。19014保存的函数均空；20210009仅所保存SkillOut条件/BlockEvent可证，不据名字补伤害增益。packed示例只证明有不透明stBuffTable载体，未把任何目标ID绑定到该示例。'),
        decision=dict(production_cause_determined=False,production_patch_supported=False,production_modified=False,
            original_start_level_recovered=True,map_symbol_numeric_bindings_recovered=True,
            tutorial_damage_or_growth_amount_recovered=False,
            conclusion='已核实lv1起始、5件新手物品/技能数组、地图6个Buff ID及NPC2551入口；尚无可据以修改伤害或成长数值的完整效果和服务端执行证据。'),
        missing_sources=[
            '5004、202101159、20210008、20210030、8523、3801、3202、2551的完整Buff定义/服务端Add、Persist、DamageOut/In及属性/技能回调；现有membership有ID，完整效果快照缺行。',
            '目标packed Buff记录的可定位对象边界、解码契约及ID到记录的绑定；旧明文Buff对象不含目标ID，不能把不透明示例当作已定位效果。',
            'Map EnterMap/ActorAddBuff在原服务器的实际执行、None条件、持续期/层数/移除语义，以及16819 bits4时实际Buff/属性状态。',
            'NewbieAward雪衣行在原服务器如何发放/穿戴、技能授予及与后续成长/教学状态关联；配置列表本身不证明已执行授予。',
            'NPC2551效果、NPC受伤增强bSufferDmgEnhance与场景参数的服务端消费者；不能据名称或存活次数修正伤害、等级、HP或防御。'],
        bounded_search=dict(artifact='analysis/server_build/out/tablebin_decomp.bin',
            method='首次仅对已知符号、精确Buff XML属性/指定表名作字节检索；后续固定切片回读。未枚举磁盘/全仓内容、未解包全量归档。',
            negative_plain_buff_attribute_ids=[5004,202101159,20210008,20210030,8523,3801,3202,2551],
            negative_scope='原tablebin中dwBuffID=精确数字的明文检索；不代表packed中不存在。',
            snapshot_scope=['static/combat/shared_buff_resources.json','common_buff_recovery_part1/part2及entry_buff_conditions的精确id检查'],
            stop='已有源足以恢复起始契约及symbol→ID；完整目标Buff效果缺源后停止，不扩大或重试连接。'),
        sources=sources,evidence=evidence,
        validation=dict(raw_slices_read_and_hashed=True,parent_quest_and_map_hashes_verified=True,
            compiled_symbol_bindings_checked=True,role_start_and_newbie_arrays_checked=True,
            buff_membership_and_saved_definition_hashes_checked=True,json_roundtrip_checked=True,
            runtime_test_executed_here=False,parent_test_modified=False,production_modified=False,shared_progress_modified=False))
    encoded = json.dumps(report,ensure_ascii=False,indent=2)+'\n'
    assert json.loads(encoded)==report
    if mode=='build':
        with OUTPUT.open('x',encoding='utf8',newline='\n')as handle:
            handle.write(encoded)
        assert json.loads(OUTPUT.read_bytes())==report
    elif mode=='refresh-parent':
        stored = json.loads(OUTPUT.read_bytes())
        comparison = json.loads(encoded)
        parent_key = 'analysis/codex_takeover/static/story_xueyi_fresh_chain_audit.json'
        for value in (stored,comparison):
            del value['observation']
            del value['sources'][parent_key]
        assert stored==comparison,'Refresh must change only parent observation and its source hash'
        OUTPUT.write_text(encoded,encoding='utf8',newline='\n')
        assert json.loads(OUTPUT.read_bytes())==report
    else:
        stored = json.loads(OUTPUT.read_bytes())
        assert stored==report,'Source or audit differs from fixed read-only reconstruction'
    print(json.dumps(dict(mode=mode,output=str(OUTPUT),evidence_ranges=len(evidence),
          source_files=len(sources),json_sha256=digest(OUTPUT.read_bytes()),checks='passed'),ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=('build','verify','refresh-parent'))
    main(parser.parse_args().mode)
