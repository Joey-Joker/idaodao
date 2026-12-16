"""真实队友原主段命中→原周期Source→双方原Tick和Store。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_image_remote as remote_tests
from static.skill_semantics.test_career_team_effects import TeamEffectTests
from native_career_enhancements import enhance_profile
from native_knack_effects import expand_groups
import native_career_tick_owner as ticks
import native_career_image_transfer as transfer
import native_career_image_periodic as periodic


class RemotePeriodicTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):remote_tests.RemoteImageTests.setUpClass();cls.profiles=remote_tests.RemoteImageTests.profiles
 peer=remote_tests.RemoteImageTests.peer
 ready=remote_tests.RemoteImageTests.ready
 activate=remote_tests.RemoteImageTests.activate
 packets=remote_tests.RemoteImageTests.packets
 deliver=remote_tests.RemoteImageTests.deliver
 raw=remote_tests.RemoteImageTests.raw
 start_cast=remote_tests.RemoteImageTests.start_cast
 pending_hit=remote_tests.RemoteImageTests.pending_hit
 receive_hit=remote_tests.RemoteImageTests.receive_hit
 def primary(self,career=2):
  self.attacker_career=career;self.ready();self.deliver();f,w,e=self.target
  # 本组只隔离远端周期；混合范围的本地周期在test_career_image_area另验。
  x,y,z,l=w.boss['physical'];w.boss['physical']=(x+2000,y,z,l)
  # 疾风枪七杀本体会心才是该流血来源；无疾风枪前置的独立断龙枪不触发。
  root={2:15305001,5:17105001,3:13108001}[career]
  if career in(2,5):
   group={2:15305300,5:19001200}[career]
   p=copy.deepcopy(e.profile);p.update(_knack_deco_groups=[group],deco_ids=expand_groups([group]))
   p=enhance_profile(p);w.c.profile=p;f.skills.update_profile(p)
  w.rng.seed(3)
  primary=self.pending_hit(root,840);self.receive_hit();f.skills.poll_replies()
  self.assertFalse(transfer.blocked(e),f.events[-8:])
  self.assertEqual(bool(e.state['status'].get('career_periodic_sources')),career==2)
  return primary
 def advance(self,seconds):TeamEffectTests.advance(self,seconds)
 def request_tick(self):
  f,w,e=self.target;ticks.bind(w,e);p=ticks.prepare(e);self.assertIsNotNone(p);ticks.commit(p);w.c.team.refresh_effects();return p
 def receiver_tick(self):
  f,w,e=self.source;ticks.bind(w,e);p=ticks.prepare(e);self.assertIsNotNone(p);ticks.commit(p);w.c.team.refresh_effects();return p
 def test_shenwei_critical_bleed_source_installs_then_remote_tick_deals_ten_percent(self):
  primary=self.primary();f,w,e=self.target;sw=self.source[1];local=copy.deepcopy(w.boss);hp=sw.boss['hp'][0]
  self.assertTrue(any(h['critical']for h in primary.result['hits']));rng=w.rng.getstate();self.advance(1.01)
  tick=self.request_tick();out=e.state['status'][periodic.KEY];self.assertEqual(len(out),1)
  offer=next(iter(out.values()));self.assertEqual(offer['amount'],max(1,int(primary.result['damage']*.1)))
  self.assertEqual(sw.boss['hp'][0],hp);self.assertEqual(w.boss,local);self.assertEqual(w.rng.getstate(),rng)
  self.receiver_tick();self.assertEqual(sw.boss['hp'][0],hp-offer['amount']);self.assertEqual(w.boss,local)
  self.advance(.26);self.request_tick();self.assertIn(offer['key'],e.state['status'][periodic.RECEIVED])
  self.assertNotIn(offer['key'],e.state['status'][periodic.KEY]);self.assertEqual(w.rng.getstate(),rng)
 def test_wudu_black_remote_primary_never_creates_periodic_request(self):
  hit=self.primary(5);f,w,e=self.target;sw=self.source[1];hp=sw.boss['hp']
  self.assertGreater(hit.result['damage'],0)
  self.advance(1.01);self.request_tick()
  self.assertFalse(e.state['status'].get(periodic.KEY));self.assertFalse(transfer.incoming(sw,self.source[2]))
  self.receiver_tick();self.assertEqual(sw.boss['hp'],hp)
 def test_periodic_sender_store_failure_cannot_publish_or_advance_tick_then_retry_once(self):
  self.primary();self.advance(1.01);f,w,e=self.target;ticks.bind(w,e);proposal=ticks.prepare(e)
  before=copy.deepcopy((e.state,w.store.state,w.rng.getstate()));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('periodic sender Store failed')):
   with self.assertRaises(OSError):ticks.commit(proposal)
  self.assertEqual((e.state,w.store.state,w.rng.getstate()),before);self.assertEqual(w.store.path.read_bytes(),disk)
  w.c.team.refresh_effects();self.assertEqual(transfer.incoming(self.source[1],self.source[2]),())
  ticks.commit(proposal);w.c.team.refresh_effects();self.assertEqual(len(transfer.incoming(self.source[1],self.source[2])),1)
  self.receiver_tick();hp=self.source[1].boss['hp'];self.advance(.26);self.request_tick();self.assertEqual(self.source[1].boss['hp'],hp)
 def test_periodic_receiver_store_failure_keeps_hp_ack_and_reward_for_exact_retry(self):
  self.primary();self.advance(1.01);self.request_tick();f,w,e=self.source;ticks.bind(w,e);proposal=ticks.prepare(e)
  before=copy.deepcopy((e.state,w.store.state,w.boss,w.rng.getstate()));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('periodic receiver Store failed')):
   with self.assertRaises(OSError):ticks.commit(proposal)
  self.assertEqual((e.state,w.store.state,w.boss,w.rng.getstate()),before);self.assertEqual(w.store.path.read_bytes(),disk)
  ticks.commit(proposal);hp=w.boss['hp'];w.c.team.refresh_effects();self.advance(.26);self.request_tick()
  self.assertEqual(w.boss['hp'],hp)
 def test_periodic_receiver_current_hp_floor_survives_stale_offer_and_store_retry(self):
  from dataclasses import replace
  self.primary();self.advance(1.01);self.request_tick();f,w,e=self.source
  draft=copy.deepcopy(w.store.state);draft.travel['instance']['hp'][str(w.boss['actor'])]=[2,w.boss['hp'][1]]
  w._commit(draft);w.boss['hp']=(2,w.boss['hp'][1]);original=w._npc;rewards=[]
  w.reward_provider=lambda *a:rewards.append(a)or[]
  with patch.object(w,'_npc',side_effect=lambda node=None:replace(original(node),hp_floor=1)):
   w.c.team.refresh_effects();ticks.bind(w,e);proposal=ticks.prepare(e)
   plan=proposal.action.quotes[0]['damage_plan'];self.assertEqual(plan['damage'],1);self.assertFalse(plan['killed'])
   before=copy.deepcopy((w.store.state,w.boss,e.state))
   with patch.object(w.store,'_commit',side_effect=OSError('locked periodic receiver Store')):
    with self.assertRaises(OSError):ticks.commit(proposal)
   self.assertEqual((w.store.state,w.boss,e.state),before)
   ticks.commit(proposal);w.c.team.refresh_effects();self.assertEqual(w.boss['hp'][0],1)
   self.advance(1.01);self.request_tick();self.receiver_tick()
   self.assertEqual(w.boss['hp'][0],1);self.assertFalse(rewards)
   self.assertTrue(all(not a['plan']['killed']for a in e.state['status'][transfer.ACK].values()))
 def test_periodic_receipt_survives_leave_and_sender_receipt_store_failure(self):
  self.primary();self.advance(1.01);self.request_tick();self.receiver_tick();f,w,e=self.target
  key=next(iter(e.state['status'][periodic.KEY]));self.registry.leave(w.c.team.lease);self.advance(.26)
  proposal=ticks.prepare(e);mailbox=self.registry._peer(w.c.team.lease).image_receipts
  with patch.object(w.store,'_commit',side_effect=OSError('periodic receipt Store failed')):
   with self.assertRaises(OSError):ticks.commit(proposal)
  self.assertIn(key,mailbox);ticks.commit(proposal);self.assertNotIn(key,mailbox)
  self.assertTrue(e.state['status'][periodic.RECEIVED][key]['accepted'])
 def test_sparse_poll_has_one_tick_and_mirror_expiry_stops_new_periodic_requests(self):
  self.primary();self.advance(3.2);self.request_tick();f,w,e=self.target
  self.assertEqual(len(e.state['status'][periodic.KEY]),1);self.receiver_tick();hp=self.source[1].boss['hp']
  self.advance(2);self.request_tick();self.assertEqual(self.source[1].boss['hp'],hp)
  self.assertFalse(e.state['status']['career_periodic_sources'])
  w.c.team.refresh_effects();self.assertFalse(transfer.incoming(self.source[1],self.source[2]))
 def test_stale_subject_hp_rebases_fixed_periodic_damage_without_new_rolls(self):
  self.primary();self.advance(1.01);self.request_tick();f,w,e=self.target;sf,sw,se=self.source
  row=next(iter(e.state['status'][periodic.KEY].values()));rng=w.rng.getstate()
  from static.skill_semantics.test_career_image_damage import ImageDamageTests
  from static.dungeons.test_dungeon_runtime import request
  ImageDamageTests.run_hit(self,sf,se,self.owner,request(20002001,841,row['image']))
  sw.c.team.refresh_effects();hp=sw.boss['hp'][0];self.advance(.26)
  # 原源方poll可能已经执行该周期；否则用同一已付款请求处理。
  ack=self.registry._peer(w.c.team.lease).image_receipts.get(row['key'])
  if ack is None:self.receiver_tick();ack=self.registry._peer(w.c.team.lease).image_receipts[row['key']]
  self.assertTrue(ack['accepted']);self.assertEqual(ack['plan']['damage'],row['amount']);self.assertEqual(w.rng.getstate(),rng)
  self.assertEqual(ack['plan']['hits'][0]['rolls'],[])
 def test_periodic_kill_uses_source_original_death_reward_once_and_hp_only(self):
  self.primary();sf,sw,se=self.source;f,w,e=self.target
  draft=copy.deepcopy(sw.store.state);draft.travel['instance']['hp'][str(sw.boss['actor'])]=[1,sw.boss['hp'][1]]
  sw._commit(draft);sw.boss['hp']=(1,sw.boss['hp'][1]);sw.c.team.refresh_effects()
  calls=[];sw.reward_provider=lambda *args:calls.append(args[:2])or[];dp=sw.boss['dingli']
  self.advance(1.01);self.request_tick();request=next(iter(e.state['status'][periodic.KEY].values()))
  receiver=self.receiver_tick();self.assertEqual(sw.boss['hp'][0],0);self.assertEqual(sw.boss['dingli'],dp)
  self.assertEqual(len(calls),1);self.assertEqual(sw.context['dead'].count(sw.boss['actor']),1)
  self.advance(.26);self.request_tick();self.assertEqual(e.state['status'][periodic.RECEIVED][request['key']]['damage'],1)
  self.assertEqual(len(calls),1);self.assertFalse(e.state['status']['career_periodic_sources'])
 def test_receiver_prepare_cannot_commit_after_actual_mirror_expiry(self):
  self.primary();self.advance(4.4);self.request_tick();sf,sw,se=self.source;ticks.bind(sw,se)
  p=ticks.prepare(se);before=copy.deepcopy((sw.store.state,sw.boss,se.state));self.advance(.6)
  with self.assertRaisesRegex(ValueError,'Remote image'):ticks.commit(p)
  self.assertEqual((sw.store.state,sw.boss,se.state),before)
 def test_uninstalled_or_mutated_periodic_source_never_publishes_request(self):
  self.primary();self.advance(1.01);f,w,e=self.target;ticks.bind(w,e);p=ticks.prepare(e)
  with self.assertRaisesRegex(ValueError,'installed'):periodic.installed_action(p.action)
  w.c.team.refresh_effects();self.assertFalse(transfer.incoming(self.source[1],self.source[2]))
  ticks.commit(p);w.c.team.refresh_effects();self.assertTrue(transfer.incoming(self.source[1],self.source[2]))
  row=next(iter(e.state['status'][periodic.KEY].values()));row['amount']+=1;w.c.team.refresh_effects()
  self.assertFalse(transfer.incoming(self.source[1],self.source[2]))
 def test_source_replacement_and_real_leave_revoke_uncommitted_periodic_request(self):
  for event in('replaced_subject','leave'):
   with self.subTest(event=event):
    self.primary();self.advance(1.01);self.request_tick();sf,sw,se=self.source
    if event=='replaced_subject':sw.boss=copy.deepcopy(sw.boss);sw.c.team.refresh_effects()
    else:self.registry.leave(self.target[1].c.team.lease)
    self.assertEqual(transfer.incoming(sw,se),());self.doCleanups()
 def test_new_attack_does_not_overwrite_paid_periodic_request_or_double_tick(self):
  self.primary();self.advance(1.01);self.request_tick();f,w,e=self.target
  old=copy.deepcopy(e.state['status'][periodic.KEY]);sf,sw,se=self.source
  newer=self.pending_hit(15304001,842);w.c.team.refresh_effects()
  current=transfer.incoming(sw,se);self.assertEqual(len(current),2)
  self.assertEqual(sum(r.get('transfer_kind')=='periodic'for r in current),1)
  self.assertEqual(e.state['status'][periodic.KEY],old)
  self.receiver_tick();f.skills.poll_replies();self.advance(.26);self.receiver_tick()
  self.advance(.26);self.request_tick();self.assertTrue(set(old)<=set(e.state['status'][periodic.RECEIVED]))
 def test_prior_actual_dayin_kill_same_tick_cannot_ack_unexecuted_bleed_as_damage(self):
  from static.skill_semantics.test_career_image_owner import ImageOwnerTests
  from static.skill_semantics.test_yihua_dayin_owner import DayinProductionTests
  import native_career_image_runtime as images
  self.primary();self.advance(1.01);sf,sw,se=self.source;f,w,e=self.target
  p,_,_=ImageOwnerTests.route(self,sf,se,self.owner,20003001,860);self.assertTrue(se.last_result['accepted'])
  ImageOwnerTests.answer(self,sf,p);out=ImageOwnerTests.settle(self,sf,se,images.next_prepare(sw,se))
  packet=out['packets'][0];self.owner.send_packet(sw.c.connection,packet);self.sockets[se.actor][1].recv(8192)
  ImageOwnerTests.settle(self,sf,se,images.next_prepare(sw,se));self.advance(1.01)
  draft=copy.deepcopy(sw.store.state);draft.travel['instance']['hp'][str(sw.boss['actor'])]=[1,sw.boss['hp'][1]]
  sw._commit(draft);sw.boss['hp']=(1,sw.boss['hp'][1]);sw.c.team.refresh_effects()
  self.request_tick();key=next(iter(e.state['status'][periodic.KEY]))
  p=DayinProductionTests.pulse(self,sf,sw,se)
  self.assertEqual([(q['damage_plan']['source_career_root'],q['damage_plan']['damage'])for q in p.action.quotes],[(20003001,1)])
  ticks.commit(p);ack=self.registry._peer(w.c.team.lease).image_receipts[key]
  self.assertFalse(ack['accepted']);self.assertIsNone(ack['plan']);self.assertEqual(sw.context['dead'].count(sw.boss['actor']),1)
  self.advance(.26);self.request_tick();self.assertEqual(e.state['status'][periodic.RECEIVED][key]['damage'],0)


class PublicRemotePeriodicTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  remote_tests.PublicRemoteImageTests.setUpClass();cls.profiles=remote_tests.PublicRemoteImageTests.profiles
 def peer(self,actor,career):return remote_tests.PublicRemoteImageTests.peer(self,actor,2 if career==1 else career)
 ready=remote_tests.PublicRemoteImageTests.ready
 raw=remote_tests.PublicRemoteImageTests.raw
 start_cast=remote_tests.PublicRemoteImageTests.start_cast
 pending_hit=remote_tests.PublicRemoteImageTests.pending_hit
 packets=remote_tests.PublicRemoteImageTests.packets
 deliver=remote_tests.PublicRemoteImageTests.deliver
 receive_hit=remote_tests.RemoteImageTests.receive_hit
 advance=RemotePeriodicTests.advance
 request_tick=RemotePeriodicTests.request_tick
 receiver_tick=RemotePeriodicTests.receiver_tick
 def primary(self):
  self.ready();f,w,e=self.target
  for node in w.state['mobs'].values():
   x,y,z,l=node['physical_position'];node['physical_position']=(x+2000,y,z,l)
   x,y,z,l=node['wire_position'];node['wire_position']=(x+2000,y,z,l)
  p=copy.deepcopy(e.profile);p.update(_knack_deco_groups=[15305300],deco_ids=expand_groups([15305300]));p=enhance_profile(p)
  w.c.profile=p;f.skills.update_profile(p);w.rng.seed(3)
  import struct
  pos=w._sample()['position'];raw=struct.pack('>IIQQIiiiB',41,0xc,0,e.actor,0xc,*pos)
  f.skills.movement.observe(0xc,raw)
  primary=self.pending_hit(15305001,843);self.receive_hit();w.accepted(f.skills.poll_replies())
  self.assertFalse(transfer.blocked(e));return primary
 def test_public_periodic_uses_original_world_hp_and_subject_rebind(self):
  self.primary();f,w,e=self.target;sf,sw,se=self.source;original=copy.deepcopy(w.state['mobs'])
  hp=sw.state['mobs'][self.subject]['hp'][0];self.advance(1.01);self.request_tick()
  row=next(iter(e.state['status'][periodic.KEY].values()));self.receiver_tick()
  self.assertEqual(sw.state['mobs'][self.subject]['hp'][0],hp-row['amount']);self.assertEqual(w.state['mobs'],original)
  self.assertEqual(se.state['career_image_owner']['entities']['jieyu']['subject_identity'],id(sw.state['mobs'][self.subject]))
  self.advance(.26);self.request_tick();self.assertIn(row['key'],e.state['status'][periodic.RECEIVED])
 def test_public_periodic_death_preserves_original_respawn_owner(self):
  self.primary();f,w,e=self.target;sf,sw,se=self.source;node=sw.state['mobs'][self.subject]
  node['hp']=(1,node['hp'][1]);entry=sw.entries[node['point_id']];entry['hp']=node['hp'];sw.c.team.refresh_effects()
  self.advance(1.01);self.request_tick();row=next(iter(e.state['status'][periodic.KEY].values()));self.receiver_tick()
  self.assertEqual(entry['hp'][0],0);self.assertFalse(entry['alive']);self.assertIsNotNone(entry['respawn_at'])
  self.assertEqual(len(sw.state['deaths']),1);self.advance(.26);self.request_tick()
  self.assertEqual(e.state['status'][periodic.RECEIVED][row['key']]['damage'],1);self.assertEqual(len(sw.state['deaths']),1)
