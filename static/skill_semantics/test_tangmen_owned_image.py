"""原暴雨有限持续预算命中真实已交付队友镜像。"""
import copy,socket,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_image_remote as mirror_fixture
from static.skill_semantics import test_career_team_effects as team_fixture
from static.skill_semantics import test_career_image_auto_area as area_fixture
from native_career_puppet_runtime import PuppetRuntime
import native_career_tangmen_owned_channel as owned
import native_career_image_transfer as transfer
import native_career_tick_owner as ticks
import native_tangmen_owned_image as channel_image


class OwnedImageTests(unittest.TestCase):
 attacker_career=4
 @classmethod
 def setUpClass(cls):mirror_fixture.RemoteImageTests.setUpClass();cls.profiles=mirror_fixture.RemoteImageTests.profiles
 def peer(self,actor,career=0,group=None):
  if career in(1,4):group=getattr(self,'selected_group',None)
  return mirror_fixture.RemoteImageTests.peer(self,actor,career=career,group=group)
 ready=mirror_fixture.RemoteImageTests.ready
 activate=mirror_fixture.RemoteImageTests.activate;packets=mirror_fixture.RemoteImageTests.packets
 deliver=mirror_fixture.RemoteImageTests.deliver;raw=mirror_fixture.RemoteImageTests.raw
 start_cast=mirror_fixture.RemoteImageTests.start_cast;receive_hit=mirror_fixture.RemoteImageTests.receive_hit
 third_source=area_fixture.AutomaticAreaTests.third_source
 receive=area_fixture.AutomaticAreaTests.receive
 def advance(self,seconds,publish=True):
  team_fixture.TeamEffectTests.advance(self,seconds,publish=publish)
  if hasattr(self,'third'):
   self.third[0].clock.advance(seconds)
   if publish:self.third[1].c.team.refresh_effects()
 def route(self,root,flow):
  from static.dungeons.test_dungeon_runtime import request
  f,w,e=self.target;raw=request(root,flow,w.boss['actor']);raw=raw[:16]+e.actor.to_bytes(8,'big')+raw[24:]
  pre=w.preflight(0x172,raw);out=pre if pre is not None else w.accepted(f.skills.handle_request(0x172,raw)or[])
  self.assertTrue(e.last_result['accepted'],e.last_result);return out
 def channel(self,*,group=None,placed=False,local=True,delay=0,multi=False):
  self.selected_group=group
  self.ready();self.deliver();f,w,e=self.target;c=w.c;c.dungeon=w;c.world_mobs=None;c.npcs.map_id=w.context['map_id']
  runtime=PuppetRuntime(c,c.connection,f.emit);c.puppet_runtime=runtime;runtime.scene_loaded(c.npcs.map_id)
  for packet in runtime.poll():runtime.send_owned_response(c.connection,packet);self.sockets[e.actor][1].recv(16384)
  if placed:
   from static.skill_semantics.test_career_puppet_request import PlacementTests
   PlacementTests.route(self,f,e);PlacementTests.answer(self,f,e)
   out=w.accepted(e.poll());packet=next(p for p in out if int.from_bytes(p[4:8],'big')==0xda3 and p[22]==9)
   runtime.send_owned_response(c.connection,packet);self.sockets[e.actor][1].recv(16384);self.advance(.26);w.accepted(f.skills.poll_replies())
  if multi:self.third_source()
  if not local:
   pos=f.f.terrain.point;w.boss.update(physical=(pos[0]+2000,*pos[1:]),wire=(pos[0]+2000,pos[1],10,pos[3]))
  if delay:self.advance(delay)
  w.accepted(self.start_cast(owned.ROOT,5501)or[]);w.accepted(f.skills.poll_replies());self.assertTrue(transfer.blocked(e))
  self.receive_hit();w.accepted(f.skills.poll_replies())
  if multi:self.receive(self.third);w.accepted(f.skills.poll_replies())
  s=getattr(e,owned.ATTR);self.assertEqual(s.done,{1})
  return f,w,e,s
 def next_strike(self):
  f,w,e=self.target;self.advance(.60001);raw=f.skills.poll_replies();w.accepted(raw);w.c.team.refresh_effects()
  rows=list(e.state.get('status',{}).get(channel_image.KEY,{}).values());self.assertTrue(rows)
  return raw,rows[-1]
 def test_original_first_phase_then_remaining_five_each_request_real_mirror_once(self):
  f,w,e,s=self.channel();source=s.source
  for ordinal in range(2,7):
   self.advance(.60001);w.accepted(f.skills.poll_replies());w.c.team.refresh_effects()
   rows=[r for r in transfer.incoming(self.source[1],self.source[2])if r.get('transfer_kind')=='tangmen_owned']
   self.assertTrue(rows,'原owned持续段没有队友镜像请求');self.assertEqual(rows[-1]['ordinal'],ordinal)
   hp=self.source[1].boss['hp'][0];self.receive_hit();w.accepted(f.skills.poll_replies())
   self.assertLess(self.source[1].boss['hp'][0],hp);self.assertEqual(s.done,set(range(1,ordinal+1)))
  self.assertIs(s.source,source);self.assertEqual(s.done,set(range(1,7)))

 def test_remote_only_uses_original_source_rng_and_confirmed_five_jiqiao(self):
  f,w,e,s=self.channel(local=False);local=copy.deepcopy(w.boss);_,row=self.next_strike();f.effect.powers[9]=(0,100)
  self.assertEqual(w.boss,local);rng=w.rng.getstate();self.receive_hit();out=w.accepted(f.skills.poll_replies())
  self.assertEqual(f.effect.powers[9],(5,100));self.assertEqual(w.rng.getstate(),rng);self.assertEqual(w.boss,local)
  self.assertIn(row['key'],e.state['status'][channel_image.RECEIVED]);self.assertTrue(out)
  self.assertFalse(owned.poll(e));self.assertEqual(f.effect.powers[9],(5,100))

 def test_source_store_failure_keeps_same_stage_rng_and_retries_once(self):
  f,w,e,s=self.channel(local=False);self.advance(.60001);raw=f.skills.poll_replies()
  before=copy.deepcopy((e.state,w.store.state,w.rng.getstate(),f.effect.powers,s.done))
  with patch.object(w.store,'_commit',side_effect=OSError('source channel IO')):self.assertEqual(w.accepted(raw),[])
  self.assertEqual((e.state,w.store.state,w.rng.getstate(),f.effect.powers,s.done),before)
  self.assertFalse(getattr(e,'_tangmen_owned_image_committed',{}));w.c.team.refresh_effects()
  self.assertFalse([r for r in transfer.incoming(self.source[1],self.source[2])if r.get('transfer_kind')==channel_image.KIND])
  self.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw);w.accepted(retry)
  self.assertEqual(s.done,{1,2});rows=copy.deepcopy(e.state['status'][channel_image.KEY]);rng=w.rng.getstate()
  w.accepted(retry);self.assertEqual(e.state['status'][channel_image.KEY],rows);self.assertEqual(w.rng.getstate(),rng)

 def test_receiver_and_ack_store_failures_preserve_once_damage_and_reward(self):
  f,w,e,s=self.channel(local=False);_,row=self.next_strike();sf,sw,se=self.source;ticks.bind(sw,se);p=ticks.prepare(se)
  before=copy.deepcopy((sw.store.state,se.state,sw.boss,sw.rng.getstate()))
  with patch.object(sw.store,'_commit',side_effect=OSError('receiver IO')):
   with self.assertRaises(OSError):ticks.commit(p)
  self.assertEqual((sw.store.state,se.state,sw.boss,sw.rng.getstate()),before);self.receive_hit();hp=sw.boss['hp'];f.effect.powers[9]=(0,100)
  before=copy.deepcopy((w.store.state,e.state,w.rng.getstate(),f.effect.powers))
  with patch.object(w.store,'_commit',side_effect=OSError('ack IO')):self.assertFalse(owned.poll(e))
  self.assertEqual((w.store.state,e.state,w.rng.getstate(),f.effect.powers),before);self.assertEqual(sw.boss['hp'],hp)
  self.assertTrue(w.accepted(owned.poll(e)));self.assertEqual(f.effect.powers[9],(5,100));self.assertFalse(owned.poll(e));self.assertEqual(sw.boss['hp'],hp)

 def test_qisha_substitute_stops_body_channel_without_puppet_damage_or_new_budget(self):
  f,w,e,s=self.channel(group=14111200,placed=True,local=False)
  self.advance(.1);self.route(14111001,5502)
  self.assertNotIn('baoyu',e.state['career_semantics']['4']['statuses'])
  self.assertIsNone(s.source);hp=self.source[1].boss['hp']
  import native_career_phase_bridge as phase_bridge
  original=phase_bridge.quote_player;factors=[]
  def quote(*args,**kw):
   if kw.get('remote_image')is not None:factors.append(kw['career_modifiers'].damage_factor)
   return original(*args,**kw)
  with patch.object(phase_bridge,'quote_player',side_effect=quote):
   for _ in range(5):
    self.advance(.60001);w.accepted(f.skills.poll_replies());w.c.team.refresh_effects()
  self.assertEqual(factors,[]);self.assertFalse(e.state.get('status',{}).get(channel_image.KEY))
  self.assertEqual(self.source[1].boss['hp'],hp)

 def test_image_expired_before_next_owned_stage_stops_request_without_replaying_budget(self):
  f,w,e,s=self.channel(local=False,delay=3);hp=self.source[1].boss['hp'];self.advance(2.01)
  self.assertLess(f.clock(),s.source.until);self.assertIsNone(self.owner.augment(self.context).get('image'))
  w.accepted(f.skills.poll_replies());w.c.team.refresh_effects()
  self.assertEqual(s.done,{1,2});self.assertFalse(e.state.get('status',{}).get(channel_image.KEY));self.assertEqual(self.source[1].boss['hp'],hp)

 def test_committed_ack_after_source_disconnect_still_settles_original_once(self):
  f,w,e,s=self.channel(local=False);self.next_strike();self.receive_hit();self.source[1].c.team.detach();f.effect.powers[9]=(0,100)
  hp=self.source[1].boss['hp'];self.assertTrue(w.accepted(owned.poll(e)));self.assertEqual(f.effect.powers[9],(5,100))
  self.assertFalse(owned.poll(e));self.assertEqual(self.source[1].boss['hp'],hp)

 def test_attacker_detach_after_ack_store_keeps_committed_once_reward(self):
  f,w,e,s=self.channel(local=False);self.next_strike();self.receive_hit();f.effect.powers[9]=(0,100);original=w.store._commit
  def store(draft):original(draft);w.c.team.detach()
  with patch.object(w.store,'_commit',side_effect=store):out=owned.poll(e)
  self.assertTrue(out);self.assertFalse(e.state['status'][channel_image.KEY]);self.assertEqual(f.effect.powers[9],(5,100))
  self.assertFalse(owned.poll(e));self.assertNotIn(w.c.team.lease.token,self.registry.peers)

 def test_owner_death_consumes_committed_ack_without_jiqiao(self):
  f,w,e,s=self.channel(local=False);self.next_strike();self.receive_hit();draft=copy.deepcopy(w.store.state);draft.powers[0]=(0,draft.powers[0][1]);w._commit(draft)
  f.effect.powers[9]=(0,100);self.assertTrue(w.accepted(owned.poll(e)));self.assertEqual(f.effect.powers[9],(0,100));self.assertIsNone(s.source)
  self.assertFalse(e.state['status'][channel_image.KEY]);self.assertEqual(w.store.state.powers[0][0],0)

 def test_changed_profile_consumes_committed_feedback_without_new_profile_gain(self):
  f,w,e,s=self.channel(local=False);self.next_strike();self.receive_hit();profile=copy.deepcopy(e.profile);profile['_knack_deco_groups']=[14111200]
  from native_knack_effects import expand_groups
  profile['deco_ids']=expand_groups([14111200]);w.c.profile=profile;f.skills.update_profile(profile);f.effect.powers[9]=(0,100)
  self.assertTrue(w.accepted(owned.poll(e)));self.assertEqual(f.effect.powers[9],(0,100));self.assertIsNone(s.source)
  self.assertFalse(e.state['status'][channel_image.KEY]);w.c.team.refresh_effects()

 def test_committed_ack_survives_image_and_channel_expiry_without_new_requests(self):
  f,w,e,s=self.channel(local=False);_,row=self.next_strike();self.receive_hit();hp=self.source[1].boss['hp'];f.effect.powers[9]=(0,100)
  self.advance(row['until']+.1-f.clock());w.accepted(owned.poll(e))
  self.assertEqual(f.effect.powers[9],(5,100));self.assertEqual(self.source[1].boss['hp'],hp);self.assertIsNone(s.source)
  self.assertFalse(e.state['status'][channel_image.KEY]);self.assertFalse(transfer.incoming(self.source[1],self.source[2]))

 def test_actual_socket_feedback_sent_only_once(self):
  from native_local_server import wire
  f,w,e,s=self.channel(local=False);self.next_strike();self.receive_hit();out=w.accepted(owned.poll(e));visual=next(p for p in out if p[4:8]==b'\0\0\x01_')
  self.assertEqual(w.accepted([visual]),[]);self.assertTrue(transfer.send_owned_response(w.c,w.c.connection,visual))
  self.assertEqual(self.sockets[e.actor][1].recv(16384),wire(visual));self.assertTrue(transfer.send_owned_response(w.c,w.c.connection,visual))
  with self.assertRaises(socket.timeout):self.sockets[e.actor][1].recv(16384)

 def test_consecutive_ack_jiqiao_accumulates_in_original_live_power_then_real_qianji_consumes(self):
  from native_entry_runtime import _snapshot
  f,w,e,s=self.channel(local=False,placed=True);f.effect.powers[9]=(0,100)
  for total in(5,10):
   self.next_strike();self.receive_hit();w.accepted(owned.poll(e))
   self.assertEqual(f.effect.powers[9],(total,100));self.assertEqual(_snapshot(w,dict(spell=0,observe_only=True))['powers'][9],(total,100))
  # 机巧沿既有会话资源契约；PurchaseStore只持久化血/蓝，不添加新存档字段。
  self.assertNotIn(9,w.store.state.powers)
  self.route(14122001,5503);self.assertEqual(f.effect.powers[9],(0,100))

 def test_ack_store_does_not_block_other_actual_coordinator_skill(self):
  import concurrent.futures,shutil
  from types import SimpleNamespace
  from static.skill_semantics import test_player_combat_session as live
  from static.skill_semantics import test_youyu_coordinator_concurrency as live_skills
  from native_player_combat_service import Service
  f,w,e,s=self.channel(local=False);self.next_strike();self.receive_hit()
  case=live.fixture.CareerSessionTests();case.setUp();self.addCleanup(case.tearDown)
  shutil.copyfile(live.CORE/'offline_world_mob_rules.json',case.root/'offline_world_mob_rules.json')
  role=dict(case.session.roles.roles[0],actor_id=e.actor+700,career=0,level=130,name='真实并发施法')
  live.save_roles(case.root/'offline_roles.json',[role]);peers=live.Peers(self.registry);casts=live.Casts(peers)
  harness=SimpleNamespace(f=case,now=self.now,registry=self.registry,casts=casts,service=Service(casts))
  other=live.ConnectionOwner(harness,role,10000);self.addCleanup(other.close)
  original=w.store._commit;observed={}
  def paused(state):
   observed['future']=live_skills.submit(other,lambda:live_skills.send_packets(other,other.replay.respond(live_skills.request(other,18110001,5504))))
   try:observed['packets']=observed['future'].result(timeout=1);observed['progressed']=True
   except concurrent.futures.TimeoutError:observed['progressed']=False
   return original(state)
  with patch.object(w.store,'_commit',side_effect=paused):out=owned.poll(e)
  packets=observed['future'].result(timeout=10);self.assertTrue(out);self.assertTrue(any(p[4:8]==b'\0\0\x01_'for p in packets))
  self.assertTrue(other.call(lambda:other.e.last_result['accepted']))
  self.assertTrue(observed['progressed'],'暴雨ACK磁盘提交持有全队共享锁，阻塞另一真实协调器施法')

 def test_late_delivered_new_image_cannot_join_original_channel_locks(self):
  f,w,e,s=self.channel(local=False);locks=copy.deepcopy(s.source.remote_locks);third=self.third_source();hp=third[1].boss['hp']
  _,row=self.next_strike();self.assertEqual(s.source.remote_locks,locks);self.assertEqual(len(e.state['status'][channel_image.KEY]),1)
  self.assertFalse([r for r in transfer.incoming(third[1],third[2])if r.get('transfer_kind')==channel_image.KIND])
  self.receive_hit();w.accepted(owned.poll(e));self.assertEqual(third[1].boss['hp'],hp)

 def test_two_mirrors_reverse_ack_share_phase_budget_and_each_restore_once(self):
  f,w,e,s=self.channel(multi=True);source=s.source;_,row=self.next_strike();local=copy.deepcopy(w.boss);rng=w.rng.getstate();f.effect.powers[9]=(0,100)
  rows=list(e.state['status'][channel_image.KEY].values());self.assertEqual(len(rows),2);self.assertEqual({r['ordinal']for r in rows},{2})
  by_actor={p[2].actor:p for p in(self.source,self.third)}
  by_lease={p[1].c.team.lease.token:p for p in by_actor.values()}
  first=by_lease[rows[0]['source_lease']];second=by_lease[rows[1]['source_lease']]
  before={p[2].actor:p[1].boss['hp'][0]for p in by_actor.values()}
  self.receive(second);w.accepted(owned.poll(e));self.assertEqual(f.effect.powers[9],(5,100));self.assertEqual(len(e.state['status'][channel_image.KEY]),1)
  self.receive(first);w.accepted(owned.poll(e));self.assertEqual(f.effect.powers[9],(10,100));self.assertFalse(e.state['status'][channel_image.KEY])
  self.assertEqual(s.done,{1,2});self.assertIs(s.source,source);self.assertEqual(w.boss,local);self.assertEqual(w.rng.getstate(),rng)
  for r in rows:self.assertEqual(by_lease[r['source_lease']][1].boss['hp'][0],before[by_lease[r['source_lease']][2].actor]-r['damage'])
  self.assertFalse(owned.poll(e));self.assertEqual(f.effect.powers[9],(10,100))

 def test_unacknowledged_expired_stage_never_damages_or_rewards(self):
  f,w,e,s=self.channel(local=False);_,row=self.next_strike();hp=self.source[1].boss['hp'];f.effect.powers[9]=(0,100)
  self.advance(row['until']+.1-f.clock());self.assertFalse(transfer.incoming(self.source[1],self.source[2]));owned.poll(e)
  self.advance(5);owned.poll(e);self.assertFalse(e.state['status'][channel_image.KEY]);self.assertEqual(f.effect.powers[9],(0,100))
  self.assertEqual(self.source[1].boss['hp'],hp);self.assertIsNone(s.source)


class PublicOwnedImageTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):mirror_fixture.PublicRemoteImageTests.setUpClass();cls.profiles=mirror_fixture.PublicRemoteImageTests.profiles
 def peer(self,actor,career):return mirror_fixture.PublicRemoteImageTests.peer(self,actor,4 if career==1 else career)
 ready=mirror_fixture.PublicRemoteImageTests.ready;raw=mirror_fixture.PublicRemoteImageTests.raw
 packets=mirror_fixture.PublicRemoteImageTests.packets;deliver=mirror_fixture.PublicRemoteImageTests.deliver
 start_cast=mirror_fixture.PublicRemoteImageTests.start_cast;advance=team_fixture.TeamEffectTests.advance
 def receive(self):
  sf,sw,se=self.source;ticks.bind(sw,se);p=ticks.prepare(se)
  if p is None:self.advance(.26);p=ticks.prepare(se)
  self.assertIsNotNone(p);self.assertTrue(p.action.quotes);ticks.commit(p);sw.c.team.refresh_effects()
 def test_public_owned_stage_uses_original_mob_hp_death_and_no_local_clone(self):
  self.ready();f,w,e=self.target;sf,sw,se=self.source;c=w.c
  image=self.owner.augment(self.context)['image'];origin=tuple(image['position']);f.f.terrain.pos=(origin[0]-100,*origin[1:]);c.team.refresh_effects()
  c.puppet_runtime=PuppetRuntime(c,c.connection,w.emit);c.puppet_runtime.scene_loaded(w.map_id)
  for packet in c.puppet_runtime.poll():c.puppet_runtime.send_owned_response(c.connection,packet);self.sockets[e.actor][1].recv(16384)
  for node in w.state['mobs'].values():node.update(physical_position=(origin[0]+2000,*origin[1:]),wire_position=(origin[0]+2000,origin[1],10,origin[3]))
  local=copy.deepcopy(w.state['mobs']);w.accepted(self.start_cast(owned.ROOT,5510)or[]);w.accepted(f.skills.poll_replies())
  self.assertTrue(transfer.blocked(e));self.receive();w.accepted(f.skills.poll_replies());s=getattr(e,owned.ATTR);self.assertEqual(s.done,{1})
  self.advance(.60001);w.accepted(f.skills.poll_replies());c.team.refresh_effects();self.assertEqual(s.done,{1,2});rows=e.state['status'][channel_image.KEY]
  self.assertEqual(len(rows),1);subject=sw.state['mobs'][self.subject];subject['hp']=(1,subject['hp'][1]);sw.entries[subject['point_id']]['hp']=subject['hp'];sw.c.team.refresh_effects()
  deaths=len(sw.state['deaths']);f.effect.powers[9]=(0,100);self.receive();w.accepted(owned.poll(e))
  self.assertEqual(sw.state['mobs'][self.subject]['hp'][0],0);self.assertEqual(len(sw.state['deaths']),deaths+1);self.assertIsNotNone(sw.entries[subject['point_id']]['respawn_at'])
  self.assertEqual(w.state['mobs'],local);self.assertEqual(f.effect.powers[9],(5,100));self.assertFalse(e.state['status'][channel_image.KEY])


if __name__=='__main__':unittest.main(verbosity=2)
