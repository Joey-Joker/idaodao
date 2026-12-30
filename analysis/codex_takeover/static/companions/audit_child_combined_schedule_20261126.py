"""保存74行为与原消费方证据；不运行客户端或写生产文件。"""
from pathlib import Path
from datetime import datetime
from collections import Counter
import base64
import hashlib
import json
import struct

import trace_child_combined_schedule_20261126 as trace
import emulate_child_combined_schedule_20261126 as cpu
import extract_child_combined_behavior_extended_20261125 as resource

HERE = Path(__file__).resolve().parent
OUT = HERE / 'child_combined_schedule_20261126.json'
DIS = HERE / 'child_combined_schedule_20261126_disassembly.txt'
CAREERS = dict(zip(('10101','10201','10301','10401','10501','10601','10701',
    '10801','10901','11001','11101','11201','12201','13201'),
    ('太白','神威','丐帮','唐门','真武','天香','五毒','神刀','移花','少林','从龙','雪衣','长生','未央')))


def identity(path):
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=str(path.resolve()), bytes=path.stat().st_size, sha256=digest)


def source_span(start, end):
    n = trace.native
    raw = n.rd(start, end-start)
    assert len(raw) == end-start, (hex(start), hex(end), len(raw))
    for region in n.MAP['regions']:
        if region['va'] <= start and end <= region['va'] + region['size']:
            source = dict(path=str(n.DUMP_PATH), kind='historical_text_snapshot',
                          file_offset=region['off'] + start-region['va'])
            break
    else:
        source = dict(path=str(n.EXE_PATH), kind='saved_PE',
                      file_offset=n.PE.get_offset_from_rva(start-n.IB))
    return dict(start_va=hex(start), end_va_exclusive=hex(end), bytes=len(raw),
        sha256=hashlib.sha256(raw).hexdigest(),
        read_bytes_base64=base64.b64encode(raw).decode('ascii'), source=source)


