from pathlib import Path
import sys,copy,json,hashlib,traceback
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static'),str(CORE/'static/learning')]
import test_fashion_private_scene as tf
import native_entry_runtime as er
import native_career_speed_owner as speed
from fashion_private_scene import contains
from fashion_peach_skills import ROOT,STOP
from fashion_white_egret_resources import MAP
from unittest.mock import patch
results=[]
f=tf.PrivateFashionTests('runTest')
try:
 f.start();e=f.e;c=f.c;r=c.dungeon
 public_scope=(e.actor,c.npcs.map_id,c.npcs.scene,0)
 base=speed._baseline(c.world_mobs,e,public_scope)
 results.append(dict(case='ordinary_public_baseline',accepted=True,walk=speed.decode(base)['walk']))
 f.enter();scope=(e.actor,MAP,c.npcs.scene,c.instance_id);ctx=er._snapshot(r,dict(spell=ROOT,flow=54,target=0))
 assert contains(r,scope)and ctx['scope']==scope and ctx['private']
 results.append(dict(case='confirmed_fixed_room_root_snapshot',accepted=True))
 assert speed._baseline(r,e,scope)==base
 results.append(dict(case='room_uses_same_actual_Roles_baseline',accepted=True))
 def probes(label,manager):
  with manager:
   for kind,call in [('snapshot',lambda:er._snapshot(r,dict(spell=ROOT,flow=54,target=0))),('speed_baseline',lambda:speed._baseline(r,e,scope))]:
    try:call()
    except ValueError as ex:results.append(dict(case=label+':'+kind,rejected=True,reason=str(ex)))
    else:results.append(dict(case=label+':'+kind,rejected=False))
 probes('session_changed',patch.object(c,'session_nonce',c.session_nonce+'-stale'))
 probes('scene_unready',patch.object(c,'scene_ready',False))
 probes('instance_id_changed',patch.object(c,'instance_id',c.instance_id+1))
 probes('npc_scene_changed',patch.object(c.npcs,'scene',c.npcs.scene+'-changed'))
 probes('npc_map_changed',patch.object(c.npcs,'map_id',MAP+1))
 probes('travel_scene_changed',patch.object(c.travel,'scene',c.travel.scene+'-changed'))
 room=r.context
 for key,new in [('phase','loading'),('session','stale'),('map_id',MAP+1),('plane_id',room['plane_id']+1)]:
  probes('room_'+key,patch.dict(room,{key:new}))
 probes('pending_transfer',patch.dict(r.store.state.travel,{'pending':{'id':'probe'}}))
 # The new exception remains unavailable to an unrelated runtime.
 assert not contains(c.world_mobs,scope)
 results.append(dict(case='unrelated_world_owner',contains=False))
 career=next(s for s in e.profile['skills']if e.handles(s)and not e.data['entries'].get(s,{}).get('literal_book'))
 try:er._snapshot(r,dict(spell=career,flow=54,target=0))
 except ValueError as ex:results.append(dict(case='ordinary_career_in_room',spell=career,rejected=True,reason=str(ex)))
 else:raise AssertionError('ordinary career unexpectedly admitted')
 before=f.store.path.read_bytes();out=f.cast();assert e.last_result['accepted'];assert e.handles(STOP)
 results.append(dict(case='root_and_DEFAULT_real_authority',accepted=True,native_add=any(p[4:8]==b'\0\0\x01a'for p in out)))
 marker=copy.deepcopy(e.state['status'][speed.KEY]);assert marker['scope']==scope and marker['literal_buffs']
 stopctx=er._snapshot(r,dict(spell=STOP,flow=55,target=0));assert stopctx['scope']==scope
 results.append(dict(case='temporary_stop_snapshot',accepted=True,speed_scope=marker['scope'],baseline_same=marker['baseline']==base.hex()))
 beforestate=copy.deepcopy(e.state);beforedisk=f.store.path.read_bytes()
 with patch.object(c,'session_nonce',c.session_nonce+'-stale'):
  out=f.cast(STOP,55)
 assert not e.last_result['accepted'];assert e.state==beforestate;assert f.store.path.read_bytes()==beforedisk
 results.append(dict(case='stale_session_STOP_no_state_or_disk_write',rejected=True))
 # Direct same-scene cleanup preserves native removal and speed restoration.
 out=r.before_leave();assert e.state is None and e.scope is None and not e.handles(STOP)
 rem=[p for p in out if p[4:8]==b'\0\0\x01b'];sp=[p for p in out if len(p)==32 and p[4:8]==b'\0\0\r\xa3'and p[22]==11]
 results.append(dict(case='before_leave_cleanup',state_cleared=True,temporary_removed=True,native_remove_packets=len(rem),speed=[speed.decode(p)for p in sp]))
 assert rem and sp and speed.decode(sp[-1])['walk']==speed.decode(base)['walk']
 assert all(x.get('rejected',True)for x in results if ':snapshot'in x['case']or ':speed_baseline'in x['case'])
except Exception:
 results.append(dict(case='probe_failure',error=traceback.format_exc()))
 raise
finally:
 f.doCleanups()
 paths=[CORE/n for n in('fashion_private_scene.py','native_entry_runtime.py','native_career_speed_owner.py')]+[CORE/'static/learning/test_fashion_private_scene.py']
 facts=dict(schema='fixed-white-egret-entry-authority-independent-review-v1',temporary_fixture_only=True,no_RPM=True,native_calls=False,production_source_edits=False,sources={str(p):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths},probes=results)
 (HERE/'white_egret_entry_authority_review_20261112.json').write_text(json.dumps(facts,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(results,ensure_ascii=False,indent=2))


