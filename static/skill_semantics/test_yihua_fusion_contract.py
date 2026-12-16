"""醉笛梦花真实文心选择、172入口、镜像RID及原Store回归。"""
import copy,socket,struct,unittest
from unittest.mock import patch
from career_profiles import load_profiles
from native_career_description_gate import project
from native_fusion import quote
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics import test_career_image_owner as images
from static.skill_semantics import test_career_image_damage as damage_tests
from static.skill_semantics import test_yihua_description_contract as current

QISHA=20013011;POJUN=20013016


class YihuaFusionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=load_profiles(200)
 def start(self,gender=0,serial=10):
  p=quote(dict(actor_id=fixture.ACTOR,career=9,level=200),project(self.profiles[9]),{},dict(action='merge',serial=serial,op=0))['prepared_profile']
  f=fixture.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills
  f.c.role=dict(actor_id=e.actor,career=9,model=struct.pack('>I',gender).hex());f.c.session_nonce='yihua-fusion-test'
  from native_solo_team import SoloTeam
  f.c.team=SoloTeam(f.c.role,f.c.session_nonce,lambda:{},f.emit,clock=f.clock)
  f.r.boss.update(super_armor=False,control_immune=False)
  x,y,z,l=f.r.boss['physical'];f.f.terrain.point=(x-100,y,z,l)
  tx,rx=socket.socketpair();self.addCleanup(tx.close);self.addCleanup(rx.close);rx.settimeout(.05);f.c.connection=tx
  from native_entry_runtime import _snapshot
  from native_career_image_runtime import attach
  from native_career_image_owner import POLICY
  ctx=_snapshot(f.r,dict(spell=0,observe_only=True));b=attach(f.r,e,tx,ctx,local_mapping_policy=POLICY)
  return f,e,b,tx,rx,ctx
 route=images.ImageOwnerTests.route
 settle=images.ImageOwnerTests.settle
 answer=images.ImageOwnerTests.answer
 active=images.ImageOwnerTests.active
 run_hit=damage_tests.ImageDamageTests.run_hit
 cast=current.YihuaDescriptionTests.cast
 pump=current.YihuaDescriptionTests.full_pump
 def test_qisha_actual_activation_immediate_seven_layers_and_image_source(self):
  f,e,b,tx,rx,ctx=self.start();hp=f.r.boss['hp'];p,installed,_=self.route(f,e,b,QISHA)
  self.assertTrue(e.last_result['accepted'],e.last_result)
  s=e.state['career_semantics']['9']['statuses']['zuidi']
  self.assertEqual((s['source'],s['start'],s['until']),(QISHA,100,133.5))
  self.assertEqual(f.r.cooldowns[QISHA],160);self.assertEqual(f.r.boss['hp'],hp)
  self.assertTrue(installed);self.assertEqual(p.after['entities']['jieyu']['source_root'],QISHA)
  self.assertFalse({20013001,20009001}&set(e.profile['skills']))
 def test_actual_boss_damage_and_crit_layers_at_each_boundary(self):
  import native_career_phase_bridge as bridge
  for elapsed,crit in((1,.7),(16,.7),(18.5,.6),(26,.3),(31,.1),(33.5,0)):
   f,e,b,*_=self.start();self.route(f,e,b,QISHA);self.pump(f,.1);f.clock.now=100+elapsed;seen=[];real=bridge.bind_math
   def capture(v,**kw):
    m=real(v,**kw);seen.append((m.damage_factor,m.crit_damage_add));return m
   with patch.object(bridge,'bind_math',capture):self.cast(f,e,20007001,700);self.pump(f,.5)
   self.assertTrue(seen,f.events[-8:]);self.assertEqual(set(seen),{(2.2 if crit else 2.,crit)})
 def test_qisha_normal_enemy_has_no_boss_bonus_and_old_tiandi_knacks_do_not_apply(self):
  import native_career_phase_bridge as bridge
  f,e,b,*_=self.start();f.r.boss['original_definition']=dict(attributes=dict(enumNpcType='ET_NORMAL'))
  self.route(f,e,b,QISHA);self.pump(f,1.1);seen=[];real=bridge.bind_math
  def capture(v,**kw):
   m=real(v,**kw);seen.append((m.damage_factor,m.crit_damage_add,m.force_crit));return m
  with patch.object(bridge,'bind_math',capture):self.cast(f,e,20007001,700);self.pump(f,.5)
  self.assertEqual(set(seen),{(2.,.7,False)})
 def test_fusion_mirror_actual_native_delivery_original_hit_and_hp_once(self):
  from static.dungeons.test_dungeon_runtime import request
  f,e,b,tx,rx,ctx,*_=self.active(QISHA);f.clock.advance(1.01);actor=b.augment(ctx)['image']['actor'];hp=f.r.boss['hp'][0]
  mapped,hits,prepared,out,phases,commits=self.run_hit(f,e,b,request(20002001,703,actor))
  self.assertEqual(mapped.original_request['selected_target_id'],actor);self.assertEqual(len(hits),1)
  self.assertGreater(hits[0].plan['damage'],0);self.assertEqual(f.r.boss['hp'][0],hp-hits[0].plan['damage'])
  self.assertEqual(len(e.state['career_image_owner']['damage_receipts']),1)
  self.assertEqual(e.state['career_image_owner']['entities']['jieyu']['source_root'],QISHA)
  frozen=copy.deepcopy((e.state,f.store.state,f.r.boss,f.r.rng.getstate()));f.r.accepted(phases)
  self.assertEqual((e.state,f.store.state,f.r.boss,f.r.rng.getstate()),frozen)
 def test_failed_initial_store_no_buff_cooldown_or_image_and_retry_works(self):
  f,e,b,*_=self.start();before=copy.deepcopy((e.state,f.store.state,f.r.cooldowns,f.effect.powers));disk=f.store.path.read_bytes()
  self.route(f,e,b,QISHA,fail=True)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.store.state,f.r.cooldowns,f.effect.powers),before)
  self.assertEqual(f.store.path.read_bytes(),disk);self.assertFalse(b.pending_outbox())
  self.route(f,e,b,QISHA,602);self.assertTrue(e.last_result['accepted'],e.last_result)
 def test_failed_mirror_damage_keeps_hp_rng_and_retry_single_receipt(self):
  from static.dungeons.test_dungeon_runtime import request
  f,e,b,tx,rx,ctx,*_=self.active(QISHA);f.clock.advance(1.01);actor=b.augment(ctx)['image']['actor']
  before=copy.deepcopy((f.r.boss,f.r.rng.getstate()));_,hits,_,_,phases,_=self.run_hit(f,e,b,request(20002001,703,actor),fail=True)
  self.assertTrue(hits);self.assertEqual((f.r.boss,f.r.rng.getstate()),before)
  self.assertFalse(e.state['career_image_owner'].get('damage_receipts'));f.clock.advance(.31);f.r.accepted(phases)
  self.assertEqual(len(e.state['career_image_owner']['damage_receipts']),1)
 def test_actual_mirror_expires_at_five_seconds_while_zuidi_continues(self):
  import native_career_image_damage as image_damage
  f,e,b,tx,rx,ctx,*_=self.active(QISHA);actor=b.augment(ctx)['image']['actor'];f.clock.now=105
  with self.assertRaises(ValueError):image_damage.select(b,actor,attacker=e.actor)
  self.assertEqual(e.state['career_semantics']['9']['statuses']['zuidi']['until'],133.5)
 def test_pojun_rejects_npc_without_payment_or_state(self):
  f,e,b,*_=self.start(serial=23);before=copy.deepcopy((e.state,f.store.state,f.r.cooldowns,f.effect.powers));self.route(f,e,b,POJUN)
  self.assertFalse(e.last_result['accepted']);self.assertIn('敌方玩家',e.last_result['reason'])
  self.assertEqual((e.state,f.store.state,f.r.cooldowns,f.effect.powers),before)
 def test_qisha_twenty_metre_and_layer_admission(self):
  for mode in('outside','layer'):
   f,e,b,*_=self.start();x,y,z,l=f.r.boss['physical'];f.f.terrain.point=(x-2001,y,z,l)if mode=='outside'else(x-100,y,z,l+1)
   before=copy.deepcopy((e.state,f.store.state,f.r.cooldowns));self.route(f,e,b,QISHA)
   self.assertFalse(e.last_result.get('accepted',False));self.assertEqual((e.state,f.store.state,f.r.cooldowns),before)
 def test_separation_revokes_buff_image_and_restores_roots(self):
  f,e,b,tx,rx,ctx,*_=self.active(QISHA)
  p=quote(dict(actor_id=e.actor,career=9,level=200),e.profile,dict(version=1,selected_serial=10,backup=[]),dict(action='separate',serial=10,op=1))['prepared_profile']
  f.store._commit(copy.deepcopy(f.store.state));f.c.profile=p;f.skills.update_profile(p)
  self.assertNotIn('zuidi',e.state['career_semantics']['9']['statuses']);self.assertFalse(e.handles(QISHA))
  self.assertTrue({20013001,20009001}<=set(e.profile['skills']))
  with self.assertRaises(ValueError):b.augment(ctx)
 def test_crossing_decay_boundary_rejects_prepared_hit_before_store(self):
  import native_career_phase_bridge as bridge
  f,e,b,*_=self.start();self.route(f,e,b,QISHA);self.pump(f,.1);f.clock.now=118.1;self.cast(f,e,20007001,700)
  before=copy.deepcopy((f.store.state,f.r.boss,f.r.rng.getstate()));real=bridge.finish
  def expire(*args,**kw):f.clock.now=118.51;return real(*args,**kw)
  with patch.object(bridge,'finish',expire):self.pump(f,.3)
  self.assertEqual((f.store.state,f.r.boss,f.r.rng.getstate()),before)
 def test_longzhu_hit_does_not_adjust_removed_jieyu_or_fusion_cd(self):
  f,e,b,*_=self.start();self.route(f,e,b,QISHA);self.pump(f,1.1);f.r.rng.seed(2);self.cast(f,e,20007001,700);self.pump(f,.5)
  self.assertLess(f.r.boss['hp'][0],700000);self.assertNotIn(20013001,f.r.cooldowns);self.assertEqual(f.r.cooldowns[QISHA],160)
 def test_actual_dayin_pulse_consumes_fusion_boss_and_critical_damage(self):
  import native_career_tick_owner as tick,native_career_image_runtime as runtime,native_career_action_owner as actions
  from native_local_server import wire
  f,e,b,tx,rx,ctx=self.start();self.route(f,e,b,QISHA);self.pump(f,1.1)
  # 先完成已付款七杀幻象交付，腾出单一原outbox；随后正常大音创建独立实体。
  packet=b.pending_outbox()[0];b.send_packet(tx,packet);self.assertEqual(rx.recv(8192),wire(packet));self.settle(f,e,runtime.next_prepare(f.r,e))
  p,_,_=self.route(f,e,b,20003001,700);self.answer(f,p);out=self.settle(f,e,runtime.next_prepare(f.r,e))
  packet=out['packets'][0];b.send_packet(tx,packet);rx.recv(8192);self.settle(f,e,runtime.next_prepare(f.r,e));f.clock.advance(1.01)
  seen=[];real=actions.bind_modifiers
  def capture(v,**kw):
   m=real(v,**kw);seen.append((m.damage_factor,m.crit_damage_add));return m
  from static.skill_semantics.test_yihua_dayin_owner import DayinProductionTests
  helper=DayinProductionTests()
  with patch.object(actions,'bind_modifiers',capture):proposal=helper.pulse(f,f.r,e)
  self.assertTrue(proposal.action.quotes);self.assertEqual(set(seen),{(1.1,.7)});tick.commit(proposal)
 def test_suppression_cleanse_consumer_does_not_remove_airborne_or_bind(self):
  from native_entry_runtime import _snapshot
  import native_career_effects as effects
  from native_career_target_registry import bind
  f,e,b,tx,rx,ctx=self.start();self.route(f,e,b,QISHA)
  for kind in('suppression','airborne','bind'):
   state=copy.deepcopy(e.state);state['status'].setdefault('career_controls',{})[str(e.actor)]=dict(control=kind,scope=list(ctx['scope']),until=110,source=999)
   facts=dict(_snapshot(f.r,dict(spell=0,observe_only=True)),root=QISHA,now=100)
   p=effects.prepare(e,[dict(kind='clear_control',source_root=QISHA,target=e.actor,states=['suppression'])],state,facts,registry=bind(f.r,e,facts),cooldowns=f.r.cooldowns)
   self.assertEqual(str(e.actor)in p.state['status']['career_controls'],kind!='suppression')
 def test_pending_dayin_spawn_does_not_drop_following_fusion_image(self):
  import native_career_image_runtime as runtime
  f,e,b,tx,rx,ctx=self.start();p,_,_=self.route(f,e,b,20003001,700);self.answer(f,p)
  self.settle(f,e,runtime.next_prepare(f.r,e));original=b.pending_outbox()[0]
  self.pump(f,1.1);p,_,_=self.route(f,e,b,QISHA,701);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertIsNotNone(p);self.assertEqual(p.after['entities']['jieyu']['source_root'],QISHA)
  self.assertEqual(b.pending_outbox(),(original,));self.answer(f,p)
  b.send_packet(tx,original);rx.recv(8192);self.settle(f,e,runtime.next_prepare(f.r,e))
  out=self.settle(f,e,runtime.next_prepare(f.r,e));spawn=out['packets'][0];b.send_packet(tx,spawn);rx.recv(8192)
  self.settle(f,e,runtime.next_prepare(f.r,e))
  self.assertEqual(b.augment(ctx,purpose='jieyu')['image']['parent_cast'],f'{QISHA}:{e.generation}:701')


class YihuaFusionTeamTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=load_profiles(200)
 def peer(self,*args,**kwargs):
  from static.skill_semantics.test_career_team_effects import TeamEffectTests
  return TeamEffectTests.peer(self,*args,**kwargs)
 def ready(self):
  from static.skill_semantics.test_career_team_effects import TeamEffectTests
  TeamEffectTests.ready(self,source_career=9,career=1);f,w,e=self.source
  f.c.role.update(career=9,model='00000000')
  p=quote(dict(actor_id=e.actor,career=9,level=200),project(self.profiles[9]),{},dict(action='merge',serial=10,op=0))['prepared_profile']
  f.c.profile=p;f.skills.update_profile(p)
  for f,w,e in(self.source,self.target):
   x,y,z,l=w.boss['physical'];f.f.terrain.point=(x-100,y,z,l);w.c.team.refresh_effects()
  self.send(self.source,QISHA,900);self.source[1].c.team.refresh_effects()
 def send(self,peer,root,flow):
  f,w,e=peer;return current.YihuaDescriptionTests.cast(self,f,e,root,flow)
 def damage(self):
  import native_career_phase_bridge as bridge
  seen=[];real=bridge.bind_math
  def capture(v,**kw):
   m=real(v,**kw);seen.append(m.crit_damage_add);return m
  with patch.object(bridge,'bind_math',capture):self.send(self.target,16108001,901);current.YihuaDescriptionTests.full_pump(self,self.target[0],.2)
  self.assertTrue(seen);return set(seen)
 def test_real_teammate_immediate_seven_layers_decay_and_expiry(self):
  from static.skill_semantics.test_career_team_effects import TeamEffectTests
  for elapsed,crit in((0,.7),(16,.7),(18.5,.6),(26,.3),(33.5,0)):
   self.ready();TeamEffectTests.advance(self,elapsed);before=copy.deepcopy(self.source[2].state)
   self.assertEqual(self.damage(),{crit});self.assertEqual(self.source[2].state,before);self.doCleanups()
 def test_actual_leave_scope_layer_stale_source_revoke_party_buff(self):
  from static.skill_semantics.test_career_team_effects import TeamEffectTests
  for mode in('leave','outside','layer','stale','dead'):
   self.ready();f,w,e=self.source
   if mode=='leave':self.registry.leave(w.c.team.lease)
   elif mode=='stale':TeamEffectTests.advance(self,1.01,publish=False)
   elif mode=='dead':
    draft=copy.deepcopy(w.store.state);draft.powers[0]=(0,draft.powers[0][1]);w.store._commit(draft);w.c.team.refresh_effects()
   else:
    x,y,z,l=f.f.terrain.point;f.f.terrain.point=(x+2501,y,z,l)if mode=='outside'else(x,y,z,l+1);w.c.team.refresh_effects()
   self.assertEqual(self.damage(),{0});self.doCleanups()
 def test_team_leave_after_quote_rejects_actual_hp_store(self):
  import native_career_phase_bridge as bridge
  self.ready();f,w,e=self.target;self.send(self.target,16108001,901);f.clock.advance(.03);packets=f.skills.poll_replies()
  before=copy.deepcopy((e.state,w.store.state,w.boss,w.rng.getstate()));real=bridge.finish
  def leave(*args,**kw):self.registry.leave(self.source[1].c.team.lease);return real(*args,**kw)
  with patch.object(bridge,'finish',leave):w.accepted(packets)
  self.assertEqual((e.state,w.store.state,w.boss,w.rng.getstate()),before)


class YihuaFusionPublicTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from static.skill_semantics.test_yihua_dayin_owner import DayinProductionTests
  DayinProductionTests.setUpClass()
 def active(self):
  from static.skill_semantics.test_yihua_dayin_owner import DayinProductionTests
  import native_career_image_runtime as runtime
  h=DayinProductionTests();self.addCleanup(h.doCleanups);h.profiles=load_profiles(200)
  h.profiles[9]=quote(dict(actor_id=fixture.ACTOR,career=9,level=200),project(h.profiles[9]),{},dict(action='merge',serial=10,op=0))['prepared_profile']
  f,w,e,b,tx,rx,ctx,targets=h.start(public=True)
  from native_solo_team import SoloTeam
  w.c.team=SoloTeam(w.c.role,w.c.session_nonce,lambda:{},w.emit,clock=f.clock)
  current.YihuaDescriptionTests.cast(self,f,e,QISHA,601,targets[0])
  for job in b._jobs.values():w.terrain.results[job.ticket]=dict(scene=job.scope[2],points=[dict(**q,ok=True,physical_z=job.origin[2],wire_z=round(job.target.wire[2]))for q in job.points])
  out=images.ImageOwnerTests.settle(self,f,e,runtime.next_prepare(w,e));packet=out['packets'][0]
  b.send_packet(tx,packet);rx.recv(8192);images.ImageOwnerTests.settle(self,f,e,runtime.next_prepare(w,e));f.clock.now+=1.01
  return f,w,e,b,tx,rx,ctx,targets
 def test_public_mirror_uses_actual_one_subject_hp_and_preserves_unhit_target(self):
  import native_career_image_damage as damage
  f,w,e,b,tx,rx,ctx,targets=self.active();actor=b.augment(ctx)['image']['actor'];before={a:w.state['mobs'][a]['hp']for a in targets}
  image_wire=e.state['career_image_owner']['entities']['jieyu']['wire']
  node=w.state['mobs'][targets[0]];x,y,z,l=node['physical_position'];node['physical_position']=(x+100,y,z,l)
  x,y,z,l=node['wire_position'];node['wire_position']=(int(x)+100,int(y),int(z),l)
  hits=[];real=damage.quote_player
  def capture(*args,**kwargs):
   value=real(*args,**kwargs);hit=damage.quoted_hit(args[0])
   if hit is not None:hits.append(hit)
   return value
  with patch.object(damage,'quote_player',capture):
   packets=current.YihuaDescriptionTests.cast(self,f,e,20002001,703,actor)
   for _ in range(12):packets.extend(w.accepted(f.skills.poll_replies()));f.clock.now+=.05
  self.assertEqual(len(hits),1);self.assertGreater(hits[0].plan['damage'],0)
  self.assertEqual(w.state['mobs'][targets[0]]['hp'][0],before[targets[0]][0]-hits[0].plan['damage'])
  self.assertEqual(w.state['mobs'][targets[-1]]['hp'],before[targets[-1]])
  self.assertTrue(b.augment(ctx)['image']['alive'])
  event=b'\x01'+b''.join(int(v).to_bytes(3,'big')for v in image_wire[:3])
  self.assertTrue(any(event in packet for packet in packets))
 def test_public_subject_replacement_revokes_old_fusion_mirror(self):
  import native_career_image_damage as damage
  f,w,e,b,tx,rx,ctx,targets=self.active();actor=b.augment(ctx)['image']['actor'];target=targets[0]
  w.state['mobs'][target]=copy.deepcopy(w.state['mobs'][target]);w.state['mobs'][target]['generation']+=1
  with self.assertRaises(ValueError):damage.select(b,actor,attacker=e.actor)


if __name__=='__main__':unittest.main()