def native_evidence():
    spans = [
        ('QSBehavior_ctor',0x29f8260,0x29f8332),
        ('QSBehavior_tick',0x29f8500,0x29f8635),
        ('Animation_tick_tail_jump',0x29fcf60,0x29fcf65),
        ('rate_getter',0x18de920,0x18de926),
        ('rate_two_slot_setter',0x29f8840,0x29f8866),
        ('event_start_offset',0x2691930,0x2691949),
        ('event_duration_offset',0x2691910,0x2691929),
        ('Sound_factory',0x2693680,0x269386f),
        ('clock_init_and_initial_seconds',0x14fcc9c,0x14fcd2d),
        ('clock_frame_seconds_delta',0x14ff253,0x14ff2b4),
        ('context_ctor_seconds_origin',0x370c5b0,0x370c749),
        ('context_role_and_actor_assignment',0x3718c10,0x37196bb),
        ('caster_registry_and_cooperator_selection',0x3717eff,0x3717fe9),
        ('cooperator_to_descriptor',0x3718212,0x3718232),
        ('cooperator_special_cases',0x371aac3,0x371ab76),
        ('actor_context_tick_cross_pdata_fragments',0x3715c50,0x3715deb),
        ('component_tick',0x2692030,0x2692398),
        ('event_list_tick',0x2691c30,0x2691d08),
        ('event_tick_virtual_thunk',0x729978,0x72997e),
        ('element_trigger_build',0x2a0ae80,0x2a0b056),
        ('keyevent_enabled_clone',0xab80c0,0xab8196),
        ('keyevent_decorator_time_selection',0x2cb6640,0x2cb6cc6),
        ('decorator_action_expansion',0x2cb6cd0,0x2cb72c5),
        ('decorator_atom_event_offset',0x2cb7760,0x2cb7ac2),
        ('FullSkill_CooperatorType_reflection',0x49ec7ad,0x49ec8ef),
        ('FullSkill_CastGroupSN_reflection',0x49ec273,0x49ec337),
        ('CooperatorType_enum',0x4a00cd0,0x4a01275),
        ('actor_cooperator_getter_cross_pdata_fragments',0x1a2a150,0x1a2a2c3),
        ('group_tail_state_observation',0x1a7b82c,0x1a7bb7e)]
    for label, address in (('Animation_ctor',0x29fb280),
        ('context_allocate',0x370fa00),('action_table_build',0x370d250),
        ('rebuild_and_fast_forward_fragment',0x3712b74),
        ('trigger_sequential_children',0x37669c0),
        ('trigger_tick',0x3766570),('element_activate',0x2a0ad60)):
        a,b = trace.boundary(address)
        spans.append((label,a,b))
    spans.extend((f'selection_code_{a:x}',a,b) for a,b in cpu.SELECT_SPANS)
    output,text = {},[]
    for label,a,b in spans:
        row = source_span(a,b)
        decoded = list(trace.native.MD.disasm(trace.native.rd(a,b-a),a))
        row['decoded_bytes'] = sum(ins.size for ins in decoded)
        row['instruction_count'] = len(decoded)
        row['boundary_note'] = '显式研究片段；pdata可能拆分逻辑函数，不以pdata单片段推断整个函数'
        text.append(f'\n{label} {a:#x}..{b:#x} bytes={b-a} sha256={row["sha256"]} decoded={row["decoded_bytes"]}')
        for ins in decoded:
            notes = []
            for op in ins.operands:
                if op.type == trace.native.X86_OP_MEM and op.mem.base == trace.native.X86_REG_RIP:
                    target = ins.address+ins.size+op.mem.disp
                    notes.append(f'{target:#x} {trace.native.string(target) or ""}')
            text.append(f'{ins.address:08x} {ins.bytes.hex():30} {ins.mnemonic:10} {ins.op_str:45} {"; ".join(notes)}')
        output[label] = row
    DIS.write_text('\n'.join(text)+'\n',encoding='utf-8')
    tables = {}
    for label,va,slots in (('QSBehavior',0x5656d00,(8,0xb0)),
        ('Animation',0x5656a00,(8,0x98)),('Sound',0x5655750,(8,0x98)),
        ('SkillBehaviorTrigger',0x5652610,(0x18,0x20,0x48)),
        ('SkillBehaviorElementTrigger',0x56525b8,(0x30,0x48)),
        ('ManPlayer_actor_interface',0x54af540,(0xb0,0x1f0,0x230,0x248)),
        ('ManPuppet_actor_interface',0x54ae7b8,(0xb0,0x1f0,0x230,0x248))):
        col, = struct.unpack('<Q',trace.native.rd(va-8,8))
        fields = struct.unpack('<6I',trace.native.rd(col,24))
        name = trace.native.rd(trace.native.IB+fields[3]+16,160).split(b'\0')[0].decode('ascii')
        tables[label] = dict(vtable_va=hex(va),col=source_span(col,col+24),rtti_name=name,
            rtti=source_span(trace.native.IB+fields[3],trace.native.IB+fields[3]+17+len(name)),
            slots={hex(s):dict(target_va=hex(struct.unpack('<Q',trace.native.rd(va+s,8))[0]),
                              **source_span(va+s,va+s+8)) for s in slots})
    return dict(code=output,vtables=tables,disassembly=identity(DIS),
        context_role_jump_table=source_span(0x37196bc,0x37196e9),
        seconds_factor=dict(value=struct.unpack('<d',trace.native.rd(0x582e548,8))[0],
                            **source_span(0x582e548,0x582e550)))


def records():
    ext = json.loads((HERE/'child_combined_behavior_extended_20261125.json').read_bytes())
    rows = {int(k):v for k,v in ext['behaviors'].items()}
    assert len(rows)==68 and all(v['complete'] and v['boundary_verified'] for v in rows.values())
    _,nested = resource.original.configure()
    resource.configure_extended()
    fresh = {}
    with resource.original.ARCHIVE.open('rb') as stream:
        assert struct.unpack('<III',stream.read(12))==(0x1a434653,4,11011)
        index_bytes = stream.read(11011*12)
        assert resource.original.sha(index_bytes)==resource.original.INDEX_SHA
        index = dict(struct.iter_unpack('<QI',index_bytes))
        table = resource.original.TABLES[0]
        raw,source = resource.fetch_table(stream,index,table['name'])
        assert resource.original.sha(raw)==table['sha256']
        for bid,start in table['targets'].items():
            row = resource.parse_row(raw,start,nested)
            assert row['complete'] and row['record']['mID']==bid
            end = row['consumed']['end_offset_exclusive']
            successor = resource.parse_row(raw,end,nested)
            assert successor['complete'] and successor['record']['mID']!=bid
            row.update(table=table['name'],groups=['10101'],boundary_verified=True,next_record_check=successor)
            rows[bid] = row
            fresh[str(bid)] = row
    assert len(rows)==74
    return rows,dict(table=source,archive=identity(resource.original.ARCHIVE),
        archive_index_sha256=resource.original.sha(index_bytes),newly_read_six=fresh,
        reused_68=identity(HERE/'child_combined_behavior_extended_20261125.json'))


