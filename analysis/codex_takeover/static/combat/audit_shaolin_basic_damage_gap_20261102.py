"""Reproduce all three original Shaolin phases using isolated real runtimes.

No process access, generated fake phase or assumed replacement coefficient.
"""
import hashlib,json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path[:0]=[str(CORE),str(HERE)]
from audit_normal_skill_routes import RouteCase,fixture
from career_profiles import load_profiles
from native_entry_skills import fields,damaging
from native_basic_attacks import resources as basic_resources
from native_shared_buff_resources import material
from test_basic_attack_real_routes import decode_visual

def audit():
    sources=['native_entry_skills.py','native_entry_runtime.py','native_basic_attacks.py',
        'static/combat/65b19ffb1e734b85860f414ad20e25c2_entry_conditions_batch4.json',
        'static/combat/basic_attack_entry_resources.json','static/careers/career_runtime_profiles.json',
        'static/skills/description_lua_audit.json','static/combat/shared_buff_resources.json',
        'static/combat/f885eed33a044a09b05394f800e79e86_basic_motion_shaolin_basic_buff_ids.json']
    stamp=lambda:{s:hashlib.sha256((CORE/s).read_bytes()).hexdigest()for s in sources}
    before=stamp();fixture.RuntimeTests.setUpClass();c=RouteCase(load_profiles(130)[6]);rows=[]
    try:
        for flow,sid in enumerate((11001101,11001201,11001301),401):
            hp=c.r.boss['hp'][0];event_index=len(c.events);packets=c.route(11001001,flow)
            for _ in range(12):
                if any(p.get('root')==11001001 and p.get('flow')==flow and p.get('kind')=='default'and p.get('done')
                       for p in c.skills.entry_skills.issued.values()):break
                pending=c.skills.entry_skills.pending
                if not pending:break
                c.clock.now=max(c.clock.now,pending['next_at'])+.00001
                packets.extend(c.r.accepted(c.skills.poll_replies()))
            row=c.skills.entry_skills.stage_row(11001001,sid);original=basic_resources()['rows'][sid]
            rows.append(dict(root=11001001,expected_child=sid,flow=flow,entry=c.skills.entry_skills.last_result,
                hp_before=hp,hp_after=c.r.boss['hp'][0],original_direct_fields=fields(original),
                runtime_effective_fields=fields(row),runtime_direct_damaging_predicate=damaging(row),
                original_source=original['source'],raw_sha256=original['raw_sha256'],subskills=original['subSkills']['values'],
                original_null_callbacks={k:original['functions'][k].get('null')for k in('LogicFunc','PreCastFunc')},
                visuals=[d for p in packets if(d:=decode_visual(p))],events=c.events[event_index:]))
    finally:c.close()
    capture=json.loads((CORE/sources[-1]).read_bytes());behaviors=[]
    for row in capture['resources']['rows']:
        events=[e for el in row['elements']for group in el['groups']for strike in group['strikes']for case in strike['cases']for e in case['events']]
        behaviors.append(dict(skill=row['skill'],event_types=sorted(set(e['type']for e in events)),
            buff_ids=[e['typed_buff_id']for e in events if e['type']==2]))
    buffs=[]
    for bid in(1002,1024):
        entry=material(bid);definition=entry['definition']
        operations={k:[dict(name=op['operation_name'],arguments=[a['value']for a in op.get('arguments',[])])
            for frame in fn.get('frames',[])for op in frame['operations']]
            for k,fn in definition['functions'].items()if not fn.get('null')}if definition else None
        buffs.append(dict(id=bid,native_id_present=entry['native_id_present'],definition_captured=entry['definition_captured'],
            actual_group=entry['actual_group'],operations=operations))
    after=stamp()
    return dict(schema='shaolin-original-basic-indirect-damage-gap-20261102-v1',no_live_operations=True,
        temporary_purchase_store=True,sources_before=before,sources_after=after,source_stable=before==after,rows=rows,
        original_behavior_events=behaviors,original_buff_definitions=buffs,
        conclusion='Original three numbered phases have zero direct damage fields/null Logic/PreCast/no subskills. Captured SBehavior event types contain no damage/projectile class. Buff1024 has only interruption/block/destruct operations; Buff1002 is present in native membership but its definition is uncaptured, so a complete absence of indirect damage cannot be proved.',
        missing_evidence='Original Buff1002 definition or another original authoritative damage source. Original coefficients remain missing; any user-approved replacement must be explicitly identified as local policy, not recovered original values.')

if __name__=='__main__':
    result=audit();(HERE/'shaolin_basic_damage_gap_20261102.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(source_stable=result['source_stable'],rows=[dict(child=r['expected_child'],entry=r['entry'],hp_delta=r['hp_before']-r['hp_after'],visuals=r['visuals'])for r in result['rows']]),ensure_ascii=False))
