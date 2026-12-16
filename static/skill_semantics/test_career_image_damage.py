"""REAL image-RID172 -> sealed alias -> original primary HP/death owner.

Production hooks are observed without replacement. No fake hit,coefficient,
phase or synthetic reflected damage is injected by these tests.
"""
from pathlib import Path
import copy,struct,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.skill_semantics.test_career_image_owner import ImageOwnerTests
from static.dungeons.test_dungeon_runtime import request
from skill_protocol import decode_cast_request
import native_career_image_damage as damage
import native_career_image_runtime as runtime
import native_career_phase_bridge as phase
import native_entry_runtime as entry

class ImageDamageTests(ImageOwnerTests):
 # Reuse helper setup,not inherited lifecycle test duplication.
 def run_hit(self,f,e,b,raw,*,fail=False,alias=True):
  original_finish=phase.finish;original_quote=damage.quote_player;prepared=[];hits=[];source_commits=[]
  def quote(*a,**kw):
   result=original_quote(*a,**kw);hit=damage.quoted_hit(a[0])
   if hit is not None:hits.append(hit)
   return result
  def finish(*a,**kw):
   committed=original_finish(*a,**kw)
   if committed is not None:
    source_commits.append(committed)
    if committed.image is not None:prepared.append(committed.image)
   return committed
  # Production accepts ORIGINAL imageRID172,retains both requests,projects
  # facts,quotes/feedbacks and installs exactly once. Observation-only spies.
  with patch.object(damage,'quote_player',side_effect=quote),patch.object(phase,'finish',side_effect=finish):
   pre=f.r.preflight(0x172,raw);out=pre if pre is not None else f.r.accepted(f.skills.handle_request(0x172,raw)or[])
   self.assertTrue(e.last_result['accepted'],e.last_result);phases=[]
   for _ in range(20):
    packets=f.skills.poll_replies();phases.extend(packets)
    if fail:
     with patch.object(f.store,'_commit',side_effect=OSError('actual mirror primary disk failure')):out.extend(f.r.accepted(packets))
    else:out.extend(f.r.accepted(packets))
    if source_commits:break
    f.clock.advance(.05)
  req=decode_cast_request(raw);cast_record=f.r.casts[(req['spell_id'],req['request_flow'])];mapped=cast_record.get('image_alias')
  return mapped,hits,prepared,out,phases,source_commits
 def test_received_image_rid_native_request_original_damage_once_and_image_feedback(self):
  f,e,b,tx,rx,ctx,*_=self.active(20013001);f.clock.advance(1.01);actor=b.augment(ctx)['image']['actor'];raw=request(20002001,703,actor);before=f.r.boss['hp'];rng=f.r.rng.getstate()
  mapped,hits,prepared,out,phases,commits=self.run_hit(f,e,b,raw)
  self.assertEqual(mapped.raw,raw);self.assertEqual(mapped.original_request,decode_cast_request(raw));self.assertEqual(mapped.original_request['selected_target_id'],actor);self.assertEqual(mapped.resolved_request['selected_target_id'],f.r.boss['actor']);self.assertNotEqual(mapped.original_request,mapped.resolved_request)
  self.assertEqual(f.r.casts[(20002001,703)]['request'],mapped.original_request)
  self.assertEqual(len(hits),1);plan=hits[0].plan;self.assertGreater(plan['damage'],0);self.assertEqual(f.r.boss['hp'][0],before[0]-plan['damage']);self.assertNotEqual(f.r.rng.getstate(),rng)
  self.assertEqual(e.state['career_image_owner']['entities']['jieyu']['hp'],tuple(f.r.boss['hp']));self.assertEqual(len(e.state['career_image_owner']['damage_receipts']),1);self.assertTrue(any(struct.pack('>Q',actor)in p for p in out if int.from_bytes(p[4:8],'big')==0x15f))
  from native_dungeon_packets import _cast_layout,_unit
  visual=next(p for p in out if int.from_bytes(p[4:8],'big')==0x15f and struct.pack('>Q',actor)in p);count=visual[32];offset=33+8*(count-1);self.assertEqual(int.from_bytes(visual[offset:offset+8],'big'),actor)
  ordinary=visual[:offset]+struct.pack('>Q',f.r.boss['actor'])+visual[offset+8:];self.assertEqual(_cast_layout(ordinary)[3].count(37),1)
  self.assertTrue(any(p[22]==26 and int.from_bytes(p[12:20],'big')==actor for p in out if int.from_bytes(p[4:8],'big')==0xda3))
  with self.assertRaises(ValueError):_unit(actor) # No shared kind guard relaxed.
  frozen=copy.deepcopy((f.store.state,e.state,f.r.boss,f.r.rng.getstate()));self.assertEqual(f.r.preflight(0x172,raw),[]);f.r.accepted(phases);self.assertEqual((f.store.state,e.state,f.r.boss,f.r.rng.getstate()),frozen)
 def test_original_huasha_rng_damage_and_source_root_equal_direct_subject_control(self):
  f,e,b,tx,rx,ctx,*_=self.active(20013001);g,j,c,_,_,ct,*_=self.active(20013001);f.clock.advance(1.01);g.clock.advance(1.01)
  image=b.augment(ctx)['image']['actor'];mapped,hits,prepared,out,phases,commits=self.run_hit(f,e,b,request(20002001,704,image));_,control,_,_,_,_=self.run_hit(g,j,c,request(20002001,704,g.r.boss['actor']),alias=False)
  self.assertEqual(hits[0].plan['damage'],control[0].plan['damage']if control else next(v['damage']for k,v in g.events if k=='dungeon_player_hit'));self.assertEqual(f.r.rng.getstate(),g.r.rng.getstate());self.assertEqual(f.r.boss['hp'],g.r.boss['hp']);self.assertEqual(hits[0].phase.issued['root'],20002001)
 def test_mirror_reflects_hp_only_original_drinking_quote_and_rng_stay_immutable(self):
  f,e,b,tx,rx,ctx,*_=self.active(20013001);f.clock.advance(1.01)
  maximum=f.r.boss['dingli'][1];self.assertGreater(maximum,0);f.r.boss['dingli']=(1,maximum)
  image=b.augment(ctx)['image']['actor'];captured=[];prepare=damage.prepare_subject_settlement
  def observe(*a,**kw):
   result=prepare(*a,**kw)
   if result is not None:captured.append(result)
   return result
  with patch.object(damage,'prepare_subject_settlement',side_effect=observe):
   _,hits,_,_,_,commits=self.run_hit(f,e,b,request(20002001,714,image))
  self.assertTrue(captured);original=hits[0].plan;self.assertEqual(original['new_dingli'][0],0)
  self.assertEqual(f.r.boss['dingli'],(1,maximum));self.assertEqual(f.r.boss['hp'],tuple(original['new_hp']))
  self.assertEqual(commits[0].phase.drinking_hits[-1].damage_plan,original)
  settled=captured[0];self.assertEqual(settled.plan['new_dingli'],(1,maximum));self.assertNotEqual(settled.plan['new_dingli'],original['new_dingli'])
  self.assertEqual({k:v for k,v in settled.plan.items()if k!='new_dingli'},{k:v for k,v in original.items()if k!='new_dingli'})
  settled.plan['new_dingli']=(0,maximum)
  with self.assertRaises(ValueError):damage.validate_subject_settlement(settled)
 def test_source_store_pose_and_image_permission_mutation_rejected(self):
  f,e,b,tx,rx,ctx,*_=self.active(20013001);actor=b.augment(ctx)['image']['actor'];mapped=damage.request_alias(f.r,e,request(20002001,705,actor))
  with self.assertRaises(ValueError):damage.request_alias(f.r,e,request(20002001,705,actor,actor=e.actor+1))
  with self.assertRaises(ValueError):damage.select(b,actor,attacker=e.actor+1)
  changed=bytearray(mapped.raw);changed[-1]^=1
  with self.assertRaises(ValueError):damage.validate_request(mapped,bytes(changed))
  f.r.boss['hp']=(f.r.boss['hp'][0]-1,f.r.boss['hp'][1])
  with self.assertRaises(ValueError):damage.validate(mapped.selection)
  fresh=damage.refresh(mapped.selection);self.assertEqual(fresh.target.before['hp'],f.r.boss['hp']);self.assertNotEqual(fresh.token,mapped.selection.token)
  e.state['career_image_owner']['entities']['jieyu']['physical']=(1,2,3,0)
  with self.assertRaises(ValueError):damage.validate(fresh)
 def test_image_direct_damage_store_failure_leaves_both_hp_and_rng_unchanged(self):
  f,e,b,tx,rx,ctx,*_=self.active(20013001);f.clock.advance(1.01);actor=b.augment(ctx)['image']['actor'];before=copy.deepcopy((f.r.boss,f.r.rng.getstate(),e.state));disk=f.store.path.read_bytes()
  mapped,hits,prepared,out,phases,commits=self.run_hit(f,e,b,request(20002001,706,actor),fail=True)
  self.assertTrue(hits);self.assertTrue(prepared);self.assertEqual(f.r.boss,before[0]);self.assertEqual(f.r.rng.getstate(),before[1]);self.assertNotIn('damage_receipts',e.state['career_image_owner']);self.assertEqual(e.state['career_image_owner']['entities']['jieyu']['hp'],before[2]['career_image_owner']['entities']['jieyu']['hp'])
  self.assertEqual(f.store.state.travel['instance']['hp'][str(f.r.boss['actor'])],list(before[0]['hp']))
 def test_actual_mirror_huasha_god0_primary_death_and_original_reward_once(self):
  f,e,b,tx,rx,ctx=self.start();actor=f.r.boss['actor'];f.r.boss['hp']=(50,f.r.boss['hp'][1]);draft=copy.deepcopy(f.store.state);draft.travel['instance']['hp'][str(actor)]=list(f.r.boss['hp']);f.store._commit(draft)
  p,_,_=self.route(f,e,b,20013001);self.answer(f,p);out=self.settle(f,e,runtime.next_prepare(f.r,e))
  packet=out['packets'][0];b.send_packet(tx,packet);rx.recv(4096);self.settle(f,e,runtime.next_prepare(f.r,e));f.clock.advance(1.01)
  mirror=b.augment(ctx)['image']['actor'];raw=request(20002001,707,mirror);mapped,hits,prepared,out,phases,commits=self.run_hit(f,e,b,raw)
  self.assertEqual(len(hits),1);self.assertTrue(hits[0].plan['killed']);self.assertTrue(hits[0].plan['career_drinking']['current_force_critical']);self.assertEqual(f.r.boss['hp'][0],0)
  self.assertEqual(f.store.state.travel['instance']['dead'].count(actor),1);self.assertEqual(len(e.state['career_image_owner']['damage_receipts']),1);self.assertEqual(e.state['career_image_owner']['entities']['jieyu']['phase'],'cleanup')
  before=copy.deepcopy((f.store.state,f.r.rng.getstate()));self.assertEqual(f.r.preflight(0x172,raw),[]);f.r.accepted(phases);self.assertEqual((f.store.state,f.r.rng.getstate()),before)
 def test_damage_only_alias_never_reflects_control_buffs_motion_or_secondary_hit_to_subject(self):
  from native_buff_protocol import build_buff_add
  from native_dungeon_packets import build_unit_powers
  f,e,b,tx,rx,ctx,*_=self.active(20013001);actor=b.augment(ctx)['image']['actor'];mapped=damage.request_alias(f.r,e,request(20002001,708,actor));facts=damage.context(mapped.selection,dict(ctx,root=20002001,flow=708,generation=e.generation+1));subject=f.r.boss['actor']
  original=[dict(kind='control',target=subject,control='knockdown'),dict(kind='pull_target',target=subject),dict(kind='followup_damage',target=subject,source_root=20002001),dict(kind='heal_target',target=e.actor,percent=10),dict(kind='cooldown',skill=20002001,reset=True)]
  routed,deferred=damage.filter_actions(f.r,e,facts,original);self.assertEqual(len(deferred),3);self.assertEqual(routed,original[-2:]);self.assertEqual(original[0]['kind'],'control')
  before={'buffs':{str(subject):{'old':{'id':1,'serial':2,'native':True}}},'status':{'career_controls':{}}};after=copy.deepcopy(before);after['buffs'][str(subject)]['new']={'id':1004,'serial':1,'native':True};after['status']['career_controls'][str(subject)]={'control':'knockdown'};after['self_owner']={'resource':30}
  isolated,removed=damage.isolate_original_target_effects(f.r,e,facts,before,after);self.assertEqual(isolated['buffs'],before['buffs']);self.assertEqual(isolated['status'],before['status']);self.assertEqual(isolated['self_owner'],{'resource':30});self.assertEqual(len(removed),2)
  flat_before=copy.deepcopy(before);flat_before['status'].update(control_actor=subject+1,control_until=100.,control_ready=99.)
  flat_after=copy.deepcopy(flat_before);flat_after['status'].update(control_actor=subject,control_until=115.,control_ready=102.)
  isolated,proof=damage.isolate_original_target_effects(f.r,e,facts,flat_before,flat_after);self.assertEqual(isolated,flat_before);self.assertTrue(any(x.get('path')==('status','flat_control')for x in proof))
  other_after=copy.deepcopy(flat_before);other_after['status'].update(control_actor=subject+2,control_until=117.)
  isolated,proof=damage.isolate_original_target_effects(f.r,e,facts,flat_before,other_after);self.assertEqual(isolated,other_after)
  buff=build_buff_add(subject,1004,e.actor,1,1000);hp=build_unit_powers(subject,hp=f.r.boss['hp']);other=build_buff_add(subject,1004,e.actor,88,1000);packets,declined=damage.sanitize_original_packets(f.r,e,facts,[buff,hp,other],removed);self.assertEqual(packets,[hp,other]);self.assertEqual(len(declined),1)
  with self.assertRaises(ValueError):damage.sanitize_original_packets(f.r,e,dict(facts,flow=709),[buff],removed)
  with self.assertRaises(ValueError):damage.sanitize_original_packets(f.r,e,facts,[buff],tuple(removed))
  from native_buff_protocol import build_buff_remove
  clear=copy.deepcopy(before);clear['buffs'][str(subject)].clear();_,proof=damage.isolate_original_target_effects(f.r,e,facts,before,clear)
  old_remove=build_buff_remove(subject,1,2);unrelated=build_buff_remove(subject,1,3);kept,d=damage.sanitize_original_packets(f.r,e,facts,[old_remove,unrelated],proof);self.assertEqual(kept,[unrelated]);self.assertEqual(len(d),1)
 def test_phase_refresh_accepts_only_new_hp_keeps_image_identity_pose_and_original_raw(self):
  f,e,b,tx,rx,ctx,*_=self.active(20013001);actor=b.augment(ctx)['image']['actor'];alias=damage.request_alias(f.r,e,request(20002001,709,actor));row=e.state['career_image_owner']['entities']['jieyu'];row['hp']=(row['hp'][0]-1,row['hp'][1]);row['damage_hp_policy']=damage.POLICY
  facts=damage.phase_context(alias,ctx,root=20002001,flow=709);self.assertEqual(facts['client_selected_image'],actor);self.assertEqual(alias.original_request['selected_target_id'],actor)
  with self.assertRaises(ValueError):damage.phase_context(alias,ctx,root=20007001,flow=709)

# Inherited helper methods are intentionally used;omit inherited test methods.
def load_tests(loader,tests,pattern):
 suite=unittest.TestSuite()
 for name in ImageDamageTests.__dict__:
  if name.startswith('test_'):suite.addTest(ImageDamageTests(name))
 return suite
if __name__=='__main__':unittest.main()
