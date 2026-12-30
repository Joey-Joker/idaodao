"""真实形神合、傀儡socket确认和队友镜像主击/追加的双方Store闭环。"""
import copy,random,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_image_remote as remote
from static.skill_semantics import test_career_team_effects as team_tests
from static.dungeons.test_dungeon_runtime import request
from native_career_puppet_runtime import PuppetRuntime
from native_local_server import wire
import native_career_image_transfer as transfer
import native_career_image_periodic as periodic
import native_career_tick_owner as ticks
import native_tangmen_followups as tangmen
import npc_terrain


class TangmenImageFollowupTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):remote.RemoteImageTests.setUpClass();cls.profiles=remote.RemoteImageTests.profiles
 peer=remote.RemoteImageTests.peer
 ready=remote.RemoteImageTests.ready
 activate=remote.RemoteImageTests.activate
 packets=remote.RemoteImageTests.packets
 deliver=remote.RemoteImageTests.deliver
 raw=remote.RemoteImageTests.raw
 start_cast=remote.RemoteImageTests.start_cast
 receive_hit=remote.RemoteImageTests.receive_hit
 def acknowledge_puppet(self,packets):
  tx,rx=self.sockets[self.target[2].actor]
  for packet in packets:
   self.assertTrue(self.puppet.send_owned_response(tx,packet));self.assertEqual(rx.recv(8192),wire(packet))
 def begin(self,root=14101001,*,ack=True,receiver_level=None,seed=1):
  self.attacker_career=4;self.ready();self.deliver();f,w,e=self.target
  if receiver_level is not None:
   receiver=self.source[1];receiver.boss['row']=copy.deepcopy(receiver.boss['row'])
   receiver.boss['row']['original_definition']['attributes']['nLevel']=receiver_level
   receiver.c.team.refresh_effects()
  c=w.c;c.dungeon=w;c.world_mobs=None;c.npcs.map_id=w.context['map_id']
  self.puppet=PuppetRuntime(c,c.connection,f.emit);self.puppet.scene_loaded(c.npcs.map_id)
  packets=self.puppet.poll();self.assertEqual(len(packets),1);self.acknowledge_puppet(packets)
  origin=f.f.terrain.point;w.boss['physical']=(origin[0]+10000,*origin[1:]);w.rng.seed(seed)
  raw=request(tangmen.SHAPE,1200,actor=e.actor);self.assertIsNone(w.preflight(0x172,raw))
  w.accepted(f.skills.handle_request(0x172,raw));w.accepted(f.skills.poll_replies())
  self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(tangmen.own(e.state)['statuses']['xingshen']['uses'],3)
  f.effect.powers[9]=(80,200)
  packets=self.start_cast(root,1201)
  placement=self.puppet.bridge.pending_outbox();self.assertTrue(placement)
  self.assertFalse(self.puppet.augment(dict(scope=e.scope))['puppet']['pose_fresh'])
  if ack:self.acknowledge_puppet(placement)
  w.accepted(packets or[])
  for _ in range(25):
   if transfer.blocked(e):break
   team_tests.TeamEffectTests.advance(self,.05);w.accepted(f.skills.poll_replies())
  self.assertTrue(transfer.blocked(e),f.events[-8:]);return e._remote_image_pending
 def settle_primary(self):
  self.receive_hit();f,w,e=self.target;w.accepted(f.skills.poll_replies())
  self.assertFalse(transfer.blocked(e),f.events[-8:]);w.c.team.refresh_effects()
  return [r for r in e.state.get('status',{}).get(periodic.KEY,{}).values()if r['transfer_kind']=='followup']
 def settle_followup(self,row):
  f,w,e=self.target;sf,sw,se=self.source;hp=sw.boss['hp'][0];rng=w.rng.getstate()
  incoming=transfer.incoming(sw,se);self.assertEqual([r['key']for r in incoming],[row['key']])
  self.receive_hit();self.assertEqual(sw.boss['hp'][0],hp-row['damage'])
  self.assertEqual(w.rng.getstate(),rng);ticks.bind(w,e);proposal=ticks.prepare(e)
  self.assertIsNotNone(proposal);ticks.commit(proposal)
  self.assertNotIn(row['key'],e.state['status'][periodic.KEY])
  self.assertEqual(e.state['status'][periodic.RECEIVED][row['key']]['damage'],row['damage'])
  return proposal
 def test_four_dark_skills_original_puppet_source_adds_one_remote_hit(self):
  for root in tangmen.COATTACK:
   with self.subTest(root=root):
    p=self.begin(root);f,w,e=self.target;local=copy.deepcopy(w.boss)
    self.assertEqual(tangmen.own(e.state)['statuses']['xingshen']['uses'],2)
    rows=self.settle_primary();self.assertEqual(len(rows),1);row=rows[0]
    attack=e._tangmen_followup_attacks[row['source_key']]
    self.assertIs(type(attack),tangmen.Attack);self.assertEqual(attack.source.root,root)
    self.assertIs(attack.phase.issued,p.phase);self.assertEqual(row['parent_committed_key'],p.offer['key'])
    self.assertEqual(row['original_numeric_leaf'],attack.leaf);self.assertGreater(row['damage'],0)
    self.assertEqual(attack.center,attack.source.ground.physical)
    self.assertEqual(attack.center,self.puppet.augment(dict(scope=e.scope))['puppet']['position'])
    self.settle_followup(row);self.assertEqual(tangmen.own(e.state)['statuses']['xingshen']['uses'],2)
    self.assertEqual(w.boss,local);hp=self.source[1].boss['hp'];rng=w.rng.getstate()
    ticks.poll(e);ticks.poll(self.source[2]);w.accepted([p.raw])
    self.assertEqual(self.source[1].boss['hp'],hp);self.assertEqual(w.rng.getstate(),rng)
    self.assertEqual(len(e.state['status'][periodic.RECEIVED]),1);self.doCleanups()
 def test_baoyu_extra_five_only_after_positive_followup_ack_and_once(self):
  p=self.begin(14103001);f,w,e=self.target;self.assertEqual(f.effect.powers[9],(80,200))
  rows=self.settle_primary();self.assertEqual(len(rows),1);row=rows[0]
  self.assertEqual(f.effect.powers[9],(85,200));self.assertEqual(row['baoyu_restore'],5)
  self.receive_hit();self.assertEqual(f.effect.powers[9],(85,200));hp=self.source[1].boss['hp']
  ticks.bind(w,e);proposal=ticks.prepare(e);self.assertIsNotNone(proposal)
  before=copy.deepcopy((e.state,w.store.state,w.rng.getstate(),f.effect.powers))
  with patch.object(npc_terrain,'show_committed_damage',wraps=npc_terrain.show_committed_damage)as feedback:
   with patch.object(w.store,'_commit',side_effect=OSError('唐门追加ACK Store失败')):
    with self.assertRaises(OSError):ticks.commit(proposal)
   self.assertEqual((e.state,w.store.state,w.rng.getstate(),f.effect.powers),before);feedback.assert_not_called()
   ticks.commit(proposal);self.assertEqual(f.effect.powers[9],(90,200))
   plan=proposal.context['remote_periodic_received'][0][1]['plan']
   self.assertEqual(plan['target'],row['image']);feedback.assert_called_once_with(w.terrain,e.scope,(plan,))
   self.assertNotIn(row['key'],e.state['status'][periodic.KEY]);ticks.poll(e);ticks.poll(self.source[2]);w.accepted([p.raw])
   self.assertEqual(feedback.call_count,1)
  self.assertEqual(f.effect.powers[9],(90,200));self.assertEqual(self.source[1].boss['hp'],hp)
  self.assertEqual(tangmen.own(e.state)['statuses']['xingshen']['uses'],2)
 def test_changed_profile_consumes_committed_followup_without_old_jiqiao_reward(self):
  self.begin(14103001);f,w,e=self.target;row=self.settle_primary()[0]
  self.receive_hit();hp=self.source[1].boss['hp'];rng=w.rng.getstate();self.assertEqual(f.effect.powers[9],(85,200))
  profile=copy.deepcopy(e.profile);profile['level']+=1;w.c.profile=profile;f.skills.update_profile(profile)
  from native_career_mechanic_state import profile_fingerprint
  self.assertNotEqual(row['attacker_profile'],profile_fingerprint(e.profile))
  ticks.bind(w,e);proposal=ticks.prepare(e);self.assertIsNotNone(proposal)
  with patch.object(npc_terrain,'show_committed_damage',wraps=npc_terrain.show_committed_damage)as feedback:
   packets=ticks.commit(proposal);self.assertTrue(any(int.from_bytes(p[4:8],'big')==0xda3 for p in packets))
   plan=proposal.context['remote_periodic_received'][0][1]['plan']
   feedback.assert_called_once_with(w.terrain,e.scope,(plan,));ticks.poll(e);self.assertEqual(feedback.call_count,1)
  self.assertNotIn(row['key'],e.state['status'][periodic.KEY])
  self.assertTrue(e.state['status'][periodic.RECEIVED][row['key']]['accepted'])
  self.assertEqual(f.effect.powers[9],(85,200));self.assertEqual(self.source[1].boss['hp'],hp);self.assertEqual(w.rng.getstate(),rng)
 def test_changed_followup_reward_after_receiver_store_rejects_then_original_ack_retries(self):
  self.begin(14103001);f,w,e=self.target;original=copy.deepcopy(self.settle_primary()[0]);self.receive_hit()
  self.assertEqual(f.effect.powers[9],(85,200));peer=self.registry._peer(w.c.team.lease,owner=True)
  self.assertIn(original['key'],peer.image_receipts)
  e.state['status'][periodic.KEY][original['key']]['baoyu_restore']=500
  before=copy.deepcopy((e.state,w.store.state,f.effect.powers,w.rng.getstate(),self.source[1].boss,peer.image_receipts))
  ticks.bind(w,e)
  with self.assertRaisesRegex(ValueError,'installed original request'):ticks.prepare(e)
  self.assertEqual((e.state,w.store.state,f.effect.powers,w.rng.getstate(),self.source[1].boss,peer.image_receipts),before)
  e.state['status'][periodic.KEY][original['key']]=original
  proposal=ticks.prepare(e);self.assertIsNotNone(proposal);ticks.commit(proposal)
  self.assertEqual(f.effect.powers[9],(90,200));self.assertNotIn(original['key'],peer.image_receipts)
  self.assertNotIn(original['key'],e.state['status'][periodic.KEY]);hp=self.source[1].boss['hp'];ticks.poll(e)
  self.assertEqual(f.effect.powers[9],(90,200));self.assertEqual(self.source[1].boss['hp'],hp)
 def test_unconfirmed_puppet_transport_never_claims_remote_coattack(self):
  self.begin(ack=False);self.assertEqual(self.settle_primary(),[])
  self.assertFalse(transfer.incoming(self.source[1],self.source[2]))
  self.assertTrue(self.puppet.bridge.pending_outbox())
  self.assertFalse(self.puppet.augment(dict(scope=self.target[2].scope))['puppet']['pose_fresh'])
 def test_actual_missed_primary_still_allows_independent_puppet_hit(self):
  p=self.begin(receiver_level=1000,seed=15);f,w,e=self.target;sw=self.source[1]
  rolls=random.Random(15);primary_roll=rolls.random();puppet_roll=rolls.random();hp=sw.boss['hp']
  self.assertEqual(p.result['damage'],0);self.assertFalse(p.result['hits'][0]['hit'])
  self.assertEqual(p.result['hits'][0]['hit_chance'],.05)
  self.assertEqual(p.result['hits'][0]['rolls'],[primary_roll])
  rows=self.settle_primary();self.assertEqual(len(rows),1);row=rows[0]
  self.assertEqual(sw.boss['hp'],hp);self.assertGreater(row['damage'],0)
  self.assertEqual(row['plan']['hits'][0]['hit_chance'],.05)
  self.assertTrue(row['plan']['hits'][0]['hit']);self.assertEqual(row['plan']['hits'][0]['rolls'][0],puppet_roll)
  self.settle_followup(row);self.assertEqual(sw.boss['hp'][0],hp[0]-row['damage'])
  self.assertEqual(tangmen.own(e.state)['statuses']['xingshen']['uses'],2)
  done=copy.deepcopy((sw.boss,f.effect.powers,w.rng.getstate()));w.accepted([p.raw]);ticks.poll(e)
  self.assertEqual((sw.boss,f.effect.powers,w.rng.getstate()),done)


if __name__=='__main__':unittest.main()
