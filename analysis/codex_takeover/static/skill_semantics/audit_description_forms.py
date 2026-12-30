"""Cold real-route census of every principal and physical Knack selection.

No client,real save,native reader or live input is used. Flat synthetic ground
answers the EXISTING terrain request API. It proves routing/transactions and
retains unmet preconditions;it cannot prove client rendering/physical arrival.
"""
from pathlib import Path
import copy,json,math,sys,traceback,collections,hashlib
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.combat import audit_normal_skill_routes as fixture
from static.world_mobs.test_world_mob_runtime import request
from native_career_entry_resources import catalog,DEDICATED
from native_knack_semantics import resources
from native_knack_effects import expand_groups

MISSING_TIPS={11002013:11007001,11241040:11141034,11311200:11151401,
 11415300:11160401,18112100:18112101,18112200:18112101,18112300:18112101}
HEALING={7:{12102001,12113001,12116001,12117001,12119001},
 13:{11161201,11161301,11161401,11161501,11161601,11161801,11161901}}
ANGRY={11007001,11006001,11008005,11012000}

def source_snapshot():
 # Include deferred career modules and original shared route owners. A census
 # gathered while any of these change is retained as diagnostic evidence only.
 from native_career_release import FAMILIES,EXPLICIT,DATA
 paths={p for pattern in FAMILIES for p in ROOT.glob(pattern)}
 paths.update(ROOT/(name+'.py')for name in EXPLICIT)
 paths.update(ROOT/name for name in DATA)
 paths.update(ROOT/name for name in fixture.SOURCES)
 paths.add(Path(__file__).resolve())
 return {p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in sorted(paths)}

def cases(careers):
 principals,_=catalog();physical=resources()['catalog'];out=[]
 for career in careers:
  roots={r['skill_id']:r for r in principals[career]['principal_skills']}
  carrier=next(root for root,r in roots.items()if not r.get('passive_symbol'))
  out.extend(dict(career=career,root=root,group=None,name=r['name'])for root,r in roots.items()if not r.get('passive_symbol'))
  for gid,meta in physical['server_meta'].items():
   if meta['career']!=career:continue
   tips=set()
   for did in physical['groups'][gid]:
    d=physical['definitions'][str(did)]
    tips.update(int(v)for v in(*d['level_group_tip_ids'],*d['level_group_ids'])if str(v).isdigit())
   found=set(roots)&tips
   if not found and int(gid)in MISSING_TIPS:found={MISSING_TIPS[int(gid)]}
   if not found:raise ValueError('Unmapped original physical Knack selection '+gid)
   out.extend(dict(career=career,root=root,group=int(gid),name=meta['name'],
    passive_selection=bool(roots[root].get('passive_symbol')),carrier=carrier if roots[root].get('passive_symbol')else root)for root in sorted(found))
 return out

def route(f,root,flow,*,target=None):
 target=f.r.boss['actor']if target is None else target
 if root==18109001:
  from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request
  raw=arm_request(flow,target,f.skills.entry_skills.actor)
 else:raw=request(root,flow,target,direction=math.pi)
 pre=f.r.preflight(0x172,raw)
 out=pre if pre is not None else f.r.accepted(f.skills.handle_request(0x172,raw)or[])
 f.inputs.append(dict(spell=root,flow=flow,typed172=raw.hex()));f.outputs.extend(out)
 return out

def pump(f,seconds=12):
 # Only answers requests actually issued by the original bound terrain owner.
 # No actor pose or arrival bit is advanced by these synthetic flat samples.
 from native_career_target_runtime import tick as tick_target_motion
 from native_career_driver_parent import _service as driver_service
 e=f.skills.entry_skills
 for _ in range(int(seconds/.05)):
  height=f.f.terrain.point[2]
  for q in f.f.terrain.calls:
   if q['id']not in f.f.terrain.results:
    f.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(**p,ok=True,
     physical_z=height,wire_z=math.trunc(height/2),z_factor=2)for p in q['points']])
  f.outputs.extend(tick_target_motion(f.r,e))
  f.r.accepted(f.skills.poll_replies());f.r._poll_feique_landing()
  f.clock.advance(.05)
  driver=driver_service(e)
  if (not e.pending and not f.skills.pending and not any(c.get('landing')for c in f.r.casts.values())
      and not(driver and driver.active)):break

def prepare_zhenwu(f,root):
 from native_zhenwu_shadow import CareerPuppet
 f.c.shadow=CareerPuppet(dict(actor_id=f.skills.entry_skills.actor,career=0,model='00000000'),f.emit)
 f.outputs.extend(f.c.shadow.on_ground_sample(f.movement))
 if root==18109001:f.effect.powers[10]=(3,3)
 if root not in(18102001,18114001):return []
 f.effect.powers[9]=(100,100)
 route(f,18105001,498);pump(f,2)
 if root==18102001:return [18105001]
 route(f,18102001,499,target=0);pump(f,2)
 return [18105001,18102001]

