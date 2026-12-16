"""队友独立镜像目标、原172费用入口；不以本地同号NPC代替本体。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics.test_career_image_team import ImageTeamTests
from static.dungeons.test_dungeon_runtime import request
from native_career_target_registry import bind,selected,validate
from native_entry_runtime import _snapshot
import native_career_image_remote as remote


class RemoteImageTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):ImageTeamTests.setUpClass();cls.profiles=ImageTeamTests.profiles
 def peer(self,actor,career=0,group=None):
  if career==1:career=getattr(self,'attacker_career',1)
  peer=ImageTeamTests.peer(self,actor,career=career,group=group)
  peer[1].c.role.update(career=career,model='00000000')
  if career==11:
   from native_career_sister_runtime import SisterRuntime
   f,w,e=peer;c=w.c;c.dungeon=w;c.world_mobs=None;c.npcs.map_id=w.context['map_id']
   c.sister_runtime=SisterRuntime(c,c.connection,f.emit);c.sister_runtime.scene_loaded(c.npcs.map_id)
  return peer
 ready=ImageTeamTests.ready
 activate=ImageTeamTests.activate
 packets=ImageTeamTests.packets
 deliver=ImageTeamTests.deliver
 def raw(self,root=16101001,flow=809):
  actor=self.owner.augment(self.context,purpose='jieyu')['image']['actor'];raw=request(root,flow,actor)
  return raw[:16]+self.target[2].actor.to_bytes(8,'big')+raw[24:]
 def start_cast(self,root=16101001,flow=809):
  f,w,e=self.target;raw=self.raw(root,flow);pre=w.preflight(0x172,raw)
  self.assertIsNone(pre);packets=f.skills.handle_request(0x172,raw)
  self.assertTrue(e.last_result['accepted'],e.last_result)
  return packets
 def test_target_is_remote_puppet_identity_with_actual_source_defense(self):
  self.ready();self.deliver();f,w,e=self.target;actor=self.owner.augment(self.context)['image']['actor']
  context=_snapshot(w,dict(spell=0,observe_only=True));registry=bind(w,e,context);target=selected(registry,actor)
  self.assertIs(type(target),remote.RemoteTarget);self.assertEqual(target.actor,actor)
  self.assertEqual(target.before['subject_identity'],id(self.source[1].boss));self.assertEqual(target.before['hp'],self.source[1].boss['hp'])
  self.assertNotEqual(target.actor,w.boss['actor']);self.assertTrue(validate(target))
  self.assertEqual(target.selection.offer['combat']['stats']['external_defense'],self.source[1]._npc().stats.external_defense)
 def test_receiver_must_actually_receive_spawn_and_hp_before_selection(self):
  self.ready();f,w,e=self.target;actor=self.owner.augment(self.context)['image']['actor']
  with self.assertRaisesRegex(ValueError,'actually reach'):remote.select(w,e,actor)
  packets=self.packets();self.deliver(packets[:1])
  with self.assertRaisesRegex(ValueError,'actually reach'):remote.select(w,e,actor)
  self.deliver(packets[1:]);self.assertIsNotNone(remote.select(w,e,actor))
 def test_actual_normal_cast_keeps_mirror_id_without_local_npc_alias(self):
  self.ready();self.deliver();f,w,e=self.target;before=copy.deepcopy((w.boss,self.source[1].boss));self.start_cast()
  cast=w.casts[(16101001,809)];proof=cast['image_alias']
  self.assertIs(type(proof),remote.Request);self.assertEqual(proof.raw,self.raw())
  self.assertEqual(cast['entry_scope']['boss'],proof.selection.offer['actor'])
  self.assertEqual((w.boss,self.source[1].boss),before)
 def test_foreign_request_actor_and_unlearned_leaf_rejected_before_cost(self):
  self.ready();self.deliver();f,w,e=self.target
  from skill_protocol import decode_cast_request
  raw=self.raw();before=copy.deepcopy((w.store.state,e.state,w.cooldowns))
  wrong=raw[:16]+self.source[2].actor.to_bytes(8,'big')+raw[24:]
  with self.assertRaisesRegex(ValueError,'identity'):remote.request(w,e,wrong,decode_cast_request(wrong))
  unknown=self.raw(root=11150403)
  with self.assertRaisesRegex(ValueError,'unlearned'):remote.request(w,e,unknown,decode_cast_request(unknown))
  self.assertEqual((w.store.state,e.state,w.cooldowns),before)
 def test_source_hp_or_defense_revision_invalidates_prior_quote_selection(self):
  self.ready();self.deliver();f,w,e=self.target;actor=self.owner.augment(self.context)['image']['actor']
  selection=remote.select(w,e,actor);source=self.source[1];source.boss['dingli']=(0,source.boss['dingli'][1]);source.c.team.refresh_effects()
  with self.assertRaisesRegex(ValueError,'HP/defense'):remote.validate(selection)
  self.assertTrue(remote.validate(selection,combat=False))
 def test_cost_store_failure_does_not_pay_or_change_either_npc(self):
  self.ready();self.deliver();f,w,e=self.target;raw=self.raw();w.preflight(0x172,raw)
  before=copy.deepcopy((w.store.state,e.state,w.cooldowns,w.boss,self.source[1].boss))
  with patch.object(w.store,'_commit',side_effect=OSError('remote image cast Store failed')):f.skills.handle_request(0x172,raw)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((w.store.state,e.state,w.cooldowns,w.boss,self.source[1].boss),before)
 def test_actual_default_requests_source_tick_damage_then_ack_hit_once(self):
  import native_career_image_transfer as transfer
  import native_career_tick_owner as ticks
  self.ready();self.deliver();f,w,e=self.target;source_f,source_w,source_e=self.source
  before=copy.deepcopy(w.boss);hp=source_w.boss['hp'][0];out=self.start_cast()
  w.accepted(out or[])
  for _ in range(10):
   if transfer.blocked(e):break
   f.clock.advance(.05);source_f.clock.advance(.05);self.now+=.05
   source_w.c.team.refresh_effects();w.c.team.refresh_effects();w.accepted(f.skills.poll_replies())
  self.assertTrue(transfer.blocked(e),f.events[-8:]);pending=e._remote_image_pending
  self.assertGreater(pending.result['damage'],0);self.assertEqual(source_w.boss['hp'][0],hp)
  w.c.team.refresh_effects();ticks.bind(source_w,source_e);proposal=ticks.prepare(source_e)
  self.assertTrue(proposal.action.quotes);ticks.commit(proposal);source_w.c.team.refresh_effects()
  self.assertEqual(source_w.boss['hp'][0],hp-pending.result['damage']);self.assertEqual(w.boss,before)
  output=f.skills.poll_replies();self.assertFalse(transfer.blocked(e),f.events[-8:])
  self.assertTrue(output);self.assertTrue(pending.phase['done']);self.assertEqual(w.boss,before)
  old=copy.deepcopy((source_w.boss,w.boss,e.state));w.accepted([pending.raw]);self.assertEqual((source_w.boss,w.boss,e.state),old)
 def pending_hit(self,root=16101001,flow=810):
  import native_career_image_transfer as transfer
  f,w,e=self.target;sf,sw,se=self.source
  out=self.start_cast(root,flow);w.accepted(out or[])
  for _ in range(25):
   if transfer.blocked(e):break
   f.clock.advance(.05);sf.clock.advance(.05);self.now+=.05
   sw.c.team.refresh_effects();w.c.team.refresh_effects();w.accepted(f.skills.poll_replies())
  self.assertTrue(transfer.blocked(e),f.events[-8:]);return e._remote_image_pending
 def receive_hit(self):
  import native_career_tick_owner as ticks
  f,w,e=self.source;self.target[1].c.team.refresh_effects();ticks.bind(w,e)
  proposal=ticks.prepare(e)
  if proposal is None:
   from static.skill_semantics.test_career_team_effects import TeamEffectTests
   TeamEffectTests.advance(self,.26);proposal=ticks.prepare(e)
  self.assertIsNotNone(proposal);self.assertTrue(proposal.action.quotes);ticks.commit(proposal);w.c.team.refresh_effects()
  return proposal
 def test_receiver_store_failure_keeps_hp_ack_and_reward_then_retries_once(self):
  import native_career_tick_owner as ticks
  import native_career_image_transfer as transfer
  self.ready();self.deliver();pending=self.pending_hit();f,w,e=self.source;self.target[1].c.team.refresh_effects();ticks.bind(w,e)
  proposal=ticks.prepare(e);before=copy.deepcopy((e.state,w.boss,w.store.state,w.rng.getstate()));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('receiver Store failed')):
   with self.assertRaises(OSError):ticks.commit(proposal)
  self.assertEqual((e.state,w.boss,w.store.state,w.rng.getstate()),before);self.assertEqual(w.store.path.read_bytes(),disk)
  self.receive_hit();hp=w.boss['hp'];self.target[0].skills.poll_replies()
  self.assertFalse(transfer.blocked(self.target[2]));self.assertEqual(len(e.state['status'][transfer.ACK]),1)
  ticks.poll(e);self.assertEqual(w.boss['hp'],hp)
 def test_attacker_ack_store_failure_does_not_repeat_source_hp_or_rng(self):
  import native_career_image_transfer as transfer
  self.ready();self.deliver();pending=self.pending_hit();self.receive_hit();f,w,e=self.target
  before=copy.deepcopy((e.state,w.store.state,w.rng.getstate()));hp=self.source[1].boss['hp'];disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('attacker ACK Store failed')):f.skills.poll_replies()
  self.assertTrue(transfer.blocked(e));self.assertEqual((e.state,w.store.state,w.rng.getstate()),before)
  self.assertEqual(w.store.path.read_bytes(),disk);self.assertEqual(self.source[1].boss['hp'],hp)
  f.skills.poll_replies();self.assertFalse(transfer.blocked(e));self.assertEqual(self.source[1].boss['hp'],hp)
  self.assertEqual(len(e.state['status'][transfer.DONE]),1)
 def test_new_cast_success_cancels_uncommitted_hit_failed_payment_preserves_it(self):
  import native_career_image_transfer as transfer
  import native_career_tick_owner as ticks
  self.ready();self.deliver();pending=self.pending_hit();f,w,e=self.target;sf,sw,se=self.source
  w.c.team.refresh_effects();ticks.bind(sw,se);old=ticks.prepare(se)
  raw=self.raw(16108001,811);self.assertIsNone(w.preflight(0x172,raw))
  before=copy.deepcopy((e.state,w.store.state,w.cooldowns))
  with patch.object(w.store,'_commit',side_effect=OSError('new cast payment failed')):f.skills.handle_request(0x172,raw)
  self.assertFalse(e.last_result['accepted']);self.assertIs(e._remote_image_pending,pending)
  self.assertEqual((e.state,w.store.state,w.cooldowns),before)
  raw=self.raw(16108001,812);self.assertIsNone(w.preflight(0x172,raw));f.skills.handle_request(0x172,raw)
  self.assertTrue(e.last_result['accepted']);self.assertFalse(transfer.blocked(e));self.assertTrue(pending.phase['remote_cancelled'])
  with self.assertRaisesRegex(ValueError,'Remote image'):ticks.commit(old)
  self.assertEqual(sw.boss['hp'][0],700000)
 def test_roll_interrupts_uncommitted_mirror_hit_after_successful_original_payment(self):
  from native_offline_learning import decorate_profile
  import native_career_image_transfer as transfer
  self.ready();self.deliver();f,w,e=self.target;profile=decorate_profile(e.profile);w.c.profile=profile;f.skills.update_profile(profile)
  pending=self.pending_hit();raw=self.raw(1107005,813);self.assertIsNone(w.preflight(0x172,raw))
  packets=f.skills.handle_request(0x172,raw);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertFalse(transfer.blocked(e));self.assertTrue(pending.phase['remote_cancelled']);self.assertTrue(packets)
  self.assertEqual(self.source[1].boss['hp'][0],700000)
 def test_new_cast_after_committed_hit_confirms_reward_before_new_generation(self):
  import native_career_image_transfer as transfer
  self.attacker_career=9;self.ready();self.deliver();f,w,e=self.target;f.effect.powers[9]=(0,100)
  p=self.pending_hit(20007001,825);self.receive_hit();hp=self.source[1].boss['hp'];raw=self.raw(20002001,826)
  self.assertIsNone(w.preflight(0x172,raw));out=f.skills.handle_request(0x172,raw)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(f.effect.powers[9][0],40) # 已确认漱玉30＋新花杀原施放10。
  self.assertFalse(transfer.blocked(e));self.assertTrue(p.phase['done']);self.assertEqual(self.source[1].boss['hp'],hp)
  self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x15f for p in w.accepted(out)))
 def test_member_leaves_between_receiver_prepare_and_commit_rejects(self):
  import native_career_tick_owner as ticks
  self.ready();self.deliver();self.pending_hit();f,w,e=self.source;self.target[1].c.team.refresh_effects();ticks.bind(w,e)
  proposal=ticks.prepare(e);before=copy.deepcopy((w.boss,w.store.state));self.registry.leave(self.target[1].c.team.lease)
  with self.assertRaisesRegex(ValueError,'Remote image'):ticks.commit(proposal)
  self.assertEqual((w.boss,w.store.state),before)
 def test_real_lethal_hit_original_source_death_reward_once(self):
  import native_career_image_transfer as transfer
  self.ready(active=False);f,w,e=self.source
  draft=copy.deepcopy(w.store.state);draft.travel['instance']['hp'][str(w.boss['actor'])]=[1,w.boss['hp'][1]];w._commit(draft)
  w.boss['hp']=(1,w.boss['hp'][1]);self.activate();self.deliver();pending=self.pending_hit()
  self.assertTrue(pending.result['killed']);calls=[]
  def reward(*a):calls.append(a[:2]);return []
  w.reward_provider=reward;self.receive_hit();self.target[0].skills.poll_replies()
  self.assertFalse(transfer.blocked(self.target[2]),self.target[0].events[-8:]);self.assertEqual(w.boss['hp'][0],0)
  self.assertEqual(len(calls),1);self.assertEqual(w.store.state.travel['instance']['dead'].count(w.boss['actor']),1)
  import native_career_tick_owner as ticks
  ticks.poll(e);self.target[1].accepted([pending.raw]);self.assertEqual(len(calls),1)
 def test_changed_source_hp_rejects_stale_request_then_requotes_without_second_fee(self):
  import native_career_tick_owner as ticks
  import native_career_image_transfer as transfer
  self.ready();self.deliver();pending=self.pending_hit();sf,sw,se=self.source;f,w,e=self.target
  paid=copy.deepcopy((w.store.state.powers,w.cooldowns));rng=w.rng.getstate()
  # 另一笔真实源方本体攻击先结算，改变HP快照。
  from static.skill_semantics.test_career_image_damage import ImageDamageTests
  sf.clock.advance(1.01);f.clock.advance(1.01);self.now+=1.01
  ImageDamageTests.run_hit(self,sf,se,self.owner,request(20002001,722,pending.offer['image']))
  sw.c.team.refresh_effects();w.c.team.refresh_effects();ticks.bind(sw,se)
  if pending.offer['key']not in se.state.get('status',{}).get(transfer.ACK,{}):
   from static.skill_semantics.test_career_team_effects import TeamEffectTests
   TeamEffectTests.advance(self,.26)
   proposal=ticks.prepare(se);self.assertIsNotNone(proposal);self.assertFalse(proposal.action.quotes);ticks.commit(proposal)
  sw.c.team.refresh_effects();self.assertFalse(se.state['status'][transfer.ACK][pending.offer['key']]['accepted'])
  retry=f.skills.poll_replies();self.assertEqual(retry,[pending.raw]);w.accepted(retry)
  new=e._remote_image_pending;self.assertNotEqual(new.offer['key'],pending.offer['key'])
  self.assertEqual((w.store.state.powers,w.cooldowns),paid);self.assertEqual(w.rng.getstate(),rng)
  hp=sw.boss['hp'][0];self.receive_hit();f.skills.poll_replies()
  self.assertFalse(transfer.blocked(e));self.assertEqual(sw.boss['hp'][0],hp-new.result['damage'])
 def test_second_and_third_original_damage_phases_each_settle_once(self):
  import native_career_image_transfer as transfer
  import native_career_tick_owner as ticks
  self.ready();self.deliver();f,w,e=self.target;sf,sw,se=self.source
  first=self.pending_hit(16106001,812);settled=[];hp=sw.boss['hp'][0];local=copy.deepcopy(w.boss)
  for _ in range(65):
   if transfer.blocked(e):
    current=e._remote_image_pending
    self.receive_hit();f.skills.poll_replies();settled.append(current)
   if e.pending is None and not transfer.blocked(e):break
   f.clock.advance(.05);sf.clock.advance(.05);self.now+=.05
   sw.c.team.refresh_effects();w.c.team.refresh_effects();w.accepted(f.skills.poll_replies())
  self.assertGreaterEqual(len(settled),2)
  self.assertEqual(sw.boss['hp'][0],hp-sum(p.result['damage']for p in settled))
  self.assertEqual(len(set(p.offer['key']for p in settled)),len(settled))
  local_hits=[v for k,v in f.events if k=='remote_image_area_committed'and v['root']==16106001]
  self.assertTrue(local_hits);self.assertEqual(w.boss['hp'][0],local['hp'][0]-sum(sum(v['local_damage'])for v in local_hits))
 def test_source_commit_before_expiry_can_be_acknowledged_after_image_disappears(self):
  import native_career_image_transfer as transfer
  self.ready();self.deliver();pending=self.pending_hit();self.receive_hit()
  f,w,e=self.target;sf,sw,se=self.source
  delta=pending.offer['until']-f.clock()+.05;f.clock.advance(delta);sf.clock.advance(delta);self.now+=delta
  sw.c.team.refresh_effects();w.c.team.refresh_effects();f.skills.poll_replies()
  self.assertFalse(transfer.blocked(e));self.assertIn(pending.offer['key'],e.state['status'][transfer.DONE])
 def test_actual_drinking_phase_uses_source_hp_gate_and_receiver_ack(self):
  import native_career_image_transfer as transfer
  self.ready(active=False);f,w,e=self.source
  draft=copy.deepcopy(w.store.state);hp=w.boss['hp'][1]//10
  draft.travel['instance']['hp'][str(w.boss['actor'])]=[hp,w.boss['hp'][1]];w._commit(draft);w.boss['hp']=(hp,w.boss['hp'][1])
  self.activate();self.deliver();pending=self.pending_hit(16107001,813)
  self.assertTrue(pending.drinking);self.assertTrue(pending.result['career_drinking']['current_force_critical'])
  self.receive_hit();self.target[0].skills.poll_replies();self.assertFalse(transfer.blocked(self.target[2]))
 def test_no_receiver_reply_expires_without_damage_or_successful_hit(self):
  import native_career_image_transfer as transfer
  self.ready();self.deliver();pending=self.pending_hit();f,w,e=self.target
  hp=self.source[1].boss['hp'];delta=pending.offer['until']-f.clock()+.01
  f.clock.advance(delta);self.source[0].clock.advance(delta);self.now+=delta
  out=f.skills.poll_replies();self.assertFalse(transfer.blocked(e));self.assertEqual(self.source[1].boss['hp'],hp)
  self.assertNotIn(pending.offer['key'],e.state['status'].get(transfer.DONE,[]))
  self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in out))
 def test_other_career_actual_resource_hit_is_delayed_until_receiver_ack(self):
  import native_career_image_transfer as transfer
  self.attacker_career=9;self.ready();self.deliver();f,w,e=self.target
  # 本用例只测远端回执收益；本地敌人移出漱玉范围，混合命中另有真实双目标检查。
  x,y,z,l=w.boss['physical'];w.boss['physical']=(x+2000,y,z,l)
  f.effect.powers[9]=(0,f.effect.powers[9][1]);pending=self.pending_hit(20007001,814)
  self.assertEqual(f.effect.powers[9][0],0);self.receive_hit();f.skills.poll_replies()
  self.assertFalse(transfer.blocked(e));self.assertEqual(f.effect.powers[9][0],30)
 def test_each_career_real_learned_primary_hits_remote_subject(self):
  import native_career_image_transfer as transfer
  roots={0:18101001,1:16101001,2:15303001,3:13101001,4:14101001,5:17100001,
      6:11001001,7:12112001,8:19101001,9:20007001,10:11112000,11:11141022,12:11150001,13:11160001}
  for career,root in roots.items():
   with self.subTest(career=career):
    self.attacker_career=career;self.ready();self.deliver();pending=self.pending_hit(root,820)
    self.receive_hit();self.target[0].skills.poll_replies()
    self.assertFalse(transfer.blocked(self.target[2]));self.assertTrue(pending.phase['done'])
    self.doCleanups()
 def test_actual_npc_kills_attacker_after_source_commit_does_not_restore_player(self):
  import native_career_image_transfer as transfer
  self.ready();self.deliver();pending=self.pending_hit();self.receive_hit();f,w,e=self.target
  draft=copy.deepcopy(w.store.state);draft.powers[0]=(1,draft.powers[0][1]);w._commit(draft);w.rng.seed(1)
  w._attack(f.f.terrain.point);self.assertEqual(w.store.state.powers[0][0],0)
  before=copy.deepcopy(w.store.state.powers);f.skills.poll_replies()
  self.assertFalse(transfer.blocked(e));self.assertEqual(w.store.state.powers,before)
  self.assertIn(pending.offer['key'],e.state['status'][transfer.DONE])
 def test_actual_separate_socket_threads_commit_only_their_own_store(self):
  import threading
  from concurrent.futures import ThreadPoolExecutor
  from native_raid_team import RaidTeam
  from native_career_team_effects import snapshot
  import native_career_tick_owner as ticks
  import native_career_image_team as image_team
  import native_career_image_transfer as transfer
  self.ready();f,w,e=self.target;sf,sw,se=self.source;w.c.team.detach()
  main_thread=threading.get_ident();writes=[]
  with ThreadPoolExecutor(max_workers=1)as executor:
   worker_thread=executor.submit(threading.get_ident).result()
   def attach():w.c.team=RaidTeam(self.registry,w.c,f.emit,effects=lambda:snapshot(w.c,f.f.terrain))
   executor.submit(attach).result()
   try:
    token=sw.c.team.invite(e.actor);executor.submit(w.c.team.answer,token,True).result()
    sw.c.team.refresh_effects()
    def deliver():
     for packet in w.c.team.poll_replies():image_team.send_owned_response(w.c,w.c.connection,packet)
    executor.submit(deliver).result();self.sockets[e.actor][1].recv(8192)
    raw=self.raw();source_commit=sw.store._commit;target_commit=w.store._commit
    def source_store(value):
     self.assertEqual(threading.get_ident(),main_thread);writes.append('source');return source_commit(value)
    def target_store(value):
     self.assertEqual(threading.get_ident(),worker_thread);writes.append('attacker');return target_commit(value)
    def cast():
     self.assertIsNone(w.preflight(0x172,raw));w.accepted(f.skills.handle_request(0x172,raw)or[])
    def advance():f.clock.advance(.05);w.c.team.refresh_effects();w.accepted(f.skills.poll_replies())
    with patch.object(sw.store,'_commit',source_store),patch.object(w.store,'_commit',target_store):
     executor.submit(cast).result()
     for _ in range(15):
      if executor.submit(transfer.blocked,e).result():break
      sf.clock.advance(.05);self.now+=.05;sw.c.team.refresh_effects();executor.submit(advance).result()
     self.assertTrue(executor.submit(transfer.blocked,e).result())
     ticks.bind(sw,se);proposal=ticks.prepare(se);ticks.commit(proposal);sw.c.team.refresh_effects()
     executor.submit(f.skills.poll_replies).result()
     self.assertFalse(executor.submit(transfer.blocked,e).result())
     self.assertIn('source',writes);self.assertIn('attacker',writes)
   finally:executor.submit(w.c.team.detach).result()
 def test_final_feedback_crosses_original_accepted_and_coordinator_socket_once(self):
  import socket
  from static.test_career_session_integration import CareerSessionTests,CANDIDATE
  from native_local_server import ReplaySession,wire
  self.ready();self.deliver();f,w,e=self.target;case=CareerSessionTests();case.setUp();self.addCleanup(case.tearDown)
  c=case.session;c.__dict__.update(vars(w.c));w.c=c;f.c=c;f.f.c=c;c.team.c=c
  from native_career_team_effects import snapshot
  c.team.effects=lambda:snapshot(c,f.f.terrain)
  self.pending_hit(16106001,823);self.receive_hit();due=f.skills.poll_replies();out=w.accepted(due)
  visuals=[p for p in out if int.from_bytes(p[4:8],'big')==0x15f];self.assertEqual(len(visuals),1)
  replay=ReplaySession(CANDIDATE,[c]);packet=visuals[0]
  self.assertTrue(replay.send_owned_response(c.connection,packet));self.assertEqual(self.sockets[e.actor][1].recv(8192),wire(packet))
  self.assertTrue(replay.send_owned_response(c.connection,packet))
  self.assertEqual(w.accepted([packet]),[])
  with self.assertRaises(socket.timeout):self.sockets[e.actor][1].recv(8192)
 def test_committed_hit_receipt_survives_leave_dismiss_and_source_disconnect(self):
  import native_career_image_transfer as transfer
  for change in('attacker_leave','source_leave','dismiss','source_disconnect'):
   with self.subTest(change=change):
    self.attacker_career=9;self.ready();self.deliver();f,w,e=self.target
    f.effect.powers[9]=(0,100);p=self.pending_hit(20007001,824);self.receive_hit()
    hp=self.source[1].boss['hp'];team=w.c.team;source_team=self.source[1].c.team
    if change=='attacker_leave':self.registry.leave(team.lease)
    elif change=='source_leave':self.registry.leave(source_team.lease)
    elif change=='dismiss':self.registry.dismiss(source_team.lease)
    else:source_team.detach()
    out=f.skills.poll_replies()
    self.assertTrue(out);self.assertFalse(transfer.blocked(e));self.assertEqual(f.effect.powers[9][0],30)
    self.assertEqual(self.source[1].boss['hp'],hp);self.assertIn(p.offer['key'],e.state['status'][transfer.DONE])
    self.assertEqual(self.registry._peer(team.lease).image_receipts,{})
    self.doCleanups()
 def test_receipt_not_consumed_before_attacker_store_and_only_original_connection(self):
  import native_career_image_transfer as transfer
  self.ready();self.deliver();p=self.pending_hit();self.receive_hit();f,w,e=self.target
  self.registry.leave(w.c.team.lease);mailbox=self.registry._peer(w.c.team.lease).image_receipts
  self.assertIn(p.offer['key'],mailbox)
  with patch.object(w.store,'_commit',side_effect=OSError('ack mailbox recipient Store')):f.skills.poll_replies()
  self.assertIn(p.offer['key'],mailbox);self.assertTrue(transfer.blocked(e))
  nonce=w.c.session_nonce;w.c.session_nonce='replacement-connection'
  self.assertIsNone(transfer._ack(p));w.c.session_nonce=nonce
  f.skills.poll_replies();self.assertNotIn(p.offer['key'],mailbox);self.assertFalse(transfer.blocked(e))
 def test_uninstalled_source_tick_cannot_publish_committed_receipt(self):
  import native_career_tick_owner as ticks
  import native_career_image_transfer as transfer
  self.ready();self.deliver();p=self.pending_hit();f,w,e=self.source
  self.target[1].c.team.refresh_effects();ticks.bind(w,e);proposal=ticks.prepare(e)
  with self.assertRaisesRegex(ValueError,'installed'):transfer.installed_tick(proposal)
  self.assertIsNone(transfer._ack(p))
  with patch.object(w.store,'_commit',side_effect=OSError('source HP store')):
   with self.assertRaises(OSError):ticks.commit(proposal)
  self.assertIsNone(transfer._ack(p));self.assertEqual(w.boss['hp'][0],700000)
 def test_selected_mirror_behind_huifeng_or_outside_original_area_is_a_whiff(self):
  import native_career_image_transfer as transfer
  for mode in('behind','outside'):
   with self.subTest(mode=mode):
    self.ready();self.deliver();f,w,e=self.target;sf,sw,se=self.source
    x,y,z,l=self.owner.augment(self.context)['image']['position']
    f.f.terrain.point=(x+100,y,z,l)if mode=='behind'else(x-100,y+650,z,l)
    import native_career_phase_bridge as bridge
    seen=[];original=bridge.prepare
    def observe(*args,**kwargs):
     p=original(*args,**kwargs)
     if p:seen.append(p)
     return p
    with patch.object(bridge,'prepare',observe):
     w.c.team.refresh_effects();out=self.start_cast(16108001,830);w.accepted(out or[])
     for _ in range(25):
      f.clock.advance(.05);sf.clock.advance(.05);self.now+=.05;sw.c.team.refresh_effects();w.c.team.refresh_effects()
      w.accepted(f.skills.poll_replies())
    self.assertFalse(transfer.blocked(e));self.assertEqual(sw.boss['hp'][0],700000)
    self.assertTrue(seen);self.assertTrue(all(p.facts['target']is None for p in seen))
    self.assertFalse(any(event[0]=='before_damage'for p in seen for event in p.builder.events))
    self.assertFalse([v for k,v in f.events if k=='remote_image_hit_requested']);self.doCleanups()
 def test_remote_control_callback_isolated_from_subject_and_local_same_id_npc(self):
  self.attacker_career=9;self.ready(active=False)
  self.source[1].boss['original_definition']=dict(attributes=dict(enumNpcType='ET_NORMAL'))
  self.activate();self.deliver();f,w,e=self.target
  before=copy.deepcopy((self.source[1].boss,w.boss));out=self.start_cast(20011001,832);w.accepted(out or[])
  for _ in range(20):
   f.clock.advance(.05);self.source[0].clock.advance(.05);self.now+=.05
   self.source[1].c.team.refresh_effects();w.c.team.refresh_effects();w.accepted(f.skills.poll_replies())
  self.assertEqual((self.source[1].boss,w.boss),before)
  self.assertFalse(e.state['status'].get('career_controls'))
 def test_actual_scene_reset_revokes_pending_target_and_old_receipt(self):
  import native_career_image_transfer as transfer
  self.ready();self.deliver();p=self.pending_hit();f,w,e=self.target;hp=self.source[1].boss['hp']
  e.reset();w.c.team.clear_effects()
  self.assertFalse(transfer.blocked(e));self.assertIsNone(transfer.poll(e))
  self.assertEqual(transfer.incoming(self.source[1],self.source[2]),());self.assertEqual(self.source[1].boss['hp'],hp)


class PublicRemoteImageTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from static.combat.test_entry_world import WorldEntryTests
  from career_profiles import load_profiles
  WorldEntryTests.setUpClass();cls.profiles=load_profiles(200)
 raw=RemoteImageTests.raw
 start_cast=RemoteImageTests.start_cast
 pending_hit=RemoteImageTests.pending_hit
 packets=ImageTeamTests.packets
 deliver=ImageTeamTests.deliver
 def peer(self,actor,career):
  import socket
  from types import SimpleNamespace as NS
  from static.combat import test_entry_world as world
  from native_career_description_gate import project
  from native_raid_team import RaidTeam
  from native_career_team_effects import snapshot
  with patch.object(world.fixture,'ACTOR',actor):
   f=world.WorldEntryTests();f.setUp()
  self.addCleanup(f.doCleanups);w=f.w;c=w.c;e=f.skills.entry_skills;f.r=w;f.store=w.store;f.clock=f.f.clock
  f.clock.advance=lambda seconds:setattr(f.clock,'now',f.clock.now+seconds)
  profile=project(copy.deepcopy(self.profiles[career]));c.profile=profile;f.skills.update_profile(profile)
  c.role=dict(actor_id=e.actor,career=career,model='00000000');c.session_nonce=str(actor)
  scene=('a'if career==9 else'b')*32;c.npcs.scene=scene;w.scene=scene;w.state['scene']=scene
  for node in w.state['mobs'].values():
   node['scene']=scene;node['hp']=w.entries[node['point_id']]['hp']=(700000,700000)
   node['original_definition']=copy.deepcopy(node['original_definition']);node['original_definition']['attributes']['nMAX_HP']=700000
  draft=copy.deepcopy(w.store.state);draft.powers[0]=(profile['fight'][0],profile['fight'][0]);w.store._commit(draft)
  f.effect.powers.update(draft.powers)
  for index in(3,9,10):f.effect.powers[index]=(profile['powers'][index],)*2
  c.instances=NS(context=None);c.world_mobs=w;c.dungeon=None
  tx,rx=socket.socketpair();self.addCleanup(tx.close);self.addCleanup(rx.close);rx.settimeout(.05);c.connection=tx
  self.sockets[actor]=(tx,rx)
  def member():
   hp,mx=w.store.state.powers[0];mp,mm=w.store.state.powers[1];dp,md=f.effect.powers[3];x,y,_,_=f.f.terrain.pos
   return dict(actor=actor,name=str(actor&0xffff),map_id=w.map_id,instance=0,x=x,y=y,hp=hp,max_hp=mx,mp=mp,max_mp=mm,
       dingli=dp,max_dingli=md,career=career,level=200,gender=0,gongli=1,zhanli=1)
  c.team_member=member;c.team=RaidTeam(self.registry,c,lambda *a,**kw:None,effects=lambda:snapshot(c,f.f.terrain));self.addCleanup(c.team.detach)
  return f,w,e
 def ready(self):
  from native_raid_team import Registry
  from static.combat import test_entry_world as world
  import native_career_image_runtime as images
  from native_career_image_owner import POLICY
  from native_entry_world import snapshot
  from static.skill_semantics.test_career_image_owner import ImageOwnerTests
  self.now=100.;self.registry=Registry(clock=lambda:self.now);self.sockets={}
  self.source=self.peer(world.fixture.ACTOR,9);self.target=self.peer(world.fixture.ACTOR+1,1)
  f,w,e=self.source;team=w.c.team;team.registry.create(team.lease);invitation=team.invite(self.target[2].actor);self.target[1].c.team.answer(invitation,True)
  for pf,pw,pe in(self.source,self.target):pw.c.team.poll_replies()
  self.context=snapshot(w,dict(spell=0,flow=0,target=0,observe_only=True));self.owner=images.attach(w,e,w.c.connection,self.context,local_mapping_policy=POLICY)
  subject=sorted(w.state['mobs'])[0];self.subject=subject
  raw=request(20013001,900,subject);raw=raw[:16]+e.actor.to_bytes(8,'big')+raw[24:]
  self.assertIsNone(w.preflight(0x172,raw));w.accepted(f.skills.handle_request(0x172,raw)or[]);self.assertTrue(e.last_result['accepted'],e.last_result)
  for g in self.owner._jobs.values():w.terrain.results[g.ticket]=dict(scene=g.scope[2],points=[dict(**p,ok=True,physical_z=g.origin[2],wire_z=round(g.target.wire[2]))for p in g.points])
  out=ImageOwnerTests.settle(self,f,e,images.next_prepare(w,e));packet=out['packets'][0]
  self.owner.send_packet(w.c.connection,packet);self.sockets[e.actor][1].recv(8192)
  ImageOwnerTests.settle(self,f,e,images.next_prepare(w,e));w.c.team.refresh_effects();self.deliver()
 def test_public_source_original_hp_graph_and_other_client_npcs_stay_distinct(self):
  import native_career_tick_owner as ticks
  import native_career_image_transfer as transfer
  self.ready();f,w,e=self.target;sf,sw,se=self.source;local=copy.deepcopy(w.state);hp=sw.state['mobs'][self.subject]['hp'][0]
  pending=self.pending_hit();w.c.team.refresh_effects();ticks.bind(sw,se);proposal=ticks.prepare(se)
  self.assertTrue(proposal.action.quotes);ticks.commit(proposal);sw.c.team.refresh_effects();f.skills.poll_replies()
  self.assertFalse(transfer.blocked(e),f.events[-8:]);self.assertEqual(sw.state['mobs'][self.subject]['hp'][0],hp-pending.result['damage'])
  self.assertEqual(w.state['mobs'],local['mobs']);self.assertEqual(sw.entries[sw.state['mobs'][self.subject]['point_id']]['hp'],sw.state['mobs'][self.subject]['hp'])
  self.assertEqual(se.state['career_image_owner']['entities']['jieyu']['subject_identity'],id(sw.state['mobs'][self.subject]))


if __name__=='__main__':unittest.main()