def event_metadata(event):
    return {k:v for k,v in event.items() if k.startswith('_serialized') or k in
        ('mEnable','m_fLeftTime','m_fTime','m_nSignature','m_nBaseAnimation','m_kEvePath')}


def behavior_summary(entry):
    record,elements = entry['record'],[]
    for i,element in enumerate(record['mBehaviorElements']):
        roles = {}
        for role in cpu.ROLES:
            strikes = []
            for j,strike in enumerate(element[role]):
                cases = []
                for k,case in enumerate(strike['mBehaviorCases']):
                    cases.append(dict(case_index=k,enSex=case['enSex'],
                        size_flags=[case[key] for key in ('bSizeSmall','bSizeMedian','bSizeLarge')],
                        events={key:[event_metadata(e) for e in values] for key,values in case['mBehaviorAtom'].items()
                                if isinstance(values,list) and values},
                        serialized_offset=case['_serialized_offset'],serialized_sha256=case['_serialized_sha256']))
                strikes.append(dict(strike_index=j,strike_type=strike['m_eStrikeType'],time=strike['m_fTime'],
                    cases=cases,serialized_offset=strike['_serialized_offset']))
            roles[role] = strikes
        elements.append(dict(index=i,signature=element['mSignature'],usage=element['mElementUsage'],
            roles=roles,cpu_selection_sex0_size1_strike0=cpu.select_element(element)))
    return dict(table=entry['table'],source_record={k:v for k,v in record.items() if k.startswith('_serialized')},
        local_puppet_config=[record[k] for k in ('mLocalPuppetConfigID','mLocalPuppetConfigIDFemale','mLocalPuppetConfigIDLoli')],
        cooperator_case_by_attacker=record['mCooperatorCaseByAttacker'],
        delay_fields={k:v for k,v in record.items() if 'Delay' in k},elements=elements)


def logical_coverage(lookup,rows):
    groups,references,roots,stages = {},{str(k):[] for k in rows},[],[]
    for group,data in lookup['child_groups'].items():
        ranks = []
        for rank in data['ranks']:
            skill_id = rank['actor_skill']
            root = lookup['skills'][str(skill_id)]['fields']
            roots.append(root)
            subskills = []
            for sid in root['m_kSubSkillsArray']:
                f = lookup['skills'][str(sid)]['fields']
                stages.append(f)
                if f['m_nBehaviorID']:
                    references[str(f['m_nBehaviorID'])].append(dict(group=group,rank=rank['level'],skill=sid,
                        cast_group_sn=f['m_nCastGroupSN'],cooperator_type=f['m_eCooperatorType']))
                subskills.append({k:f[k] for k in ('m_nSkillID','m_nBehaviorID','m_nCastGroupSN',
                    'm_eCooperatorType','m_fCastGroupParam','m_eGroupType')})
            ranks.append(dict(rank=rank['level'],entrance_skill=skill_id,
                entrance_cooperator_type=root['m_eCooperatorType'],stages=subskills))
        groups[group] = dict(career=CAREERS[group],ranks=ranks)
    assert len(roots)==560 and len(stages)==3000
    assert all(references.values())
    return dict(groups=groups,behavior_references=references,
        entrance_cooperator_types=dict(Counter(f['m_eCooperatorType'] for f in roots)),
        declared_stage_cooperator_types=dict(Counter(f['m_eCooperatorType'] for f in stages)),
        scope='严格按560入口的m_kSubSkillsArray；不混入同CastGroupID但入口未列出的其他逻辑分支')