def one(profiles,spec):
 p=copy.deepcopy(profiles[spec['career']]);p['_description_semantics_enabled']=True
 if spec['group']is not None:p['_knack_deco_groups']=[spec['group']];p['deco_ids']=expand_groups([spec['group']])
 from native_career_enhancements import enhance_profile
 p=enhance_profile(p)
 f=fixture.RouteCase(p);row=dict(spec)
 try:
  # Full actual fixture pools prepare XP,not a production resource grant.
  proposed=copy.deepcopy(f.store.state)
  if 4 in f.effect.powers:
   maximum=f.effect.powers[4][1];f.effect.powers[4]=(maximum,maximum);proposed.powers[4]=(maximum,maximum)
  f.store._commit(proposed)
  root=spec.get('carrier',spec['root']);career=spec['career'];prepared=prepare_zhenwu(f,root)if career==0 else []
  eagle=career==8 and root==19200001
  if eagle:
   from native_zhenwu_shadow import CareerPuppet
   f.c.shadow=CareerPuppet(dict(actor_id=f.skills.entry_skills.actor,career=career,model='00000000'),f.emit)
   sample=f.f.terrain.player_sample(f.c.npcs.scene,f.skills.entry_skills.actor,f.c.npcs.map_id)
   f.outputs.extend(f.c.shadow.initialize(sample['position']));f.r.boss['aggro']=False
  stance=11015001 if career==6 and root in ANGRY else 12118001 if career==7 and root in HEALING[7]else 11170060 if career==13 and root in HEALING[13]else None
  if stance is not None:
   route(f,stance,500);pump(f,2);prepared.append(stance)
  start=len(f.events);before_hp=f.r.boss['hp'][0];before=copy.deepcopy(f.store.state)
  route(f,root,501,target=0 if eagle or career==0 and root in(18102001,18106001,18109001,18109501,18110001) else None)
  e=f.skills.entry_skills
  row['input']=f.inputs[-1];row['preparation']=prepared
  if e.pending and e.pending['plan']['spell']==root:
   from native_career_phase_sources import catalog as damage_catalog
   row['stages']=[dict(skill=s['skill'],positive_leaves=list(damage_catalog(e,s['row'])[1]))for s in e.pending['plan']['stages']]
  pump(f);events=f.events[start:];cast=f.r.casts.get((root,501))
  row['accepted']=copy.deepcopy(f.skills.wudu_advanced.last_result if career==5 and root in DEDICATED else e.last_result)
  row['paid_cast']=bool(cast and cast.get('charged'));row['hp_loss']=before_hp-f.r.boss['hp'][0]
  row['primary_hits']=[v for k,v in events if k=='dungeon_player_hit']
  row['rejections']=[dict(event=k,**v)for k,v in events if 'reject'in k or k=='career_entry_rejected']
  row['phase_exceptions']=[dict(event=k,**v)for k,v in events if k=='career_description_phase_exception']
  row['phase_skips']=[dict(event=k,**v)for k,v in events if'phase_committed'in k and v.get('reason')]
  row['unexecuted']=[a for k,v in events if k.endswith('_committed')for a in v.get('unexecuted',())]
  row['pending']=bool(e.pending);row['terrain_requests']=len(f.f.terrain.calls)
  row['state']='cold_committed'if row['paid_cast']or row['hp_loss']>0 else'precondition_or_other_owner'
  if row['phase_exceptions']:row['state']='cold_phase_failure'
  elif row['phase_skips']:row['state']='cold_phase_unexecuted'
  row['durable_change']=f.store.state!=before
 except Exception as error:
  row.update(state='exception',error=type(error).__name__+': '+str(error),traceback=traceback.format_exc())
 finally:f.close()
 return row

def run(careers):
 before_sources=source_snapshot()
 fixture.fixture.RuntimeTests.setUpClass();profiles=fixture.load_profiles(130);rows=[];specs=cases(careers)
 for i,spec in enumerate(specs,1):
  rows.append(one(profiles,spec))
  if i%20==0:print(i,'/',len(specs),dict(collections.Counter(r['state']for r in rows)),flush=True)
 after_sources=source_snapshot()
 changed={name:dict(before=before_sources.get(name),after=after_sources.get(name))for name in sorted(set(before_sources)|set(after_sources))if before_sources.get(name)!=after_sources.get(name)}
 return dict(schema='real-cold-description-principal-physical-form-census-v2',client_started=False,
  source_stable=not changed,source_snapshot=before_sources,source_changes=changed,
  gameplay_completed=False,careers=list(careers),physical_selections=len({r['group']for r in rows if r['group']is not None}),
  fixture=dict(real_original_entry=True,temporary_store=True,typed_original_input=True,
   synthetic_flat_terrain=True,actual_native_arrival=False,preconditions_complete=False),
  rows=rows,counts=dict(collections.Counter(r['state']for r in rows)))

if __name__=='__main__':
 careers=[int(v)for v in sys.argv[1:]]or list(range(14));result=run(careers)
 path=Path(__file__).with_name('description_forms_cold_'+('-'.join(map(str,careers)))+'.json')
 path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
 print(result['counts']);print(path)
