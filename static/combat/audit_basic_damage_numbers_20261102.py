"""Saved native code + one isolated normal runtime cast. Never opens a process.

Audits which actual15F receives event37. This is protocol/routing evidence,
not an observation that the native renderer drew text on screen.
"""
import contextlib,hashlib,json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path[:0]=[str(CORE),str(HERE),str(HERE.parent),str(HERE.parent/'mall')]
import current_listen_static as native
from audit_normal_skill_routes import RouteCase,fixture
from career_profiles import load_profiles
from native_dungeon_packets import _cast_layout
from emulate_empty_actor import CPU,OUTPUT

SOURCES=('native_gameplay.py','skill_child_visuals.py','native_world_mob_runtime.py',
 'world_mob_combat.py','native_dungeon_runtime.py','native_dungeon_damage.py',
 'native_dungeon_packets.py','native_entry_runtime.py','native_entry_world.py',
 'native_identity_contracts.py','native_identity_assassination.py')
def stamps():return {n:hashlib.sha256((CORE/n).read_bytes()).hexdigest()for n in SOURCES}

def audit():
 before=stamps();profiles=load_profiles(130);fixture.RuntimeTests.setUpClass()
 case=RouteCase(profiles[5])
 try:
  hp=case.r.boss['hp'][0];case.route(17100001,2);case.drain();packets=[]
  rows={r['id']:r for r in case.profile['resources']['rows']}
  for p in case.outputs:
   if int.from_bytes(p[4:8],'big')!=0x15f:continue
   targets,count_at,end,tags=_cast_layout(p);sid=int.from_bytes(p[12:16],'big')
   cpu=CPU(p[12:]);result=cpu.run(0x3befef0)
   if result!=(0,len(p)-12):raise ValueError('original15F decoder rejected generated feedback')
   packets.append(dict(skill=sid,behavior=rows.get(sid,{}).get('behaviorID'),
    target_ids=targets,tags=tags,routine=int.from_bytes(p[35+8*len(targets):37+8*len(targets)],'big'),
    decoder_ok=True,wire=p.hex()))
  hp_after=case.r.boss['hp'][0]
 finally:case.close()
 after=stamps();baseline=json.loads((HERE/'entry_roots_normal_baseline.json').read_text(encoding='utf-8'))
 similarly_bound=[dict(career=r['career'],spell=r['spell'],name=r['name'],child=r['baseline']['current_branch'],
    observed_offline_damage=r['baseline']['damage'])for r in baseline['rows']if r['baseline'].get('original_behavior')==0
    and r['baseline'].get('current_branch')and r['baseline']['classification']=='accepted_damage_committed']
 return dict(schema='basic-damage-carrier-audit-20261102-v1',no_live_operations=True,
  sources_before=before,sources_after=after,source_stable=before==after,
  baseline_source=baseline['schema'],baseline_carrier_candidates=similarly_bound,
  single_real_route_fixture=dict(temporary_store=True,career=5,root=17100001,synthetic172=True,
   mocked_fresh_position=True,hp_before=hp,hp_after=hp_after,packets=packets),
  native_evidence=dict(type='saved-NR2-disassembly-and-original-decoder-CPU',
   executable_sha256=hashlib.sha256(native.EXE_PATH.read_bytes()).hexdigest(),
   decoded_capture_sha256=hashlib.sha256(native.DUMP).hexdigest(),
   event37_consumer='0x2cc5230',target_lookup='0x19d58f0',behavior_lookup_chain=['0x3716a50','0x370fae0'],
   exact_sites={'power_value_read_2cc52c4':native.rd(0x2cc52c4,7).hex(),
    'behavior_record_damage_2cc536f':native.rd(0x2cc536f,26).hex()},
   record_fields={'0x58':'clamped signed HP delta','0x60':'signed HP delta',
    '0x64':'extra damage','0x68':'weather damage','0x71':'critical flag'},
   independent_hp_path='DA3/type26 HP0 writes current/max without establishing any floating-text behavior'),
  findings=[
   'Old generic root route emits START|DEFAULT for behavior0 entrance, then only configured first child.',
   'Old generic combat resolves positive child damage on the entrance first DEFAULT, decorates that root15F and marks the cast hit.',
   'Subsequent actual child15F therefore has no HP feedback in that same cast; client behavior damage-record lookup can fail even though HP sync succeeds.',
   'EntrySkills authorized child DEFAULT paths already decorate the exact child visual in both public and private combat.',
   'Contract/arrest/escort and NPC assassination share the WorldMobRuntime subclass, so the generic defect also reaches those owned encounters.',
   'No current evidence warrants inventing another floating-text opcode, assuming stEffectDamage hitType0, or blindly appending tag10.'],
  limits=[
   'This report does not prove native floating text was rendered. Live child-stage/number validation remains necessary.',
   'The saved baseline covers old source; candidate list includes skill entrances that are not all ordinary attacks.',
   'Direct damaging skills with an authored nonzero root behavior must not globally lose their DEFAULT/hit.',
   'Target RID/actor-index layout remains valid and is not the observed carrier error. Shared codec currently preserves flow/routine/direction and valid actor index.'])

if __name__=='__main__':
 result=audit();(HERE/'basic_damage_number_audit_20261102.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
 with (HERE/'basic_damage_number_native_20261102.txt').open('w',encoding='utf-8')as f,contextlib.redirect_stdout(f):native.dis(0x2cc5230,0x750)
 print(json.dumps({'source_stable':result['source_stable'],'packets':[{k:v for k,v in p.items()if k!='wire'}for p in result['single_real_route_fixture']['packets']],
  'hp_delta':result['single_real_route_fixture']['hp_before']-result['single_real_route_fixture']['hp_after']},ensure_ascii=False))
