"""Cold temporary-role actual C2S chain census;never a full gameplay claim."""
from pathlib import Path
import copy,hashlib,json,sys,traceback
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static/combat')]
from static.combat import audit_normal_skill_routes as fixture
from native_career_sequence import LEASES
from native_career_enhancements import enhance_profile

PAIRS=((1,16101001),(1,16113001),(2,15304001),(3,13101001),(4,14101001),(5,17102001),
       (6,11008005),(6,11012000),(6,11003101),(6,11009001),(9,20001001),(9,20009001),(10,11112000),(10,11118001),
       (11,11141026),(13,11160501),(13,11160901),(13,11160101))
FILES=('native_entry_skills.py','native_career_sequence.py','native_changsheng_five_source.py',
 'native_career_cast_bridge.py','native_career_phase_bridge.py','native_career_tick_owner.py',
 'native_career_mechanic_dispatch.py','native_wanxiang_original_core_knacks.py')
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def sources():return{p:digest(CORE/p)for p in FILES}
def answer(f):
 for q in f.f.terrain.calls:
  if q['id']not in f.f.terrain.results:f.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(**p,ok=True,physical_z=f.f.terrain.point[2],wire_z=f.f.terrain.wire_z,z_factor=2)for p in q['points']])
def pump(f,seconds):
 for _ in range(round(seconds/.05)):
  answer(f);f.r.accepted(f.skills.poll_replies());f.clock.advance(.05)
def inspect(profiles,career,root):
 before=sources();case=None;external=None
 row=dict(career=career,root=root,actual_temporary_store=True,client_started=False)
 try:
  if career==11:
   from static.skill_semantics import test_career_sister_production as sister
   sister.ProductionTests.setUpClass();external=sister.ProductionTests();case,e,*_=external.ready()
  else:
   p=enhance_profile(dict(copy.deepcopy(profiles[career]),_description_semantics_enabled=True))
   case=fixture.RouteCase(p);e=case.skills.entry_skills
  f=case
  if career==6 and root in(11008005,11012000):
   f.route(11015001,1600);pump(f,1.5)
  r=e.row(root);meta=e.data['entries'].get(root,{});declared=meta.get('stages',r.get('subSkills',{}).get('values',()))
  original=[]
  for sid in declared:
   n=e.row(sid);raw=bytes.fromhex(n.get('raw_hex',''));w=n.get('words',())
   original.append(dict(skill=sid,words24_29=w[24:29],auto_cast_byte40=(raw[64]if len(raw)>64 else w[16]&255 if len(w)>16 else None),
    auto_source='original full raw'if len(raw)>64 else'captured little-endian word16 low byte'if len(w)>16 else'uncaptured',
    source_sha256=digest_bytes(raw)if raw else digest_bytes(json.dumps(n,sort_keys=True,separators=(',',':')).encode()),
    original_group_sn_raw=raw[0x98:0xa0].hex()if len(raw)>=0xa0 else None))
  row.update(original_cd_ms=r.get('cdLength'),original_mp=r.get('costMP'),mode=meta.get('mode'),declared=original,
   input_groups=meta.get('input_groups'),recast_lease_tags=LEASES.get(career,{}).get(root))
  start=len(f.events);f.route(root,1601);row['first_request']=copy.deepcopy(e.last_result)
  p=e.pending['plan']if e.pending and e.pending['plan']['spell']==root else None
  row['first_issued_schedule']=None if p is None else[dict(skill=s['skill'],hold=s['hold'],delay=s['delay'])for s in p['stages']]
  pump(f,.85)
  row['first_input_hits_before_probe']=[dict(skill=v['resolved'],damage=v['damage'])for k,v in f.events[start:]if k=='dungeon_player_hit'and v['spell']==root]
  row['cooldowns_after_first']=copy.deepcopy(f.r.cooldowns)
  second_packets=f.route(root,1602);result=copy.deepcopy(e.last_result)
  row['second_request']=dict(requested_flow=1602,last_entry_result=result,last_entry_result_is_current=result.get('flow')==1602,
   paid_cast_created=bool(f.r.casts.get((root,1602),{}).get('charged')),
   failure_packets=[p.hex()for p in second_packets if int.from_bytes(p[4:8],'big')==0x17d])
  p=e.pending['plan']if e.pending and e.pending['plan']['flow']==1602 else None
  row['second_schedule']=None if p is None else[s['skill']for s in p['stages']]
  row['cooldowns_after_second']=copy.deepcopy(f.r.cooldowns)
  pump(f,7.15)
  row['all_hits_after_probe']=[dict(skill=v['resolved'],damage=v['damage'])for k,v in f.events[start:]if k=='dungeon_player_hit'and v['spell']==root]
  row['phase_receipts']=[dict(skill=v.get('skill'),flow=v.get('flow'),ordinal=v.get('ordinal'),reason=v.get('reason'))for k,v in f.events[start:]if k=='career_entry_phase_committed'and v.get('root')==root]
  row['exceptions']=[dict(event=k,reason=v.get('reason'))for k,v in f.events[start:]if'exception'in k or'reject'in k]
 except Exception as ex:row['error']=type(ex).__name__+': '+str(ex);row['traceback_tail']=traceback.format_exc().splitlines()[-5:]
 finally:
  if external is not None:external.doCleanups()
  elif case is not None:case.close()
 after=sources();row['source_unstable']=before!=after;row['source_before']=before;row['source_after']=after
 return row
def digest_bytes(b):return hashlib.sha256(b).hexdigest()
if __name__=='__main__':
 fixture.fixture.RuntimeTests.setUpClass();p=fixture.load_profiles(130);out=[]
 for c,r in PAIRS:
  row=inspect(p,c,r);out.append(row);print(json.dumps({k:row.get(k)for k in('career','root','first_request','first_issued_schedule','first_input_hits_before_probe','second_request','second_schedule','all_hits_after_probe','exceptions','error','source_unstable')},ensure_ascii=False),flush=True)
 target=CORE/'static/skill_semantics/remaining_chain_runtime_audit.json'
 target.write_text(json.dumps(dict(schema='cold-remaining-manual-chain-audit-v1',client_started=False,final_freeze=False,rows=out),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
