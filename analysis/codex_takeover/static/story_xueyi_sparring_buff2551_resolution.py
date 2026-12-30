"""NPC10160019出生Buff2551的固定原包离线恢复；只写本专项JSON。"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import story_xueyi_tutorial_buff_resolution as decoder

OUT = HERE/'story_xueyi_sparring_buff2551_resolution.json'
MST = 'Data.Table.BuffLogical.BuffLogicalMST'
TARGET = 2551


def build_report():
    sources = {}
    root = decoder.carrier.ROOT

    def saved(relative):
        path = HERE.parent/relative
        raw = path.read_bytes()
        sources[path.relative_to(root).as_posix()] = dict(size=len(raw),sha256=decoder.sha(raw))
        return json.loads(raw)

    prior = saved('static/story_xueyi_tutorial_buff_resolution.json')
    source = saved('static/story_xueyi_fresh_combat_source_audit.json')
    parent = saved('static/story_xueyi_fresh_chain_audit.json')
    parent_key = 'analysis/codex_takeover/static/story_xueyi_fresh_chain_audit.json'
    assert sources[parent_key]['sha256']=='731831f4cd3e166258d91bba7e75916a2ecdfaa5c5314090f178541464860bc5'
    assert source['sources'][parent_key]['sha256']==sources[parent_key]['sha256']
    assert source['observation']['test']==parent['test']
    assert source['observation']['validation_history']==parent['validation_history']
    assert [v['seconds']for v in parent['validation_history'][:2]]==[26.481,154.485]
    for name,path in (('current_disk_client',decoder.carrier.proof.native.EXE_PATH),
                      ('historical_client_text',decoder.carrier.proof.native.DUMP_PATH),
                      ('historical_client_map',decoder.carrier.proof.native.MAP_PATH)):
        with path.open('rb') as handle:
            digest = hashlib.file_digest(handle,'sha256').hexdigest()
        assert digest==prior['sources'][name]['sha256'],name
        sources[name] = dict(file=path.relative_to(root).as_posix(),size=path.stat().st_size,sha256=digest)
    sources['historical_client_text']['address_mapping'] = decoder.carrier.proof.native.MAP
    for path in (Path(__file__),Path(decoder.__file__),HERE/'cloud_mechanism1753_resource_resolution.py',
                 HERE/'cloud_mechanism1753_extract.py',HERE/'current_listen_static.py',
                 HERE/'mall/decode_common_reward_ptt_20261112.py'):
        raw = path.read_bytes()
        sources[path.relative_to(root).as_posix()] = dict(size=len(raw),sha256=decoder.sha(raw))

    npc_evidence, = [r for r in source['evidence']if r['id']=='npc10160019']
    with (root/npc_evidence['file']).open('rb') as handle:
        handle.seek(npc_evidence['offset'])
        npc_raw = handle.read(npc_evidence['length'])
    assert len(npc_raw)==npc_evidence['length'] and decoder.sha(npc_raw)==npc_evidence['sha256']
    npc = ET.fromstring(re.sub(rb'\[([A-Za-z][A-Za-z0-9]*)\]',rb'\1',npc_raw))
    assert npc.attrib==source['npc']['attributes']
    assert npc.get('dwNpcID')=='10160019'
    command, = npc.findall('./BornEventFunc/NewObj/QSCompiledExpression/mCommands/mCommands')
    conditions = [r.attrib for r in command.findall('./mCondition/mCondition')]
    actions = [dict(action=r.attrib,parameters=[p.attrib for p in r.findall('./mParams/mParams')])
               for r in command.findall('./mAction/mAction')]
    assert conditions==[dict(mName='None',mHandleType='EHT_Handle')]
    assert [a['action']['mName']for a in actions]==['AddBuff','CastSkill']
    params = {p['mName']:p['mValue']for p in actions[0]['parameters']}
    assert params==dict(enSource='EventSource',enTarget='EventSource',sBuffID='2551',
        sPersistTime='-1',sAddLayer='1',nByLevel='0',nResetTime='1',nDynamicLayer='None')
    symbol, = re.findall(r'AddBuff\(EventSource,EventSource,([A-Za-z0-9_]+),-1\)',npc.get('BornEvent'))
    assert symbol=='BUFF_MST_ReduceSkillDamage2'
    named_ranges = []
    for name,needle in (('born_text',b'BornEvent="'),('born_compiled',b'<BornEventFunc ')):
        start = npc_raw.index(needle)
        end = (npc_raw.index(b'"',start+len(needle))+1 if name=='born_text'
               else npc_raw.index(b'</BornEventFunc>',start)+len(b'</BornEventFunc>'))
        raw = npc_raw[start:end]
        named_ranges.append(dict(id=name,file=npc_evidence['file'],offset=npc_evidence['offset']+start,
            length=len(raw),sha256=decoder.sha(raw),raw_utf8=raw.decode('utf8')))

    fields = decoder.schema()
    assert fields==prior['native_schema']['fields']
    native_ranges = []
    for row in prior['native_schema']['evidence']:
        if row['id']=='buff_registration':
            raw = decoder.carrier.proof.native.rd(int(row['va'],16),row['size'])
            assert decoder.sha(raw)==row['sha256'] and raw.hex()==row['bytes']
            native_ranges.append({k:v for k,v in row.items()if k!='instructions'})
    assert len(native_ranges)==1
    index,index_metadata = decoder.carrier.read_index('SFC/TableBin.sfc')
    index_metadata['file'] = 'SFC/TableBin.sfc'
    del index_metadata['path']
    assert index_metadata['index_sha256']==prior['archive']['index_sha256']
    manifest = prior['root_manifest']
    current_manifest,manifest_raw = decoder.carrier.resource('SFC/TableBin.sfc',index,manifest['path'])
    assert current_manifest['encoded_sha256']==manifest['encoded_sha256']
    assert MST in manifest['references']
    mst_reference = ('<mRefTable [RefObj]="'+MST+'"/>').encode('ascii')
    manifest_offset = manifest_raw.index(mst_reference)
    resources = []
    decoder.TARGETS = (TARGET,)
    for logical in (MST,decoder.RETAIL):
        ref,encoded = decoder.carrier.resource('SFC/TableBin.sfc',index,decoder.carrier.resolve(logical,True))
        plain,envelope = decoder.unwrap(encoded)
        parsed = decoder.parse_table(plain,fields)
        assert parsed['tail']['logical_name']==logical
        assert parsed['row_count']==(507 if logical==MST else 23697)
        target, = parsed['target_rows']
        assert target['fields']['dwBuffID']==target['fields']['Group']==TARGET
        assert target['plain_length']==111
        resources.append(dict(logical=logical,resource=ref,envelope=envelope,parsed=parsed))
    split,retail = [r['parsed']['target_rows'][0]for r in resources]
    assert split['raw_hex']==retail['raw_hex']
    assert split['sha256']==retail['sha256']=='f025a3e505aac969d7597992f07eb9b91c8d513a5c3486ff9739517e41d051da'
    assert (split['plain_offset'],retail['plain_offset'])==(69179,1246886)
    slots = [f['name']for f in fields if f['kind']=='qs']
    assert len(fields)==34 and len(slots)==9
    assert all(split['fields'][name]==dict(kind='None')for name in slots)
    assert split['fields']['dwBehaviorID']==0 and split['fields']['Param']==0
    xml_lookups = []
    fallback_indexes = []
    xml_path = decoder.carrier.resolve(MST,False)
    for archive in ('SFC/TableBin.sfc','SFC/Common.sfc','Cache/otherbin.sfc'):
        lookup_index = index
        if archive!='SFC/TableBin.sfc':
            lookup_index,metadata = decoder.carrier.read_index(archive)
            metadata['file'] = archive
            del metadata['path']
            fallback_indexes.append(metadata)
        reference,raw = decoder.carrier.resource(archive,lookup_index,xml_path)
        assert raw is None
        xml_lookups.append(reference)

    return dict(schema='story-xueyi-sparring-buff2551-resolution-v1',date='2026-11-26',
        workspace=root.as_posix(),canonical=HERE.parent.as_posix(),
        path_convention='file及sources路径键相对于workspace；archive_offset为原SFC零基偏移；plain_offset为对应解密载体内零基偏移；evidence.offset为指定原文件零基偏移。',
        decision=dict(full_client_stBuff_record_recovered=True,original_combat_effect_recovered=False,
            buff_recipient_recovered=True,damage_direction_recovered=False,damage_formula_recovered=False,
            production_cause_determined=False,production_patch_supported=False,
            conclusion='2551在MST及Retail原行完全一致：34字段、九QS槽均None、dwBehaviorID=0。BornEvent明确给出生NPC自身2551，持续原参数-1。未恢复伤害方向和公式，不能断言只改NPC出伤、改NPC入伤或据此修改fresh伤害。'),
        sources=sources,
        source_probe_alignment=dict(source='analysis/codex_takeover/static/story_xueyi_fresh_combat_source_audit.json',
            parent_file=parent_key,parent_sha256=sources[parent_key]['sha256'],aligned=True,
            validation_history_preserved=True,history_entries=len(parent['validation_history']),
            current_retained_tests=parent['test']['tests'],parent_tests_rerun=False),
        npc_birth=dict(id=10160019,symbol=npc.get('dwNpcIDName'),name=npc.get('szName'),
            original_evidence=npc_evidence,focused_evidence=named_ranges,
            born_text=npc.get('BornEvent'),conditions=conditions,actions=actions,
            buff_symbol=symbol,buff_id=TARGET,addbuff_parameters=params,
            target_semantics='出生事件的enSource与enTarget均为EventSource，静态调用将Buff给出生NPC自身；未在本轮执行出生回调或观测实际Buff。',
            parameter_boundary='-1、1、0、1、None保留原编译参数；没有原服务器生命周期/动态层处理证据，不把-1解释成已验证的永久效果。',
            adjacent_action='CastSkill(EventSource,EventSource,1700,0,nByLevel=0)独立于AddBuff；不是2551的dwBehaviorID引用。'),
        archive=index_metadata,root_manifest_binding=dict(resource=current_manifest,
            reference=MST,encoded_offset=manifest_offset,reference_bytes=mst_reference.decode('ascii'),
            reference_sha256=decoder.sha(mst_reference)),resources=resources,
        native_schema=dict(source='analysis/codex_takeover/static/story_xueyi_tutorial_buff_resolution.json',
            pointer='/native_schema',field_count=34,fields=fields,qs_slots=slots,registration_evidence=native_ranges),
        cross_carrier_comparison=dict(raw_rows_identical=True,row_length=111,sha256=split['sha256'],
            mst_row_ordinal=split['ordinal'],retail_row_ordinal=retail['ordinal']),
        behavior_reference=dict(field='dwBehaviorID',value=0,
            mst_field_range=split['field_ranges']['dwBehaviorID'],retail_field_range=retail['field_ranges']['dwBehaviorID'],
            nonzero_reference_found=False,behavior_table_lookup_performed=False,
            reason='原字段为0，没有从此行指向非零BuffBehavior的证据；不将Buff ID2551或相邻CastSkill1700冒充行为ID。'),
        damage_contract=dict(recipient='NPC10160019 / BornEvent.EventSource',
            symbol_kind='BUFF_MST_ReduceSkillDamage2是原脚本的Buff符号；编译动作mName为AddBuff，没有ReduceSkillDamage2调用体。',
            target_and_damage_direction_are_separate=True,
            outgoing_npc_damage=dict(status='unknown',source_operation=None,parameters=None),
            incoming_npc_damage=dict(status='unknown',source_operation=None,parameters=None),
            only_outgoing_npc_damage_proven=False,
            qs_evidence='九个已注册QS槽均为None；行中没有可识别的伤害操作、目标选择或减伤系数。',
            field_boundary='Param=0、dwBehaviorID=0、Category1..4=0、CategoryArray=[]、MaxStack=0均为原值；不推导伤害比例、无限层数或不存在服务器硬编码消费者。',
            separate_npc_state=dict(bSufferDmgEnhance=npc.get('bSufferDmgEnhance'),iDmgEnhanceEnvId=npc.get('iDmgEnhanceEnvId'),
                scope='NPC原行的独立字段，不是2551的已恢复效果或参数，本轮未追消费者。')),
        missing_sources=[
            '原服务器Buff2551的伤害事件定义或按ID读取状态的消费者：需明确挂载角色是伤害源还是承受者、触发事件、受影响技能/伤害类型及减伤公式。',
            '原服务器AddBuff生命周期与None条件解释，以及出生NPC实际2551活动状态；现有源仅证明出生调用配置。',
            '原服务器NPC伤害增强字段与场景参数的计算链，以及fresh角色实际伤害输入；当前2551空QS记录不足以解释低伤害。'],
        bounded_search=dict(positive_carriers=[MST,decoder.RETAIL],
            exact_uncached_xml_path=xml_path,exact_xml_lookups=xml_lookups,fallback_archive_indexes=fallback_indexes,
            coverage='只读取已知NPC原切片、三个已知归档索引/指定键、完整消费MST507行与Retail23697行；保存两条2551原行。其他归档仅检查同一精确XML键。',
            stop='两原行一致且没有非零行为引用；指定原XML三处缺失，已将原服务器方向/公式缺口交付，不增加其他表/ID/归档/运行时搜索。'),
        validation=dict(source_probe_parent_hash_and_history_checked=True,npc_original_slice_hash_checked=True,
            born_symbol_to_numeric_binding_checked=True,all_34_fields_and_9_qs_slots_checked=True,
            all_507_and_23697_rows_and_tails_consumed=True,mst_retail_row_bytes_identical=True,
            native_source_identities_and_registration_hashes_checked=True,
            pkcs7_and_cbc_reencrypt_checked=True,signature_verified=False,schema_hash_independently_recomputed=False,
            json_roundtrip_checked=True,runtime_tests_executed=False,parent_tests_rerun=False,
            production_modified=False,parent_tests_modified=False,shared_progress_modified=False))


def main(mode):
    report = build_report()
    encoded = json.dumps(report,ensure_ascii=False,indent=2)+'\n'
    assert json.loads(encoded)==report
    if mode=='build':
        with OUT.open('x',encoding='utf8',newline='\n')as handle:
            handle.write(encoded)
    assert json.loads(OUT.read_bytes())==report,'专项JSON或来源已变化'
    print(json.dumps(dict(mode=mode,output=str(OUT),sha256=decoder.sha(OUT.read_bytes()),
        rows_consumed=[r['parsed']['row_count']for r in report['resources']],
        target_rows=2,checks='passed'),ensure_ascii=False))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode',choices=('build','verify'),nargs='?',default='verify')
    main(parser.parse_args().mode)