def comparisons(rows,coverage):
    result = []
    for group in ('10101','10601'):
        stages = []
        for stage in coverage['groups'][group]['ranks'][0]['stages']:
            bid = stage['m_nBehaviorID']
            if not bid:
                continue
            elements = []
            for i,element in enumerate(rows[bid]['record']['mBehaviorElements']):
                selection = cpu.select_element(element)
                events = []
                for role in selection['roles']:
                    if role['case_index'] is None:
                        continue
                    atom = element[role['field']][role['strike_index']]['mBehaviorCases'][role['case_index']]['mBehaviorAtom']
                    keys = [e for e in atom['m_kKeyEventBehaviorSet'] if e['mEnable']]
                    for field,animation in (('m_vecAnimationBehaviorSet',True),('m_vecSoundBehaviorSet',False)):
                        enabled = [e for e in atom[field] if e['mEnable']]
                        if not enabled:
                            continue
                        event = enabled[0]
                        c = cpu.base_behavior(event['m_fLeftTime'],event['m_fTime'],animation=animation)
                        events.append(dict(role=role['field'],field=field,source=event_metadata(event),
                            samples=[dict(delta=d,**cpu.tick(c,d)) for d in (0,.125,.375,4)],
                            executed=sorted({hex(a) for a in c.executed}),
                            stub_boundary='合成RID0；原QSBehavior构造/tick与rate getter解释执行；start/update/end仅记录，原动画/音频API未执行',
                            key_event_offset_examples=[cpu.key_event_offset(event['m_fLeftTime'],max(0,k['m_fLeftTime'])) for k in keys]))
                elements.append(dict(index=i,selection=selection,events=events))
            stages.append(dict(skill=stage,behavior=bid,elements=elements,
                cooperator_cpu=cpu.select_cooperator(stage['m_eCooperatorType'],0x01010000000000ab)))
        result.append(dict(group=group,career=CAREERS[group],stages=stages,
            fixture='统一显式参数strike0/sex0/size1/rate1/未暂停；不宣称实际运行参数等价'))
    return result


def main():
    protected = [HERE/name for name in ('child_combined_behavior_extended_20261125.json',
        'child_combined_behavior_20261123.json','companion_skill_lookup_20261123.json',
        'extract_child_combined_behavior.py','extract_child_combined_behavior_extended_20261125.py')]
    before = [identity(p) for p in protected]
    rows,resources = records()
    lookup = json.loads((HERE/'companion_skill_lookup_20261123.json').read_bytes())
    coverage = logical_coverage(lookup,rows)
    summaries = {str(bid):behavior_summary(row) for bid,row in sorted(rows.items())}
    puppets = {str(bid):dict(behavior=summaries[str(bid)],logical_references=coverage['behavior_references'][str(bid)])
        for bid,row in rows.items() if any(e['mPuppetInfos'] for e in row['record']['mBehaviorElements'])}
    assert len(puppets)==5
    native = native_evidence()
    assert native['seconds_factor']['value']==1e-9
    assert before==[identity(p) for p in protected]
    result = dict(schema='child-combined-schedule-original-consumers-v1',
        verified_local_time=datetime.now().astimezone().isoformat(),
        evidence_kind='保存的原生text快照+保存PE+原TableBin；仅静态读取与Python有界指令解释',
        sources=[identity(p) for p in (trace.native.DUMP_PATH,trace.native.MAP_PATH,trace.native.EXE_PATH,
            Path(__file__),HERE/'emulate_child_combined_schedule_20261126.py',HERE/'trace_child_combined_schedule_20261126.py')],
        protected_inputs=before,protected_inputs_unchanged=True,native=native,resources=resources,
        logical_coverage=coverage,behaviors=summaries,nonempty_puppet=puppets,comparisons=comparisons(rows,coverage),
        binding_cpu=[cpu.select_cooperator(t,0x01010000000000ab,event) for t,event in
            ((0,None),(28,None),(0,(0,27)),(0,(1,27)),(0,(2,0)),(0,(4,0)))],
        limitations=['原text是历史快照，不宣称当前运行字节等价。未执行游戏、服务、GM或反编译引擎。',
            'CPU未知指令或越界立即失败；registry前置、动画音频副作用未执行。角色/Strike/Case选择未用替代回调。',
            '资源保留全部74行为的角色、Strike、Case、动作时间；参数来自显式fixture，未复原所有动态修改。',
            'KeyEvent装饰时间选择与CastGroupSN组尾判断不构成自动阶段派发或多段伤害证明。'])
    OUT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(output=str(OUT),behaviors=len(summaries),puppet_behaviors=len(puppets),
        declared_stage_cooperator_types=coverage['declared_stage_cooperator_types'],
        comparison_groups=[r['group'] for r in result['comparisons']],code_spans=len(native['code']),
        protected_inputs_unchanged=True),ensure_ascii=False))


if __name__=='__main__':
    main()
