"""雪衣教学Buff固定原包解析；只写本专项JSON。"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import xml.etree.ElementTree as ET

from Crypto.Cipher import AES

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cloud_mechanism1753_resource_resolution as carrier
from decode_common_reward_ptt_20261112 import Reader

OUT = HERE/'story_xueyi_tutorial_buff_resolution.json'
TARGETS = (202101159, 5004)
ADDITIONAL_TARGETS = (19014,20210008,20210009,20210030,8523,3801,3202,2551)
SPLIT = 'Data.Table.BuffLogical.BuffLogical_FYJQ_Player'
RETAIL = 'Data.Table.BuffLogical_Retail'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def unwrap(raw):
    prefix = b'\x0bstBuffTable'
    assert raw.startswith(prefix)
    ciphertext = raw[len(prefix)+384:]
    expected = (prefix+prefix)[:16]
    iv = bytes(a^b for a,b in zip(AES.new(bytes.fromhex('ff1225f177f19236f266af72abf355bf'),AES.MODE_ECB).decrypt(ciphertext[:16]),expected,strict=True))
    assert iv == b'168058976stBuffT'
    padded = AES.new(bytes.fromhex('ff1225f177f19236f266af72abf355bf'),AES.MODE_CBC,iv).decrypt(ciphertext)
    padding = padded[-1]
    assert 1 <= padding <= 16 and padded[-padding:] == bytes([padding])*padding
    assert AES.new(bytes.fromhex('ff1225f177f19236f266af72abf355bf'),AES.MODE_CBC,iv).encrypt(padded) == ciphertext
    plain = padded[:-padding]
    assert plain.startswith(prefix+prefix)
    return plain,dict(recovered_schema_decimal_prefix='168058976',iv_hex=iv.hex(),
        iv_derivation='CBC首块已知明文stBuffTable重复类名前缀恢复；未独立复算字段类型乘积',
        schema_hash_independently_recomputed=False,signature_envelope_size=384,
        signature_envelope_sha256=sha(raw[len(prefix):len(prefix)+384]),signature_verified=False,
        cipher_offset=len(prefix)+384,cipher_size=len(ciphertext),padding=padding,reencrypt_equal=True,
        plain_size=len(plain),plain_sha256=sha(plain))


def property_hash(name):
    value = 0xdada5151
    for byte in name.upper().encode('ascii'):
        value = (value*71+byte)&0xffffffff
    return value


def schema():
    proof = carrier.proof
    start,end = proof.containing(0x48c2f21)
    instructions = list(proof.native.MD.disasm(proof.native.rd(start,end-start),start))
    constructors = {0x70bf50:'i32',0x70c4e0:'qstring',0x70c770:'qs',
        0x76bac0:'vector',0x70c1c0:'bool',0x745510:'i32'}
    ignored = {'stBuffTable','stBuff','m_vecBuff','QSStatement','int','BuffBroadCastTypeTemplate'}
    fields = []
    for i,ins in enumerate(instructions):
        if ins.mnemonic!='lea' or not ins.op_str.startswith('rdx, [rip'):
            continue
        va = ins.address+ins.size+ins.operands[1].mem.disp
        name = proof.native.string(va)
        if not name or name in ignored or name in {f['name']for f in fields}:
            continue
        ctor = next(x.operands[0].imm for x in instructions[i+1:i+30]
            if x.mnemonic=='call' and x.op_str.startswith('0x') and x.operands[0].imm in constructors)
        kind = constructors[ctor]
        fields.append(dict(name=name,kind=kind,name_hash=property_hash(name),
            registration_va=hex(ins.address),name_va=hex(va),constructor_va=hex(ctor)))
    assert len(fields)==34
    return sorted(fields,key=lambda f:(f['name_hash'],f['name']))


def qs(reader):
    start = reader.pos
    kind = reader.field('qstring')
    if kind=='None':
        return dict(kind=kind)
    assert kind=='EmbeddedObj',(start,kind)
    assert reader.field('qstring')=='QSCompiledExpression'
    assert reader.qname()==reader.qname()=='QSCompiledExpression'
    assert reader.number('<H')==1
    commands = []
    for ordinal in range(reader.number('<I')):
        assert reader.number('<H')==2
        command = {}
        for field in ('mCondition','mAction'):
            cells = []
            for cell_index in range(reader.number('<I')):
                at = reader.pos
                count = reader.number('<H')
                assert count==3,(field,cell_index,at,count,reader.data[at-20:at+36].hex(),cells[-1:])
                cell = {}
                for name in ('mName','mHandleType','mParams'):
                    if name=='mName':
                        value = reader.field('qstring')
                    elif name=='mHandleType':
                        value = reader.number('<i')
                    else:
                        value = []
                        for arg_index in range(reader.number('<I')):
                            assert reader.number('<H')==2
                            arg = {}
                            for member in ('mType','mValue'):
                                arg[member] = reader.number('<i') if member=='mType' else reader.field('qstring')
                            value.append(arg)
                    cell[name] = value
                cells.append(cell)
            command[field] = cells
        commands.append(command)
    assert reader.qname()=='GameObj'
    assert reader.number('<H')==2
    logical,flags = reader.field('qstring'),reader.number('<I')
    return dict(kind=kind,commands=commands,logical_name=logical,flags=flags,
        plain_offset=start,plain_length=reader.pos-start,sha256=sha(reader.data[start:reader.pos]))


def buff_row(reader,fields):
    start = reader.pos
    assert reader.number('<H')==len(fields),(start,reader.data[start:start+12].hex())
    row = {}
    offsets = {}
    for field in fields:
        at = reader.pos
        try:
            row[field['name']] = qs(reader) if field['kind']=='qs' else reader.field(field['kind'])
        except Exception as error:
            raise ValueError(f'Buff field {field["name"]} at {reader.pos}, row {start}: {error}') from error
        offsets[field['name']] = dict(plain_offset=at,plain_length=reader.pos-at)
    return dict(fields=row,field_ranges=offsets,plain_offset=start,plain_length=reader.pos-start,sha256=sha(reader.data[start:reader.pos]))


def parse_table(plain,fields,target_ids=TARGETS):
    reader = Reader(plain)
    assert reader.qname()==reader.qname()=='stBuffTable'
    assert reader.number('<H')==1
    count = reader.number('<I')
    targets = []
    identities = bytearray()
    for ordinal in range(count):
        row = buff_row(reader,fields)
        values = row['fields']
        identities.extend(struct.pack('<iii',values['dwBuffID'],values['Group'],values['Level']))
        if values['dwBuffID'] in target_ids:
            row.update(ordinal=ordinal,raw_hex=plain[row['plain_offset']:reader.pos].hex())
            targets.append(row)
    records_end = reader.pos
    assert reader.qname()=='QSSplitTableBase' and reader.number('<H')==1
    assert reader.number('<I')==0
    assert reader.qname()=='GameObj' and reader.number('<H')==2
    tail = dict(split_reference_count=0,logical_name=reader.field('qstring'),flags=reader.number('<I'))
    assert reader.pos==len(plain),(reader.pos,len(plain))
    return dict(row_count=count,records_end=records_end,tail=tail,
        fully_consumed=True,identities_format='<iii ID,Group,Level in original row order',
        identities_sha256=sha(identities),target_rows=targets)


def build_report():
    sources = {}

    def saved(relative):
        path = HERE.parent/relative
        raw = path.read_bytes()
        sources[path.relative_to(carrier.ROOT).as_posix()] = dict(size=len(raw),sha256=sha(raw))
        return json.loads(raw)

    prior = saved('static/cloud_mechanism1753_resource_resolution.json')
    for name,path in (('current_disk_client',carrier.proof.native.EXE_PATH),
                      ('historical_client_text',carrier.proof.native.DUMP_PATH),
                      ('historical_client_map',carrier.proof.native.MAP_PATH)):
        with path.open('rb') as handle:
            digest = hashlib.file_digest(handle,'sha256').hexdigest()
        assert digest==prior['sources'][name]['sha256'],name
        sources[name] = dict(file=path.relative_to(carrier.ROOT).as_posix(),size=path.stat().st_size,sha256=digest)
    sources['historical_client_text']['address_mapping'] = carrier.proof.native.MAP
    for path in (Path(__file__),HERE/'cloud_mechanism1753_resource_resolution.py',
                 HERE/'cloud_mechanism1753_extract.py',HERE/'current_listen_static.py',
                 HERE/'mall/decode_common_reward_ptt_20261112.py'):
        raw = path.read_bytes()
        sources[path.relative_to(carrier.ROOT).as_posix()] = dict(size=len(raw),sha256=sha(raw))
    source = saved('static/story_xueyi_fresh_combat_source_audit.json')
    bindings = [r for r in source['map_entry']['bindings']if r['buff_id']in TARGETS]
    assert {r['symbol']:r['buff_id']for r in bindings}==dict(BUFF_ARENA_HPMAX=5004,BUFF_XYDJ_MiscSkill=202101159)
    map_evidence, = [r for r in source['evidence']if r['id']=='map13950']
    with (carrier.ROOT/map_evidence['file']).open('rb') as handle:
        handle.seek(map_evidence['offset'])
        map_raw = handle.read(map_evidence['length'])
    assert sha(map_raw)==map_evidence['sha256']
    map_script=ET.fromstring(re.sub(rb'\[([A-Za-z][A-Za-z0-9]*)\]',rb'\1',map_raw))
    leave_actions=[dict(action.attrib,parameters={p.attrib['mName']:p.attrib['mValue']
        for p in action.findall('./mParams/mParams')})
        for action in map_script.findall('.//LeaveMapFunc//mAction') if action.attrib.get('mName')=='ClearBuff']
    assert any(a['parameters'].get('nMatchPip')=='20210008' for a in leave_actions)

    fields = schema()
    native_evidence = []
    literals = {int(f['name_va'],16)for f in fields}
    templates = (('buff_registration',0x48c2f21),('qs_parameter_registration',0x209de20),
                 ('qs_command_registration',0x209e160),('qs_statement_registration',0x209e460),
                 ('qs_expression_registration',0x209e8c0))
    for identifier,va in templates:
        start,end = carrier.proof.containing(va)
        native_evidence.append(carrier.proof.evidence_range(identifier,start,end-start,identifier,False))
        for ins in carrier.proof.native.MD.disasm(carrier.proof.native.rd(start,end-start),start):
            if ins.mnemonic=='lea' and ins.op_str.startswith('rdx, [rip'):
                target = ins.address+ins.size+ins.operands[1].mem.disp
                if carrier.proof.native.string(target):
                    literals.add(target)
    for va in sorted(literals):
        raw = carrier.proof.native.rd(va,180).split(b'\0')[0]+b'\0'
        native_evidence.append(carrier.proof.evidence_range('literal_'+hex(va),va,len(raw),raw[:-1].decode('ascii'),False))
    inherited_native = []
    for item in prior['native_evidence']:
        if item['id']in ('schema_hash','schema_iv','cbc_key_and_reader','envelope_reader'):
            assert sha(carrier.proof.native.rd(int(item['va'],16),item['size']))==item['sha256']
            inherited_native.append({k:v for k,v in item.items()if k not in ('bytes','instructions')})

    index,index_metadata = carrier.read_index('SFC/TableBin.sfc')
    index_metadata['file'] = 'SFC/TableBin.sfc'
    del index_metadata['path']
    root_ref,root_raw = carrier.resource('SFC/TableBin.sfc',index,'Data/Table/BuffLogical.xml')
    root_xml = ET.fromstring(re.sub(rb'\[([A-Za-z][A-Za-z0-9]*)\]',rb'\1',root_raw))
    references = [r.attrib['RefObj']for r in root_xml.findall('./QSSplitTableBase/mRefTable/mRefTable')]
    assert SPLIT in references
    root_ref.update(reference_count=len(references),references=references,xml=root_raw.decode('utf8'))
    root_cache,_ = carrier.resource('SFC/TableBin.sfc',index,carrier.resolve('Data.Table.BuffLogical',True))
    assert root_cache['archive_offset']is None
    resources = []
    for logical in (SPLIT,RETAIL):
        ref,raw = carrier.resource('SFC/TableBin.sfc',index,carrier.resolve(logical,True))
        plain,envelope = unwrap(raw)
        parsed = parse_table(plain,fields,(*TARGETS,*ADDITIONAL_TARGETS))
        all_targets = parsed['target_rows']
        parsed['additional_target_rows'] = [r for r in all_targets if r['fields']['dwBuffID'] in ADDITIONAL_TARGETS]
        parsed['target_rows'] = [r for r in all_targets if r['fields']['dwBuffID'] in TARGETS]
        assert parsed['tail']['logical_name']==logical
        assert parsed['row_count']==(351 if logical==SPLIT else 23697)
        resources.append(dict(logical=logical,resource=ref,envelope=envelope,parsed=parsed))
    split, = resources[0]['parsed']['target_rows']
    arena,retail = resources[1]['parsed']['target_rows']
    assert split['fields']['dwBuffID']==retail['fields']['dwBuffID']==202101159
    assert arena['fields']['dwBuffID']==5004
    assert (split['plain_offset'],retail['plain_offset'],arena['plain_offset'])==(34134,5543293,1359185)
    left,right = bytes.fromhex(split['raw_hex']),bytes.fromhex(retail['raw_hex'])
    differences = [dict(relative_offset=i,split_plain_offset=split['plain_offset']+i,
        retail_plain_offset=retail['plain_offset']+i,split_byte=a,retail_byte=b)
        for i,(a,b)in enumerate(zip(left,right,strict=True))if a!=b]
    flags_start = split['field_ranges']['PersistFunc']['plain_offset']-split['plain_offset']+split['field_ranges']['PersistFunc']['plain_length']-4
    assert differences and all(flags_start<=d['relative_offset']<flags_start+4 for d in differences),differences
    assert split['fields']['PersistFunc']['commands']==retail['fields']['PersistFunc']['commands']
    slots = [f['name']for f in fields if f['kind']=='qs']
    assert len(slots)==9
    assert all(arena['fields'][n]['kind']=='None'for n in slots)
    assert [n for n in slots if split['fields'][n]['kind']!='None']==['PersistFunc']
    command, = split['fields']['PersistFunc']['commands']
    assert command['mCondition']==[]
    disable,*modifications = command['mAction']
    assert disable==dict(mName='DisablePropertyLimitRange',mHandleType=0,mParams=[])
    properties = [element+suffix for element in ('Sunshine','Thunder','Snow')
                  for suffix in ('Atk','Def','AtkWeak','DefWeak','AtkMult','DefMult')]
    assert modifications==[dict(mName='ModifyProperty',mHandleType=0,mParams=[
        dict(mType=1,mValue=name),dict(mType=1,mValue='ReplaceBasic'),dict(mType=0,mValue='0')])for name in properties]
    extra = {r['fields']['dwBuffID']:r for r in resources[1]['parsed']['additional_target_rows']}
    assert set(extra)==set(ADDITIONAL_TARGETS)
    tutorial = extra[20210008]
    assert (tutorial['ordinal'],tutorial['plain_offset'],tutorial['plain_length'],tutorial['sha256'])==(17723,5466147,2355,'15093cc01ef8e228ad51032f4a806a8c1d889dba54352c2071b1f3ace4f1b5a4')
    tutorial_command, = tutorial['fields']['PersistFunc']['commands']
    assert tutorial_command['mCondition']==[]
    tutorial_actions = tutorial_command['mAction']
    assert tutorial_actions[0]==disable
    replacements = [[a['mParams'][0]['mValue'],a['mParams'][2]['mValue']]
        for a in tutorial_actions if a['mName']=='ModifyProperty' and a['mParams'][1]['mValue']=='ReplaceBasic']
    assert dict(replacements)['WaigongAtkMin']=='1000' and dict(replacements)['DmgEnhanceLvl']=='160'
    return dict(schema='story-xueyi-tutorial-buff-resolution-v2',date='2026-12-07',
        tutorial_attributes=dict(id=20210008,source_resource=1,row_sha256=tutorial['sha256'],
            replacements=replacements,actions=tutorial_actions,
            map_entry=[r for r in source['map_entry']['bindings'] if r['buff_id']==20210008],
            leave_map_clears_id=20210008,leave_map_actions=leave_actions,
            conclusion='原Map13950进入授予20210008、离开清除；Persist无条件配置内攻500、外攻1000、防御2000、MaxHP10000及DmgEnhanceLvl160等。完整配置已恢复；原服务器执行算法未恢复。'),
        workspace=carrier.ROOT.as_posix(),canonical=HERE.parent.as_posix(),
        path_convention='file及sources路径键相对于workspace；archive_offset为原SFC零基偏移；plain_offset为对应解密载体内零基偏移；native source_offset为所指PE或历史dump内零基偏移。',
        decision=dict(full_stBuff_definitions_recovered=True,original_server_effect_execution_recovered=False,
            production_cause_determined=True,production_patch_supported=True,
            conclusion='保留202101159与5004原行证据，新增八种原Buff完整行。20210008配置教程基本属性且原地图明确授予；当前离线属性链漏用该配置。源配置支持本地按地图重建教程基础属性，不等同恢复原服务器算法。'),
        map_entry_binding=dict(source='analysis/codex_takeover/static/story_xueyi_fresh_combat_source_audit.json',
            pointer='/map_entry/bindings',evidence=map_evidence,bindings=bindings,
            boundary='原MapScripts编译参数绑定到ID；本轮没有执行EnterMap或授予Buff。'),
        sources=sources,native_schema=dict(field_count=34,fields=fields,qs_slots=slots,
            outer_order='property_hash升序：seed0xdada5151，ASCII大写，乘71加字节，取u32',
            qs_template_order=dict(QSCompiledExpression=['mCommands'],QSStatementTemplate=['mCondition','mAction'],
                                   QSCmd=['mName','mHandleType','mParams'],QSParameter=['mType','mValue']),
            inherited_crypto_source='analysis/codex_takeover/static/cloud_mechanism1753_resource_resolution.json',
            inherited_crypto_ranges=inherited_native,evidence=native_evidence),
        archive=index_metadata,root_manifest=root_ref,root_cached_lookup=root_cache,resources=resources,
        cross_carrier_comparison=dict(id=202101159,raw_rows_identical=False,
            operation_and_parameter_sequences_identical=True,differing_bytes=differences,
            split_expression_flags=split['fields']['PersistFunc']['flags'],
            retail_expression_flags=retail['fields']['PersistFunc']['flags'],
            expression_flags_xor=hex(split['fields']['PersistFunc']['flags']^retail['fields']['PersistFunc']['flags']),
            boundary='原行字节差仅在Persist嵌入GameObj的四字节flags范围内；不猜标志位含义或宣称两个原行完全相同。'),
        effects=[dict(id=202101159,source_resource=0,source_target_row=0,
            persist_command_count=1,condition_count=0,action_count=19,zero_replaced_properties=properties,
            other_qs_slots_all_none=True,behavior_reference=20210007,
            conclusion='仅配置DisablePropertyLimitRange()及18项ModifyProperty(property,ReplaceBasic,0)；未见经验、等级、物理/内功攻击增幅或HP倍率操作。',
            boundary='ReplaceBasic及限制开关的原服务端应用算法、dwBehaviorID引用含义和实际活动状态未恢复。'),
            dict(id=5004,source_resource=1,source_target_row=0,name=arena['fields']['sName'],
            qs_slots_all_none=True,behavior_reference=0,MaxStack=0,
            conclusion='比赛准备，完整34字段没有QS动作；BUFF_ARENA_HPMAX符号不能证明HP倍增。',
            boundary='空QS不排除原服务器按Buff ID或其他状态执行硬编码效果；MaxStack=0不擅自解释成无限层数。')],
        remaining_sources=[
            '原服务器AddBuff/Persist与属性计算消费者：DisablePropertyLimitRange和ModifyProperty(ReplaceBasic)的实际应用、撤销、属性限制及dwBehaviorID20210007处理。',
            '原服务器5004/ARENA_HPMAX是否有硬编码HP路径及其输入、公式和时机；本地完整stBuff行本身没有HP倍率。',
            '原服务器Map13950 EnterMap/LeaveMap、None条件、sPersistTime=0及层数/生命周期语义；fresh到16819 bits4时的活动Buff、属性与伤害输入记录。'],
        bounded_scope=dict(archive='SFC/TableBin.sfc',index_only_and_exact_entries=True,
            parsed_logical_carriers=[SPLIT,RETAIL],
            prior_fixed_probes=['Data.Table.BuffLogical.BuffLogicalGEN','Data.Table.BuffLogical.BuffLogicalFYJQ','Data.Table.BuffLogical.MenPai.BuffLogicalXY'],
            method='复用原34字段解码器完整消费两张命中表及尾部；保留原三行，另保留Retail八种确切ID。未全仓扫描或连接。',
            negative_scope='其他3载体的前轮二进制ID定位未命中；不外推其他资源或原服务器。'),
        validation=dict(all_native_identities_match_prior=True,archive_index_hashed=True,
            pkcs7_and_cbc_reencrypt_checked=True,signature_verified=False,schema_hash_independently_recomputed=False,
            all_351_and_23697_rows_and_tails_consumed=True,target_rows_have_all_34_fields=True,
            split_retail_difference_checked=True,map_original_slice_hash_verified=True,json_roundtrip_checked=True,
            runtime_tests_executed_by_extractor=False,parent_tests_rerun_by_extractor=False,production_modified_by_extractor=False,shared_progress_modified_by_extractor=False))


def main(mode):
    report = build_report()
    encoded = json.dumps(report,ensure_ascii=False,indent=2)+'\n'
    assert json.loads(encoded)==report
    if mode=='build':
        assert OUT.is_file(), 'Only update the existing report'
        with OUT.open('w',encoding='utf8',newline='\n')as handle:
            handle.write(encoded)
    assert json.loads(OUT.read_bytes())==report,'专项JSON或来源已变化'
    print(json.dumps(dict(mode=mode,output=str(OUT),sha256=sha(OUT.read_bytes()),
        rows_consumed=[r['parsed']['row_count']for r in report['resources']],
        target_rows=sum(len(r['parsed']['target_rows'])+len(r['parsed']['additional_target_rows']) for r in report['resources']),checks='passed'),ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode',choices=('build','verify'))
    args = parser.parse_args()
    main(args.mode)
