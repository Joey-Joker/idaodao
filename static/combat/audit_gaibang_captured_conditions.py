"""Interpret retained original literal gates only, never execute expressions."""
from pathlib import Path
import hashlib,json,struct
HERE=Path(__file__).resolve().parent
CAPTURE='e11e4f34c4b747218a5c93e241d0f82b_gaibang_conditions.json'


def compact(fn):
    return [dict(index=fr['index'],**{label:[dict(operation=c['operation_name'],
        arguments=[a['value']for a in c['arguments']],argument_flags=[a['flag']for a in c['arguments']])
        for c in fr[label]]for label in('conditions','operations')})for fr in fn['frames']]


def main():
    raw=(HERE/CAPTURE).read_bytes();d=json.loads(raw);s=d['conditions']
    if not (d['read_only']is True and d['method']=='ReadProcessMemory' and d['capture_complete']is True and
            d['stable']is True and d['store_sha256_before']==d['store_sha256_after'] and
            s['stable']is True and not s['missing'] and not s['expression_errors'] and s['truncated']is False):raise ValueError('Incomplete/unverified retained capture')
    if hashlib.sha256((HERE/'gaibang_skill_condition_reader.py').read_bytes()).hexdigest()!=d['reader_sha256']:raise ValueError('Captured reader source changed')
    if hashlib.sha256((HERE/'gaibang_skill_lookup_native.json').read_bytes()).hexdigest()!=d['native_lookup_proof_sha256']:raise ValueError('Captured original layout proof changed')
    rows=[];nonnull=[]
    for r in s['rows']:
        functions={k:dict(pointer=v['pointer'],null=v['pointer']=='0x0',frames=compact(v))for k,v in r['functions'].items()}
        for name,f in functions.items():
            if not f['null']:nonnull.append(dict(skill=r['id'],member=name,frames=f['frames']))
        rawrow=bytes.fromhex(r['raw_hex'])
        if len(rawrow)!=0x1a4 or hashlib.sha256(rawrow).hexdigest()!=r['raw_sha256']:raise ValueError('Original raw row identity')
        rows.append(dict(id=r['id'],behavior_id=r['behaviorID'],declared_children=r['subSkills']['values'],
            cost_mp=r['costMP'],cooldown_ms=r['cdLength'],selection=r['selection'],
            damage_fields=dict(zip(('type','flat','factor','param','gongli_factor'),struct.unpack_from('<iifff',rawrow,0x60))),
            functions=functions))
    out=dict(schema='gaibang13400001-retained-conditions-analysis-v1',read_only=True,
        source=dict(path='static/combat/'+CAPTURE,sha256=hashlib.sha256(raw).hexdigest(),
            bytes=len(raw),session=d['session'],actor=d['native_before']['actor'],
            source_game_historical_only=d['game'],store_unchanged_sha256=d['store_sha256_before'],
            read_bytes=d['bytes_read'],rpm_calls=d['rpm_calls'],rpm_seconds=d['rpm_elapsed_seconds']),
        original_rows=rows,nonnull_functions=nonnull,
        findings=dict(function_pointer_count=sum(len(r['functions'])for r in rows),
            nonnull_function_count=len(nonnull),null_function_count=sum(f['null']for r in rows for f in r['functions'].values()),
            original_gate='MatchRes(EventSource,XP,<,500,Number) => BlockEvent(All);ErrorMsg(25014)',
            gate_interpretation='The original root rejects resourceXP values below numeric500.',
            original_cost_directive='cost(EventSource,Add,XP,500)',
            cost_interpretation_boundary='This is an original cost directive;Add is not interpreted as an ordinary +XP or -XP property write without its native cost consumer/XP namespace.',
            root_other_six_functions='NeedsStatus,SelectPosition,OnLearn,PreCast,Logic,ShowInDynamic are confirmed null in this capture.',
            child_eighty_functions='All eight functions for all ten declared children are confirmed null.',
            original_child_dispatch_edges=[],topology='unknown_native_execution_topology'),
        usable_conditions_for_declared_offline_scheduler=[
            'Apply the root XP<500 rejection/ErrorMsg25014 before an accepted offline root action;the XP native field/index mapping must be independently confirmed.',
            'Preserve root cooldown20000ms and costMP0 from the exact row. The500 cost directive belongs to root only;children have no extra-cost expressions in this capture.',
            'Each damage phase retains its own original selection and coefficients;zero-damage13401601 must not be given invented primitive damage.',
            'Null child predicates mean these eight particular source members impose no condition;they do not grant a user direct hidden-child permission or prove automatic invocation.',
            'Any ordered offline stage scheduler must be explicitly labeled reconstruction,keep per-root flow/resource ownership and stop on death/scene/role/interrupt;neither first-child-only nor all-ten-immediately is proved original.'],
        not_proved=['Root-to-child invocation/ordering,timing,interrupt or repeat rules.','Mutual exclusion among children.',
            'Native XP power index/unit or whether Add denotes cost accumulation internally.',
            'GCD lengths as animation durations or server phase delays.','Any original stage animation/event IDs beyond already known behavior IDs.'],
        next_minimal_read=dict(behavior_ids=[134001,134002,134004,134005,134006,134007],
            native_lookup_evidence=dict(path='static/combat/gaibang_behavior_lookup_native.json',
                sha256=hashlib.sha256((HERE/'gaibang_behavior_lookup_native.json').read_bytes()).hexdigest()),
            cached_behavior_lookup='world+1A0 manager;hash+98,buckets+A0,count+A8;49F14D0->49F1503 calls same8D4050,so exact positiveID%count lookup is proven.',
            behavior_fields=['Exact cached header0x80 and element vector+60/stride68.',
                'usage/signature and attacker,defender,puppet,affected group vectors8/20/38/50.',
                'strike stride60 time/type and compact+48 cases stride58;case+8 atom event pointers+8 and type/count descriptors+20.',
                'For type0 only,enabled and authored leftTime/time from proven Animation layout;other types retain typed header/raw bounds until their individual layout is proved.'],
            fullskill_tail_ids=s['requested'],fullskill_tail_fields=['client Lua stage+21C u32 and source+220 String16,never evaluated.',
                'Optional original tooltip/name source refs+1A8/+1B0/+1B8;retain literals only,no source execution.'],
            bounds='Future separately authorized owned public-map read only.<=1MiB total/10s,no process calls/hooks or role switch. Exact six buckets and exact11 tail IDs;no whole-cache scans.',
            limitation='Presentation animation timing may inform an explicitly offline schedule but does not prove missing original server damage/phase dispatch.'))
    (HERE/'gaibang_captured_conditions_audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('11 rows;88 functions;',len(nonnull),'nonnull;topology unknown;source',out['source']['sha256'])


if __name__=='__main__':main()
