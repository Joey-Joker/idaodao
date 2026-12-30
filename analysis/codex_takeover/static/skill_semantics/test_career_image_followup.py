"""满技劈山真实已交付队友镜像追加，原Entry与双方Store闭环。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_image_remote as remote
from static.skill_semantics import test_career_team_effects as team_tests
import native_career_image_transfer as transfer
import native_career_image_periodic as periodic
import native_career_tick_owner as ticks


class ImageFollowupTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):remote.RemoteImageTests.setUpClass();cls.profiles=remote.RemoteImageTests.profiles
 peer=remote.RemoteImageTests.peer
 ready=remote.RemoteImageTests.ready
 activate=remote.RemoteImageTests.activate
 packets=remote.RemoteImageTests.packets
 deliver=remote.RemoteImageTests.deliver
 raw=remote.RemoteImageTests.raw
 start_cast=remote.RemoteImageTests.start_cast
 pending_hit=remote.RemoteImageTests.pending_hit
 receive_hit=remote.RemoteImageTests.receive_hit
 def begin(self,full=True,lethal=False,remote_only=False):
  self.attacker_career=3;self.ready(active=False)
  if lethal:self.set_receiver_hp(1)
  self.activate();self.deliver();f,w,e=self.target
  if remote_only:
   x,y,z,l=w.boss['physical'];w.boss['physical']=(x+10000,y,z,l)
  f.effect.powers[10]=(100 if full else 0,100);w.rng.seed(1)
  w.accepted(self.start_cast(13102101,1101)or[])
  for _ in range(70):
   if transfer.blocked(e):break
   team_tests.TeamEffectTests.advance(self,.05);w.accepted(f.skills.poll_replies())
  self.assertTrue(transfer.blocked(e),f.events[-8:]);return e._remote_image_pending
 def set_receiver_hp(self,hp):
  w=self.source[1];pair=(hp,w.boss['hp'][1]);draft=copy.deepcopy(w.store.state)
  draft.travel['instance']['hp'][str(w.boss['actor'])]=list(pair);w._commit(draft);w.boss['hp']=pair
  w.c.team.refresh_effects()
 def settle_primary(self):
  self.receive_hit();f,w,e=self.target;w.accepted(f.skills.poll_replies())
  self.assertFalse(transfer.blocked(e),f.events[-8:])
  return list(e.state.get('status',{}).get(periodic.KEY,{}).values())
 def consume(self):
  f,w,e=self.target;team_tests.TeamEffectTests.advance(self,.26);ticks.bind(w,e)
  p=ticks.prepare(e);self.assertIsNotNone(p);ticks.commit(p);return p
 def test_full_technique_original_hit_enqueues_real_remote_additional(self):
  p=self.begin();rows=self.settle_primary()
  self.assertEqual(len(rows),1)
  row=rows[0];self.assertEqual(row['transfer_kind'],'followup')
  self.assertEqual(p.offer['transfer_kind'],'mixed_area')
  self.assertEqual(row['original_numeric_leaf'],13102501);self.assertEqual(row['multiplier'],.5)
  f,w,e=self.target;sw=self.source[1];hp=sw.boss['hp'][0];rng=w.rng.getstate();resource=f.effect.powers[10];local=copy.deepcopy(w.boss)
  self.receive_hit();self.assertEqual(sw.boss['hp'][0],hp-row['plan']['damage'])
  self.consume()
  self.assertFalse(e.state['status'][periodic.KEY]);self.assertEqual(w.rng.getstate(),rng);self.assertEqual(f.effect.powers[10],resource)
  self.assertEqual(w.boss,local);self.assertEqual(resource,(50,100))
  old=copy.deepcopy((sw.boss,w.boss,e.state));w.accepted([p.raw]);self.assertEqual((sw.boss,w.boss,e.state),old)
 def test_single_remote_target_uses_same_source_without_local_alias(self):
  p=self.begin(remote_only=True);self.assertNotEqual(p.offer.get('transfer_kind'),'mixed_area')
  self.assertEqual(self.target[1].boss['hp'][0],700000);row=self.settle_primary()[0]
  hp=self.source[1].boss['hp'][0];self.receive_hit();self.consume()
  self.assertEqual(self.source[1].boss['hp'][0],hp-row['damage']);self.assertEqual(self.target[1].boss['hp'][0],700000)
 def test_not_full_has_no_extra_or_second_resource_gain(self):
  self.begin(full=False);rows=self.settle_primary();self.assertEqual(rows,[])
  self.assertEqual(self.target[0].effect.powers[10],(50,100))
 def test_primary_lethal_creates_no_extra_or_extra_random_roll(self):
  p=self.begin(lethal=True,remote_only=True);self.assertTrue(p.result['killed']);f,w,e=self.target;rng=w.rng.getstate()
  calls=[];self.source[1].reward_provider=lambda *a:calls.append(a[:2])or[]
  self.assertEqual(self.settle_primary(),[]);self.assertEqual(w.rng.getstate(),rng)
  self.assertEqual(len(calls),1);self.assertEqual(self.source[1].boss['hp'][0],0)
 def test_source_ack_store_failure_retries_original_extra_rng_once(self):
  self.begin();self.receive_hit();f,w,e=self.target;before=copy.deepcopy((e.state,w.store.state,w.rng.getstate(),f.effect.powers));hp=self.source[1].boss['hp']
  with patch.object(w.store,'_commit',side_effect=OSError('source followup Store')):f.skills.poll_replies()
  self.assertTrue(transfer.blocked(e));self.assertEqual((e.state,w.store.state,w.rng.getstate(),f.effect.powers),before)
  self.assertFalse([r for r in transfer.incoming(self.source[1],self.source[2])if r.get('transfer_kind')=='followup']);f.skills.poll_replies()
  self.assertFalse(transfer.blocked(e));self.assertEqual(len(e.state['status'][periodic.KEY]),1)
  self.assertNotEqual(w.rng.getstate(),before[2]);self.assertEqual(self.source[1].boss['hp'],hp);self.assertEqual(f.effect.powers[10],(50,100))
 def test_receiver_store_failure_retries_fixed_plan_without_rng(self):
  self.begin();row=self.settle_primary()[0];f,w,e=self.source;self.target[1].c.team.refresh_effects();ticks.bind(w,e)
  team_tests.TeamEffectTests.advance(self,.26);p=ticks.prepare(e);self.assertIsNotNone(p)
  self.assertEqual(p.action.quotes[0]['damage_plan']['remote_image_request']['key'],row['key'])
  before=copy.deepcopy((e.state,w.store.state,w.boss,w.rng.getstate()));arng=self.target[1].rng.getstate()
  with patch.object(w.store,'_commit',side_effect=OSError('additional receiver Store')):
   with self.assertRaises(OSError):ticks.commit(p)
  self.assertEqual((e.state,w.store.state,w.boss,w.rng.getstate()),before)
  ticks.commit(p);self.assertEqual(w.boss['hp'][0],before[2]['hp'][0]-row['damage'])
  self.assertEqual(self.target[1].rng.getstate(),arng);hp=w.boss['hp'];ticks.poll(e);self.assertEqual(w.boss['hp'],hp)
 def test_final_ack_store_failure_keeps_outbox_and_never_rehits(self):
  self.begin();self.settle_primary();self.receive_hit();f,w,e=self.target;hp=self.source[1].boss['hp']
  team_tests.TeamEffectTests.advance(self,.26);ticks.bind(w,e);p=ticks.prepare(e);before=copy.deepcopy((e.state,w.store.state,w.rng.getstate(),f.effect.powers))
  with patch.object(w.store,'_commit',side_effect=OSError('additional ACK Store')):
   with self.assertRaises(OSError):ticks.commit(p)
  self.assertEqual((e.state,w.store.state,w.rng.getstate(),f.effect.powers),before)
  ticks.commit(p);self.assertFalse(e.state['status'][periodic.KEY]);self.assertEqual(self.source[1].boss['hp'],hp)
  self.assertEqual(w.rng.getstate(),before[2]);self.assertEqual(f.effect.powers,before[3])
 def test_fixed_additional_rebases_changed_receiver_hp_and_rewards_once(self):
  self.begin();row=self.settle_primary()[0];self.set_receiver_hp(1);sw=self.source[1];calls=[]
  sw.reward_provider=lambda *a:calls.append(a[:2])or[];rng=self.target[1].rng.getstate()
  receiver=self.receive_hit();plan=receiver.action.quotes[0]['damage_plan']
  self.assertEqual(plan['damage'],1);self.assertEqual(plan['hits'][0]['rolls'],row['plan']['hits'][0]['rolls'])
  self.assertEqual(sw.boss['hp'][0],0);self.assertEqual(len(calls),1);self.consume()
  ticks.poll(self.source[2]);self.assertEqual(len(calls),1);self.assertEqual(self.target[1].rng.getstate(),rng)
 def test_plain_followup_action_does_not_gain_mirror_authority(self):
  self.begin();f,w,e=self.target;p=e._remote_image_pending
  from native_entry_runtime import _snapshot
  from native_career_image_remote import facts,filter_actions
  context=facts(p.selection,_snapshot(w,dict(spell=0,flow=0,target=0,observe_only=True)))
  action=dict(kind='followup_damage',source_root=13102101,target=p.offer['image'],multiplier=.5)
  routed,deferred=filter_actions(w,e,context,[action]);self.assertFalse(routed);self.assertEqual(len(deferred),1)
 def test_fenglei_pojun_remote_execute_preserves_real_local_area_extra(self):
  from native_knack_effects import expand_groups
  self.profiles=copy.deepcopy(self.profiles);self.profiles[1]['_knack_deco_groups']=[16107300]
  self.profiles[1]['deco_ids']=expand_groups([16107300]);self.attacker_career=1
  self.ready(active=False);self.set_receiver_hp(1);self.activate();self.deliver()
  f,w,e=self.target;hp=w.boss['hp'];p=self.pending_hit(16107001,1102)
  self.assertTrue(p.result['killed']);self.receive_hit();w.accepted(f.skills.poll_replies())
  self.assertFalse(transfer.blocked(e),f.events[-8:]);self.assertLess(w.boss['hp'][0],hp[0])
  self.assertFalse(e.state.get('status',{}).get(periodic.KEY,{}));self.assertEqual(self.source[1].boss['hp'][0],0)
 def test_expired_image_or_phase_keeps_committed_primary_reward_without_new_extra(self):
  for field in('image','phase'):
   with self.subTest(field=field):
    p=self.begin(remote_only=True);self.receive_hit();f,w,e=self.target;hp=self.source[1].boss['hp'];rng=w.rng.getstate()
    deadline=p.offer['until']if field=='image'else p.phase['expires']
    team_tests.TeamEffectTests.advance(self,deadline-f.clock()+.01);self.assertIsNotNone(transfer._ack(p))
    w.accepted(f.skills.poll_replies());self.assertFalse(transfer.blocked(e),f.events[-8:])
    self.assertFalse(e.state.get('status',{}).get(periodic.KEY,{}));self.assertEqual(f.effect.powers[10],(50,100))
    self.assertEqual(w.rng.getstate(),rng);self.assertEqual(self.source[1].boss['hp'],hp);self.doCleanups()


class PublicImageFollowupTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):remote.PublicRemoteImageTests.setUpClass();cls.profiles=remote.PublicRemoteImageTests.profiles
 def peer(self,actor,career):return remote.PublicRemoteImageTests.peer(self,actor,3 if career==1 else career)
 ready=remote.PublicRemoteImageTests.ready
 raw=remote.PublicRemoteImageTests.raw
 start_cast=remote.PublicRemoteImageTests.start_cast
 packets=remote.PublicRemoteImageTests.packets
 deliver=remote.PublicRemoteImageTests.deliver
 receive_hit=remote.RemoteImageTests.receive_hit
 consume=ImageFollowupTests.consume
 def test_public_full_technique_fixed_extra_uses_original_source_world_owner(self):
  self.ready();f,w,e=self.target;sf,sw,se=self.source;f.effect.powers[10]=(100,100);w.rng.seed(1)
  w.accepted(self.start_cast(13102101,1103)or[])
  for _ in range(70):
   if transfer.blocked(e):break
   team_tests.TeamEffectTests.advance(self,.05);w.accepted(f.skills.poll_replies())
  self.assertTrue(transfer.blocked(e),f.events[-8:]);pending=e._remote_image_pending
  self.receive_hit();w.accepted(f.skills.poll_replies());self.assertFalse(transfer.blocked(e))
  rows=list(e.state['status'][periodic.KEY].values());self.assertEqual(len(rows),1);row=rows[0]
  hp=sw.state['mobs'][self.subject]['hp'][0];local=copy.deepcopy(w.state['mobs']);rng=w.rng.getstate();resource=f.effect.powers[10]
  self.receive_hit();self.consume();self.assertEqual(sw.state['mobs'][self.subject]['hp'][0],hp-row['damage'])
  self.assertEqual(w.state['mobs'],local);self.assertEqual(w.rng.getstate(),rng);self.assertEqual(f.effect.powers[10],resource)
  self.assertEqual(se.state['career_image_owner']['entities']['jieyu']['subject_identity'],id(sw.state['mobs'][self.subject]))
  saved=copy.deepcopy((sw.state,w.state));w.accepted([pending.raw]);self.assertEqual((sw.state,w.state),saved)


if __name__=='__main__':unittest.main()
