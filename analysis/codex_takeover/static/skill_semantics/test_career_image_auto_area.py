"""原普通C2S与实际Area自动包含已交付镜像；不构造选择别名。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_image_area as mixed
from static.dungeons.test_dungeon_runtime import request
from static.skill_semantics.test_career_team_effects import TeamEffectTests
import native_career_image_transfer as transfer
import native_career_tick_owner as ticks


class AutomaticAreaTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):mixed.MixedAreaTests.setUpClass();cls.profiles=mixed.MixedAreaTests.profiles
 peer=mixed.MixedAreaTests.peer
 ready=mixed.MixedAreaTests.ready
 activate=mixed.MixedAreaTests.activate
 packets=mixed.MixedAreaTests.packets
 deliver=mixed.MixedAreaTests.deliver
 receive_hit=mixed.MixedAreaTests.receive_hit
 def cast(self,root=16108001,flow=950,target=None):
  f,w,e=self.target;raw=request(root,flow,w.boss['actor']if target is None else target)
  raw=raw[:16]+e.actor.to_bytes(8,'big')+raw[24:]
  self.assertIsNone(w.preflight(0x172,raw));w.accepted(f.skills.handle_request(0x172,raw)or[])
  self.assertTrue(e.last_result.get('accepted'),e.last_result)
  if root==16107001:
   query,=f.f.terrain.calls
   self.assertEqual(len(query['points']),4)
   f.f.terrain.results[query['id']]=dict(scene=query['scene'],points=[
    dict(q,ok=True,physical_z=f.f.terrain.point[2],wire_z=query['z'])for q in query['points']])
  for _ in range(30):
   if transfer.blocked(e):break
   TeamEffectTests.advance(self,.05)
   if hasattr(self,'third'):
    self.third[0].clock.advance(.05);self.third[1].c.team.refresh_effects()
   w.accepted(f.skills.poll_replies())
  return raw
 def test_actual_local_selected_request_hits_both_without_image_alias(self):
  self.ready();self.deliver();f,w,e=self.target;sw=self.source[1];raw=self.cast()
  self.assertTrue(transfer.blocked(e),f.events[-8:]);cast=w.casts[(16108001,950)]
  self.assertNotIn('image_alias',cast);self.assertNotIn('resolved_request',cast)
  self.assertEqual(cast['request']['selected_target_id'],w.boss['actor'])
  p=e._remote_image_pending;local=w.boss['hp'];self.assertLess(local[0],700000);self.assertEqual(sw.boss['hp'][0],700000)
  self.receive_hit();w.accepted(f.skills.poll_replies())
  self.assertFalse(transfer.blocked(e));self.assertEqual(sw.boss['hp'][0],700000-p.result['damage']);self.assertEqual(w.boss['hp'],local)
 def test_no_selected_target_still_uses_original_forward_area(self):
  self.ready();self.deliver();raw=self.cast(flow=951,target=0);f,w,e=self.target
  self.assertTrue(transfer.blocked(e),f.events[-8:]);self.assertEqual(w.casts[(16108001,951)]['request']['selected_target_id'],0)
  self.receive_hit();f.skills.poll_replies();self.assertFalse(transfer.blocked(e))
 def test_only_remote_targets_inside_area_need_no_fake_local_npc(self):
  self.ready();self.deliver();f,w,e=self.target;x,y,z,l=w.boss['physical'];w.boss['physical']=(x+2000,y,z,l)
  before=copy.deepcopy(w.boss);self.cast(flow=952,target=0)
  self.assertTrue(transfer.blocked(e),f.events[-8:]);event=next(v for k,v in f.events if k=='remote_image_area_committed')
  self.assertEqual(event['local_targets'],[]);self.assertEqual(event['hit_count'],1);self.assertEqual(w.boss,before)
  self.receive_hit();f.skills.poll_replies();self.assertEqual(w.boss,before);self.assertFalse(transfer.blocked(e))
 def third_source(self):
  import native_career_image_runtime as images
  from native_career_image_owner import POLICY
  from native_entry_runtime import _snapshot
  from static.skill_semantics.test_career_image_owner import ImageOwnerTests
  third=self.peer(self.target[2].actor+1,career=9);f,w,e=third;f.clock.now=self.now
  x,y,z,l=w.boss['physical'];f.f.terrain.point=(x-100,y,z,l)
  token=self.source[1].c.team.invite(e.actor);w.c.team.answer(token,True);w.c.team.poll_replies()
  context=_snapshot(w,dict(spell=0,observe_only=True));b=images.attach(w,e,w.c.connection,context,local_mapping_policy=POLICY)
  raw=request(20013001,953,w.boss['actor']);raw=raw[:16]+e.actor.to_bytes(8,'big')+raw[24:]
  w.preflight(0x172,raw);w.accepted(f.skills.handle_request(0x172,raw)or[]);self.assertTrue(e.last_result['accepted'])
  for g in b._jobs.values():w.terrain.results[g.ticket]=dict(scene=g.scope[2],points=[dict(**p,ok=True,physical_z=g.origin[2],wire_z=10)for p in g.points])
  out=ImageOwnerTests.settle(self,f,e,images.next_prepare(w,e));packet=out['packets'][0];b.send_packet(w.c.connection,packet)
  self.sockets[e.actor][1].recv(8192);ImageOwnerTests.settle(self,f,e,images.next_prepare(w,e))
  w.c.team.refresh_effects();self.deliver();self.third=third;return third
 def receive(self,peer):
  f,w,e=peer;ticks.bind(w,e);p=ticks.prepare(e)
  if p is None:
   for pf,pw,pe in(self.source,self.target,self.third):pf.clock.advance(.26);pw.c.team.refresh_effects()
   self.now+=.26;p=ticks.prepare(e)
  self.assertIsNotNone(p);ticks.commit(p);w.c.team.refresh_effects()
 def test_two_actual_remote_owners_get_one_quote_each_and_reverse_ack_order(self):
  self.ready();self.deliver();third=self.third_source();f,w,e=self.target
  self.cast(flow=954);rows=transfer._all_pending(e);self.assertEqual(len(rows),2)
  self.assertEqual(len({p.offer['source_lease']for p in rows}),2);self.assertEqual(len({p.offer['image']for p in rows}),2)
  event=next(v for k,v in f.events if k=='remote_image_area_committed');self.assertEqual(event['hit_count'],3)
  before=w.boss['hp'];sources={p[2].actor:p for p in(self.source,third)}
  last=sources[rows[1].selection.offer['source_actor']];first=sources[rows[0].selection.offer['source_actor']]
  self.receive(last);self.assertTrue(f.skills.poll_replies());self.assertTrue(transfer.blocked(e))
  self.assertEqual(len(e.state['status'][transfer.DONE]),1)
  self.receive(first);first_output=f.skills.poll_replies();self.assertTrue(first_output);self.assertFalse(transfer.blocked(e))
  for p in rows:self.assertEqual(sources[p.selection.offer['source_actor']][1].boss['hp'][0],700000-p.result['damage'])
  self.assertEqual(w.boss['hp'],before);self.assertEqual(len(e.state['status'][transfer.DONE]),2)
 def test_multi_receiver_failed_store_does_not_lose_other_committed_ack(self):
  self.ready();self.deliver();self.third_source();f,w,e=self.target;self.cast(flow=955);rows=transfer._all_pending(e)
  by_actor={p[2].actor:p for p in(self.source,self.third)};peer=by_actor[rows[0].selection.offer['source_actor']]
  owner=peer[1];ticks.bind(owner,peer[2]);proposal=ticks.prepare(peer[2]);local=w.boss['hp']
  with patch.object(owner.store,'_commit',side_effect=OSError('one remote failed')):
   with self.assertRaises(OSError):ticks.commit(proposal)
  self.receive(by_actor[rows[1].selection.offer['source_actor']]);self.assertTrue(transfer.blocked(e));self.assertEqual(w.boss['hp'],local)
  ticks.commit(proposal);owner.c.team.refresh_effects()
  f.skills.poll_replies();f.skills.poll_replies();self.assertFalse(transfer.blocked(e));self.assertEqual(w.boss['hp'],local)
 def test_multiple_remote_hit_resource_once_and_no_single_target_bonus(self):
  self.attacker_career=9;self.ready();self.deliver();self.third_source();f,w,e=self.target;f.effect.powers[9]=(0,100)
  self.cast(root=20007001,flow=956);self.assertEqual(len(transfer._all_pending(e)),2);self.assertEqual(f.effect.powers[9][0],30)
  event=next(v for k,v in f.events if k=='remote_image_area_committed');self.assertEqual(event['hit_count'],3)
  self.receive(self.source);self.receive(self.third);f.skills.poll_replies();f.skills.poll_replies()
  self.assertFalse(transfer.blocked(e));self.assertEqual(f.effect.powers[9][0],30)
 def test_new_skill_keeps_committed_second_receipt_and_cancels_uncommitted_first(self):
  self.attacker_career=9;self.ready();self.deliver();self.third_source();f,w,e=self.target
  f.effect.powers[9]=(0,100);self.cast(root=20007001,flow=957);rows=transfer._all_pending(e)
  sources={p[2].actor:p for p in(self.source,self.third)}
  second=sources[rows[1].selection.offer['source_actor']];first=sources[rows[0].selection.offer['source_actor']]
  self.receive(second);localhp=w.boss['hp'];sourcehp=second[1].boss['hp']
  wait=f.c.fashion_summons.cooldowns[(e.actor,0)]-f.clock()
  TeamEffectTests.advance(self,wait)
  self.third[0].clock.advance(wait);self.third[1].c.team.refresh_effects()
  raw=request(20002001,958,w.boss['actor']);raw=raw[:16]+e.actor.to_bytes(8,'big')+raw[24:]
  w.preflight(0x172,raw);out=f.skills.handle_request(0x172,raw);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertFalse(transfer.blocked(e));self.assertEqual(w.boss['hp'],localhp);self.assertEqual(second[1].boss['hp'],sourcehp)
  self.assertEqual(first[1].boss['hp'][0],700000);self.assertIn(rows[1].offer['key'],e.state['status'][transfer.DONE])
  self.assertNotIn(rows[0].offer['key'],e.state['status'][transfer.DONE]);self.assertEqual(f.effect.powers[9][0],40)
 def test_selected_mirror_death_does_not_prevent_other_mirror_ack(self):
  from static.skill_semantics.test_career_image_remote import RemoteImageTests
  self.ready();self.deliver();self.third_source();f,w,e=self.target;sf,sw,se=self.source
  draft=copy.deepcopy(sw.store.state);draft.travel['instance']['hp'][str(sw.boss['actor'])]=[1,sw.boss['hp'][1]]
  sw._commit(draft);sw.boss['hp']=(1,sw.boss['hp'][1]);sw.c.team.refresh_effects()
  raw=RemoteImageTests.raw(self,16108001,959);w.preflight(0x172,raw);w.accepted(f.skills.handle_request(0x172,raw)or[])
  for _ in range(30):
   if transfer.blocked(e):break
   for pf,pw,pe in(self.source,self.target,self.third):pf.clock.advance(.05);pw.c.team.refresh_effects()
   self.now+=.05;w.accepted(f.skills.poll_replies())
  self.assertEqual(len(transfer._all_pending(e)),2)
  self.receive(self.source);f.skills.poll_replies();self.assertEqual(sw.boss['hp'][0],0)
  self.receive(self.third);self.assertTrue(f.skills.poll_replies());self.assertFalse(transfer.blocked(e))
 def test_source_without_successful_delivery_is_not_automatically_targetable(self):
  self.ready();f,w,e=self.target;self.cast(flow=960)
  self.assertFalse(transfer.blocked(e));self.assertLess(w.boss['hp'][0],700000)
  self.assertEqual(self.source[1].boss['hp'][0],700000)
 def test_spawn_delivered_after_cast_cannot_enter_existing_area_generation_locks(self):
  self.ready();f,w,e=self.target;raw=request(16108001,961,w.boss['actor']);raw=raw[:16]+e.actor.to_bytes(8,'big')+raw[24:]
  self.assertIsNone(w.preflight(0x172,raw));self.deliver();w.accepted(f.skills.handle_request(0x172,raw)or[])
  for _ in range(24):TeamEffectTests.advance(self,.05);w.accepted(f.skills.poll_replies())
  self.assertFalse(transfer.blocked(e));self.assertEqual(self.source[1].boss['hp'][0],700000);self.assertLess(w.boss['hp'][0],700000)
 def test_initial_area_store_failure_never_publishes_any_remote_offer(self):
  self.ready();self.deliver();self.third_source();f,w,e=self.target;raw=request(16108001,962,w.boss['actor']);raw=raw[:16]+e.actor.to_bytes(8,'big')+raw[24:]
  w.preflight(0x172,raw);w.accepted(f.skills.handle_request(0x172,raw)or[]);due=[]
  for _ in range(24):
   for pf,pw,pe in(self.source,self.target,self.third):pf.clock.advance(.05);pw.c.team.refresh_effects()
   self.now+=.05;due=f.skills.poll_replies()
   if any((e.authorize(p)or{}).get('kind')=='default'for p in due):break
   w.accepted(due)
  before=copy.deepcopy((w.store.state,w.boss,e.state,w.rng.getstate()))
  with patch.object(w.store,'_commit',side_effect=OSError('auto-area Store')):w.accepted(due)
  self.assertEqual((w.store.state,w.boss,e.state,w.rng.getstate()),before);self.assertFalse(transfer.blocked(e))
  w.c.team.refresh_effects();self.assertFalse(transfer.incoming(self.source[1],self.source[2]));self.assertFalse(transfer.incoming(self.third[1],self.third[2]))
 def test_multiple_remote_targets_with_no_local_hit_only_award_resource_once(self):
  self.attacker_career=9;self.ready();self.deliver();self.third_source();f,w,e=self.target
  x,y,z,l=w.boss['physical'];w.boss['physical']=(x+2000,y,z,l);f.effect.powers[9]=(0,100)
  self.cast(root=20007001,flow=963,target=0);self.assertEqual(len(transfer._all_pending(e)),2)
  self.assertEqual(f.effect.powers[9][0],0);self.receive(self.source);self.receive(self.third)
  f.skills.poll_replies();self.assertEqual(f.effect.powers[9][0],30);f.skills.poll_replies()
  self.assertEqual(f.effect.powers[9][0],30);self.assertFalse(transfer.blocked(e));self.assertEqual(w.boss['hp'][0],700000)
 def test_single_target_skill_does_not_gain_automatic_remote_targets(self):
  self.ready();self.deliver();self.cast(root=16107001,flow=964);f,w,e=self.target
  self.assertFalse(transfer.blocked(e));self.assertLess(w.boss['hp'][0],700000);self.assertEqual(self.source[1].boss['hp'][0],700000)
 def test_remote_mirror_behind_or_wrong_layer_is_excluded_from_original_shape(self):
  for mode in('behind','layer'):
   with self.subTest(mode=mode):
    self.ready();self.deliver();f,w,e=self.target;x,y,z,l=w.boss['physical']
    if mode=='behind':f.f.terrain.point=(x+300,y,z,l);w.boss['physical']=(x+400,y,z,l)
    else:f.f.terrain.point=(x-100,y,z,l+1);w.boss['physical']=(x,y,z,l+1)
    w.c.team.refresh_effects();self.cast(flow=965);self.assertFalse(transfer.blocked(e))
    self.assertEqual(self.source[1].boss['hp'][0],700000);self.assertLess(w.boss['hp'][0],700000);self.doCleanups()
 def test_auto_area_target_lifetime_rechecked_before_original_sender_store(self):
  import native_career_image_area as area
  self.ready();self.deliver();f,w,e=self.target;sf,sw,se=self.source
  raw=request(16108001,966,w.boss['actor']);raw=raw[:16]+e.actor.to_bytes(8,'big')+raw[24:]
  w.preflight(0x172,raw);w.accepted(f.skills.handle_request(0x172,raw)or[])
  real=area.bridge.finish
  def replace_source(*args,**kwargs):
   result=real(*args,**kwargs);sw.boss=copy.deepcopy(sw.boss);sw.c.team.refresh_effects();return result
  for _ in range(30):
   TeamEffectTests.advance(self,.05)
   with patch.object(area.bridge,'finish',replace_source):w.accepted(f.skills.poll_replies())
   if any(k=='career_description_phase_exception'for k,v in f.events):break
  self.assertFalse(transfer.blocked(e));self.assertEqual(w.boss['hp'][0],700000)
 def test_actual_multi_receipt_feedback_each_crosses_original_sender_once(self):
  import socket
  from static.test_career_session_integration import CareerSessionTests,CANDIDATE
  from native_career_team_effects import snapshot
  from native_local_server import ReplaySession,wire
  self.ready();self.deliver();self.third_source();f,w,e=self.target
  case=CareerSessionTests();case.setUp();self.addCleanup(case.tearDown);c=case.session;c.__dict__.update(vars(w.c))
  w.c=c;f.c=c;f.f.c=c;c.team.c=c;c.team.effects=lambda:snapshot(c,f.f.terrain)
  self.cast(flow=967);self.receive(self.source);self.receive(self.third)
  replay=ReplaySession(CANDIDATE,[c]);visuals=[]
  for _ in range(2):
   out=w.accepted(f.skills.poll_replies());visuals.extend(p for p in out if int.from_bytes(p[4:8],'big')==0x15f)
  self.assertEqual(len(visuals),2);self.assertNotEqual(visuals[0],visuals[1])
  for packet in visuals:
   self.assertTrue(replay.send_owned_response(c.connection,packet));self.assertEqual(self.sockets[e.actor][1].recv(8192),wire(packet))
  for packet in visuals:self.assertTrue(replay.send_owned_response(c.connection,packet))
  with self.assertRaises(socket.timeout):self.sockets[e.actor][1].recv(8192)
 def test_only_remote_multi_critical_sources_install_separate_periodic_streams(self):
  from native_career_enhancements import enhance_profile
  from native_knack_effects import expand_groups
  self.attacker_career=2;self.ready();self.deliver();self.third_source();f,w,e=self.target
  x,y,z,l=w.boss['physical'];w.boss['physical']=(x+3000,y,z,l)
  p=copy.deepcopy(e.profile);p.update(_knack_deco_groups=[15304300],deco_ids=expand_groups([15304300]));p['fight'][39]=1000
  p=enhance_profile(p);w.c.profile=p;f.skills.update_profile(p);w.rng.seed(3)
  self.cast(root=15304001,flow=968,target=0);rows=transfer._all_pending(e);self.assertEqual(len(rows),2)
  self.receive(self.source);self.receive(self.third);f.skills.poll_replies();f.skills.poll_replies()
  self.assertFalse(transfer.blocked(e));records=e.state['status']['career_periodic_sources'];self.assertEqual(len(records),2)
  self.assertEqual({r['target']for r in records.values()},{p.offer['image']for p in rows})


class PublicAutomaticAreaTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):mixed.PublicMixedAreaTests.setUpClass();cls.profiles=mixed.PublicMixedAreaTests.profiles
 peer=mixed.PublicMixedAreaTests.peer
 ready=mixed.PublicMixedAreaTests.ready
 packets=mixed.PublicMixedAreaTests.packets
 deliver=mixed.PublicMixedAreaTests.deliver
 receive_hit=mixed.PublicMixedAreaTests.receive_hit
 def test_public_actual_npc_selection_and_empty_selection_include_delivered_mirror(self):
  for selected in(True,False):
   with self.subTest(selected=selected):
    self.ready();f,w,e=self.target;sf,sw,se=self.source
    raw=request(16108001,970,sorted(w.state['mobs'])[0]if selected else 0);raw=raw[:16]+e.actor.to_bytes(8,'big')+raw[24:]
    self.assertIsNone(w.preflight(0x172,raw));w.accepted(f.skills.handle_request(0x172,raw)or[])
    for _ in range(30):
     if transfer.blocked(e):break
     TeamEffectTests.advance(self,.05);w.accepted(f.skills.poll_replies())
    self.assertTrue(transfer.blocked(e),f.events[-8:]);cast=w.casts[(16108001,970)]
    self.assertNotIn('image_alias',cast);p=e._remote_image_pending;self.assertEqual(p.offer['area_facts']['target_count'],3)
    self.assertTrue(all(m['hp'][0]<700000 for m in w.state['mobs'].values()));local=copy.deepcopy(w.state)
    self.receive_hit();w.accepted(f.skills.poll_replies());self.assertFalse(transfer.blocked(e))
    self.assertEqual(w.state,local);self.assertEqual(sw.state['mobs'][self.subject]['hp'][0],700000-p.result['damage']);self.doCleanups()


if __name__=='__main__':unittest.main()
