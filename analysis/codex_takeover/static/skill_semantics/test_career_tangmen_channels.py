"""Actual typed requests/socket ACK/issued DEFAULT/temporary Store tests."""
import copy,socket,struct,unittest
from unittest.mock import patch
from static.skill_semantics.test_career_puppet_request import PlacementTests
from native_local_server import wire
from native_career_mechanic_state import NAMESPACE
import native_career_tangmen_channels as tm

class TangmenChannelTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):PlacementTests.setUpClass()
 def ready(self,placed=True,group=None,*,placement_wait=1.):
  fixture=PlacementTests();self.addCleanup(fixture.doCleanups)
  from static.skill_semantics.test_career_puppet_runtime import RuntimeTests
  old=RuntimeTests.profiles[4]
  if group:
   from native_knack_effects import expand_groups
   profile=copy.deepcopy(old);profile['_knack_deco_groups']=[group];profile['deco_ids']=expand_groups([group]);RuntimeTests.profiles[4]=profile
  try:f,e,r,tx,rx,events=fixture.ready()
  finally:RuntimeTests.profiles[4]=old
  if placed:
   fixture.route(f,e);fixture.answer(f,e)
   out=f.r.accepted(e.poll());packet=next(p for p in out if int.from_bytes(p[4:8],'big')==0xda3 and p[22]==9)
   r.send_owned_response(tx,packet);self.assertEqual(rx.recv(4096),wire(packet))
   f.clock.advance(placement_wait);f.r.accepted(f.skills.poll_replies())
  return f,e,r,tx,rx
 def step(self,f,seconds=0):
  f.clock.advance(seconds);return f.r.accepted(f.skills.poll_replies())
 def hits(self,f,root):return [v for k,v in f.events if k=='dungeon_player_hit'and v.get('spell')==root]
 def public(self,profile=None,*,path_targets=False,placement_wait=1.):
  from static.combat.test_entry_world import WorldEntryTests
  from static.combat import audit_normal_skill_routes as audit
  from native_career_enhancements import enhance_profile
  from native_gameplay import Skills
  from native_item_effects import ItemEffects
  from native_movement_state import MovementState
  from native_career_puppet_runtime import PuppetRuntime
  from native_zhenwu_shadow import CareerPuppet
  from native_entry_world import authority
  from pathlib import Path
  WorldEntryTests.setUpClass();f=WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups)
  w=f.w;c=f.c;c.npcs.scene='a'*32;w.scene=c.npcs.scene;w.state['scene']=c.npcs.scene
  for node in w.state['mobs'].values():node['scene']=w.scene
  p=enhance_profile(dict(copy.deepcopy(profile if profile is not None else audit.load_profiles(130)[4]),_description_semantics_enabled=True))
  c.profile=p;c.role=dict(actor_id=w.mall.actor,career=4,model='00000000');c.session_nonce='actual-public-tangmen-channel'
  c.shadow=CareerPuppet(c.role,lambda *a,**kw:None);c.world_mobs=w;c.dungeon=None;c.npcs.map_id=w.map_id
  powers={i:(v,v)for i,v in enumerate(p['powers'])if v>0 or i in(0,1,4)};powers.update(w.store.state.powers)
  f.effect=ItemEffects(w.mall.actor,powers,clock=f.f.clock);c.active[1].bag.effect_handler=f.effect
  root=Path(__file__).resolve().parents[2]
  s=Skills(root/'player_speed_candidate.dat',lambda ev,**kw:f.events.append((ev,kw)),profile=p,actor=w.mall.actor,
    clock=f.f.clock,movement=MovementState(w.mall.actor,(1000,1000,500,0)))
  s.skillbar.root=Path(f.f.tmp.name);s.skillbar.path=Path(f.f.tmp.name)/'tm.skillbar.json'
  s.bind_power_effect(f.effect);c.active[0]=s;f.skills=s;e=s.entry_skills
  e.bind_authority(lambda action,proposal:authority(w,action,proposal))
  tx,rx=socket.socketpair();rx.settimeout(.1);self.addCleanup(tx.close);self.addCleanup(rx.close)
  runtime=PuppetRuntime(c,tx,lambda *a,**kw:None);runtime.scene_loaded(w.map_id)
  packet=runtime.poll()[0];runtime.send_owned_response(tx,packet);rx.recv(4096)
  from static.world_mobs.test_world_mob_runtime import request
  original_positions={a:(n['physical_position'],n['wire_position'])for a,n in w.state['mobs'].items()}
  if not path_targets:
   for n in w.state['mobs'].values():
    for key in('physical_position','wire_position'):
     pos=n[key];n[key]=(pos[0],pos[1]+1000,*pos[2:])
  raw=request(14110001,880,0,target_type=2,target_raw=struct.pack('>4i',0,1500,1000,-987))
  self.assertIsNone(w.preflight(0x172,raw));self.assertEqual(s.handle_request(0x172,raw),[])
  job=e._career_puppet_requests[(14110001,880)]['job']
  f.f.terrain.results[job.ticket]=dict(scene=job.scope[2],points=[dict(**q,ok=True,physical_z=1000,wire_z=500)for q in job.points])
  out=w.accepted(e.poll());self.assertTrue(e.last_result['accepted'],e.last_result)
  packet=next(p for p in out if int.from_bytes(p[4:8],'big')==0xda3 and p[22]==9)
  runtime.send_owned_response(tx,packet);rx.recv(4096);f.f.clock.now+=placement_wait;w.accepted(s.poll_replies())
  if not path_targets:
   for actor,(physical,wirepos)in original_positions.items():w.state['mobs'][actor].update(physical_position=physical,wire_position=wirepos)
  return f,w,e,runtime,tx,rx
 def test_placement_group_41_followup_deadlines(self):
  from native_career_cast_bridge import PRECAST_TOLERANCE
  margin=round(PRECAST_TOLERANCE*1000)
  for kind in ('public','dungeon'):
   for skill,ready_ms in ((tm.EXPLODE,500),(tm.BIND,1000)):
    with self.subTest(kind=kind,skill=skill):
     wait=(ready_ms-margin-1)/1000
     if kind=='public':
      f,w,e,*_=self.public(placement_wait=wait);clock=f.f.clock
     else:
      f,e,*_=self.ready(placement_wait=wait);clock=f.clock
     before=copy.deepcopy((f.effect.powers,e.state))
     f.route(skill,898)
     self.assertFalse(e.last_result['accepted'],e.last_result)
     self.assertIn('公共调息',e.last_result['reason'])
     self.assertEqual((f.effect.powers,e.state),before)
     clock.now+=.001
     f.route(skill,899)
     self.assertTrue(e.last_result['accepted'],e.last_result)
     self.doCleanups()
 def test_qianji_twenty_half_second_positive_actual_phases_original_fee_once_each(self):
  f,e,r,tx,rx=self.ready();profile=copy.deepcopy(e.profile);before=f.effect.powers[9][0]
  f.route(tm.QIANJI,821);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(len(e.pending['plan']['stages']),20)
  import native_career_phase_bridge as bridge
  original=bridge.quote_player;quotes=[]
  def quote(*args,**kw):
   result=original(*args,**kw);quotes.append(result);return result
  with patch.object(bridge,'quote_player',side_effect=quote):
   self.step(f)
   self.assertEqual(f.effect.powers[9][0],before-10)
   for n in range(1,20):self.step(f,.50001)
  hits=self.hits(f,tm.QIANJI);self.assertEqual(len(hits),20)
  self.assertTrue(all(h['damage']>0 for h in hits));self.assertTrue(all(q['damage']>0 for q in quotes))
  self.assertEqual(e.profile,profile);self.assertNotIn(14119501,e.profile['skills'])
  # Existing explicit LOCAL restore25/2s remains independent;real fee ledger
  # counts20 tokens and no old pure tick receipts/cost owner is manufactured.
  status=e.state[NAMESPACE]['4']['statuses']
  paid=[k for k in status if k.startswith('qianji_paid:owned-phase:')]
  self.assertTrue(paid);self.assertNotIn('qianji_paid:tick:401',status)
  self.assertFalse(any(k=='dungeon_hit_rejected'for k,v in f.events))
 def test_qianji_failed_actual_phase_store_retries_same_raw_without_double_cost(self):
  f,e,r,tx,rx=self.ready();f.route(tm.QIANJI,822);self.step(f);f.clock.advance(.50001)
  raw=f.skills.poll_replies();before=copy.deepcopy((f.effect.powers,e.state,f.r.boss,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual channel Store failed')):self.assertEqual(f.r.accepted(raw),[])
  self.assertEqual((f.effect.powers,e.state,f.r.boss,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
  f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw);f.r.accepted(retry)
  self.assertEqual(f.effect.powers[9][0],before[0][9][0]-10)
  fee=f.effect.powers[9];f.r.accepted(retry);self.assertEqual(f.effect.powers[9],fee)
 def test_baoyu_six_real_body_phases_at_point_six_without_puppet(self):
  f,e,r,tx,rx=self.ready(False);f.route(tm.BAOYU,823);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(len(e.pending['plan']['stages']),6)
  self.step(f)
  for _ in range(5):self.step(f,.60001)
  hits=self.hits(f,tm.BAOYU);self.assertEqual(len(hits),6);self.assertTrue(all(h['damage']>0 for h in hits))
 def test_explosion_two_actual_phases_at_original_placed_center_and_original_recall(self):
  f,e,r,tx,rx=self.ready();before=f.effect.powers[9][0]
  pose=r.augment(dict(scope=e.scope))['puppet'];f.route(tm.EXPLODE,824)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(len(e.pending['plan']['stages']),2)
  self.step(f);self.step(f,.30001)
  hits=self.hits(f,tm.EXPLODE);self.assertEqual(len(hits),2);self.assertTrue(all(h['damage']>0 for h in hits))
  self.assertEqual(f.effect.powers[9][0],before-40)
  self.assertTrue(r.bridge.pending_outbox())
  self.assertEqual(e.pending['plan']['stages'][0]['row']['_career_tangmen_channel']['puppet']['position'],pose['position'])
 def test_bind_actual_cast_installs_control_from_placed_anchor(self):
  f,e,r,tx,rx=self.ready();f.route(tm.BIND,825);self.assertTrue(e.last_result['accepted'],e.last_result)
  lease=e.state['status']['career_controls'][str(f.r.boss['actor'])]
  self.assertEqual(lease['control'],'bind_no_movement_or_skills');self.assertAlmostEqual(lease['until']-f.clock(),5)
 def test_new_owner_skill_cancels_qianji_issued_generation_and_no_future_charge_without_damage(self):
  f,e,r,tx,rx=self.ready(placement_wait=2.);f.route(tm.QIANJI,826);self.step(f)
  self.assertEqual(len(self.hits(f,tm.QIANJI)),1)
  f.clock.advance(.1);f.route(14114001,827);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.step(f,.50001);fee=f.effect.powers[9]
  self.step(f,.50001);self.assertEqual(f.effect.powers[9],fee)
  self.assertEqual(len(self.hits(f,tm.QIANJI)),1)
 def test_public_explosion_uses_actual_puppet_xyz_multiple_original_generation_targets(self):
  f,w,e,r,tx,rx=self.public();before={a:n['hp'][0]for a,n in w.state['mobs'].items()}
  f.route(tm.EXPLODE,881);self.assertTrue(e.last_result['accepted'],e.last_result)
  w.accepted(f.skills.poll_replies())
  hits=[v for k,v in f.events if k=='world_mob_hit'and v['spell']==tm.EXPLODE]
  self.assertEqual(len(hits),2)
  self.assertTrue(all(w.state['mobs'][a]['hp'][0]<hp for a,hp in before.items()))
  pose=e.pending['plan']['stages'][0]['row']['_career_tangmen_channel']['puppet']['position']
  self.assertEqual(tuple(pose),(1500,1000,1000,0));self.assertEqual(w._sample()['physical_position'],(1000,1000,1000))
 def test_public_explosion_actual_store_fail_retries_two_target_batch_atomically(self):
  f,w,e,r,tx,rx=self.public();f.route(tm.EXPLODE,884);raw=f.skills.poll_replies()
  before=copy.deepcopy((w.state,e.state,e.serial,w.rng.getstate(),f.effect.powers));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('actual public puppet phase Store failed')):
   self.assertEqual(w.accepted(raw),[])
  self.assertEqual((w.state,e.state,e.serial,w.rng.getstate(),f.effect.powers),before);self.assertEqual(w.store.path.read_bytes(),disk)
  f.f.clock.now+=.31;retry=f.skills.poll_replies();self.assertEqual(retry,raw);w.accepted(retry)
  hits=[v for k,v in f.events if k=='world_mob_hit'and v['spell']==tm.EXPLODE];self.assertEqual(len(hits),2)
  w.accepted(retry);self.assertEqual(len([v for k,v in f.events if k=='world_mob_hit'and v['spell']==tm.EXPLODE]),2)
 def test_public_explosion_excludes_changed_unselected_generation(self):
  f,w,e,r,tx,rx=self.public();f.route(tm.EXPLODE,885)
  selected=f.f.target();other=next(a for a in w.state['mobs']if a!=selected);node=w.state['mobs'][other];hp=node['hp']
  node['generation']+=1;w.entries[node['point_id']]['generation']=node['generation']
  w.accepted(f.skills.poll_replies());self.assertEqual(w.state['mobs'][other]['hp'],hp)
  hits=[v for k,v in f.events if k=='world_mob_hit'and v['spell']==tm.EXPLODE];self.assertEqual(len(hits),1)
 def test_public_qianji_real_half_second_hits_front_rectangle_at_actual_puppet_center(self):
  f,w,e,r,tx,rx=self.public();before=f.effect.powers[9][0];f.route(tm.QIANJI,886)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(f.effect.powers[9][0],before-10)
  w.accepted(f.skills.poll_replies());self.assertEqual(f.effect.powers[9][0],before-10)
  f.f.clock.now+=.50001;w.accepted(f.skills.poll_replies());self.assertEqual(f.effect.powers[9][0],before-20)
  hits=[v for k,v in f.events if k=='world_mob_hit'and v['spell']==tm.QIANJI]
  self.assertEqual(len(hits),2);self.assertTrue(all(v['damage']>0 for v in hits))
  # Both original112-HP mobs die in phase one. Phase two is a real paid whiff;
  # no stronger fabricated NPC or replacement target is introduced.
  phases=[v for k,v in f.events if k=='career_world_entry_phase_committed'and v['root']==tm.QIANJI]
  self.assertEqual(len(phases),2)
 def test_qianji_insufficient_later_phase_never_damages_or_overdraws(self):
  f,e,r,tx,rx=self.ready(placement_wait=2.);f.effect.powers[9]=(20,f.effect.powers[9][1]);f.route(tm.QIANJI,887)
  self.step(f);self.step(f,.50001);self.assertEqual(f.effect.powers[9][0],0)
  hp=f.r.boss['hp'];self.step(f,.50001)
  self.assertEqual(f.effect.powers[9][0],0);self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(len(self.hits(f,tm.QIANJI)),2)
 def test_baoyu_selected_qisha_six_real_puppet_phases_triple_npc_damage(self):
  f,e,r,tx,rx=self.ready(group=14201423)
  f.route(14109001,889);self.step(f)
  f.route(tm.BAOYU,888);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(len(e.pending['plan']['stages']),6)
  packet=r.bridge.pending_outbox()[0];r.send_owned_response(tx,packet);self.assertEqual(rx.recv(4096),wire(packet))
  import native_career_phase_bridge as bridge
  original=bridge.quote_player;origins=[]
  def quote(p,*args,**kw):
   origins.append((p.facts['damage_source'],p.facts['damage_source_actor'],p.facts.get('tangmen_damage_origin'),p.math.damage_factor))
   return original(p,*args,**kw)
  with patch.object(bridge,'quote_player',side_effect=quote):
   for n in range(6):self.step(f,0 if n==0 else .60001);self.step(f)
  self.assertEqual(len(self.hits(f,tm.BAOYU)),6)
  self.assertEqual([s for s,a,p,factor in origins],['puppet']*6)
  puppet=r.augment(dict(scope=e.scope))['puppet']
  self.assertTrue(all(a==puppet['actor']and tuple(p)==tuple(puppet['position'])and factor==3 for s,a,p,factor in origins))
  self.assertTrue(all(s['row']['_career_tangmen_channel']['source_mode']=='puppet'for s in e.pending['plan']['stages']))
  self.assertNotIn(14111200,e.profile['_knack_deco_groups'])
 def test_baoyu_qisha_store_failure_retries_same_puppet_phase_once(self):
  f,e,r,tx,rx=self.ready(group=14201423)
  f.route(14109001,897);self.step(f);f.route(tm.BAOYU,898);self.assertTrue(e.last_result['accepted'],e.last_result)
  packet=r.bridge.pending_outbox()[0];r.send_owned_response(tx,packet);self.assertEqual(rx.recv(4096),wire(packet))
  self.step(f);self.assertEqual(len(self.hits(f,tm.BAOYU)),1)
  import native_career_tangmen_owned_channel as owned
  channel=getattr(e,owned.ATTR);f.clock.advance(.60001);raw=f.skills.poll_replies();self.assertTrue(raw)
  before=copy.deepcopy((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers,channel.done));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual Qisha puppet phase Store failed')):
   self.assertEqual(f.r.accepted(raw),[])
  self.assertEqual((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers,channel.done),before)
  self.assertEqual(f.store.path.read_bytes(),disk);self.assertEqual(len(self.hits(f,tm.BAOYU)),1)
  f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw);f.r.accepted(retry)
  self.assertEqual(len(self.hits(f,tm.BAOYU)),2)
  committed=copy.deepcopy((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers,channel.done));disk=f.store.path.read_bytes()
  f.r.accepted(retry)
  self.assertEqual((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers,channel.done),committed)
  self.assertEqual(f.store.path.read_bytes(),disk);self.assertEqual(len(self.hits(f,tm.BAOYU)),2)
  for _ in range(4):self.step(f,.60001)
  self.assertEqual(len(self.hits(f,tm.BAOYU)),6);self.assertEqual(channel.done,set(range(1,7)))
 def test_baoyu_second_actual_input_waits_original_terrain_then_single_finisher_and_backstep(self):
  f,e,r,tx,rx=self.ready(False);f.route(tm.BAOYU,882);self.step(f)
  f.clock.advance(.9);f.route(tm.BAOYU,883);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(len(e.pending['plan']['stages']),1)
  hp=f.r.boss['hp'];self.step(f)
  bridge=e._career_motion_bridge;self.assertEqual(len(bridge.rows),1)
  job=next(iter(bridge.rows.values()))['pending'].job
  self.assertEqual(job.points[-1]['x'],round(f.f.terrain.point[0]-300))
  self.assertEqual(f.r.boss['hp'],hp)
  f.f.terrain.results[job.ticket]=dict(scene=job.authority.scope[2],points=[dict(**q,ok=True,physical_z=1000,wire_z=10)for q in job.points])
  self.step(f,.01);self.assertFalse(bridge.rows)
  self.assertEqual(len(self.hits(f,tm.BAOYU)),2)
  self.assertTrue(e.state['status']['career_motion_receipts'])
  self.assertTrue(any(k=='career_description_phase_committed'and v.get('motion_issued')for k,v in f.events))
 def test_explosion_recall_sent_actual_socket_ack_keeps_cast_owned_previous_center(self):
  f,e,r,tx,rx=self.ready();origin=tuple(r.augment(dict(scope=e.scope))['puppet']['position'])
  f.route(tm.EXPLODE,892);packet=r.bridge.pending_outbox()[0]
  self.assertTrue(r.send_owned_response(tx,packet));self.assertEqual(rx.recv(4096),wire(packet))
  self.assertEqual(r.augment(dict(scope=e.scope))['puppet']['mode'],'following')
  self.step(f);self.step(f,.30001);self.assertEqual(len(self.hits(f,tm.EXPLODE)),2)
  self.assertEqual(tuple(e.pending['plan']['stages'][0]['row']['_career_tangmen_channel']['puppet']['position']),origin)
 def test_bind_real_tether_break_clears_actual_control_without_waiting_five_seconds(self):
  f,e,r,tx,rx=self.ready();f.route(tm.BIND,893);actor=f.r.boss['actor'];self.assertTrue(e.controlled(actor))
  p=f.f.terrain.point;f.f.terrain.point=(p[0]+3100,*p[1:]);self.step(f,1.01)
  self.assertFalse(e.controlled(actor));self.assertNotIn('bind',e.state[NAMESPACE]['4']['statuses'])
  self.assertLessEqual(f.r.boss['next_attack'],f.clock())
 def test_qianji_actual_npc_movement_planner_uses_slowed_original_speed_then_expires(self):
  f,e,r,tx,rx=self.ready();f.route(tm.QIANJI,894);self.step(f);boss=f.r.boss
  self.assertFalse(e.controlled(boss['actor']))
  lease=e.state['status']['career_tangmen_slows'][str(boss['actor'])];self.assertEqual(lease['multiplier'],.8)
  p=f.f.terrain.point;boss['physical']=(p[0]+2000,p[1],p[2],p[3]);boss['wire']=(p[0]+2000,p[1],10,p[3])
  boss['next_attack']=f.clock()+10
  base=max(100,min(900,int(boss['row']['original_definition']['attributes'].get('nBattleSpeed',300))))
  with patch.object(f.r,'_height',wraps=f.r._height)as path:
   f.r.poll_replies();move=next(call for call in path.call_args_list if call.args[0]=='move')
  self.assertEqual(move.kwargs['speed'],int(base*.8))
  f.clock.advance(2.01);self.assertEqual(tm.npc_speed(f.r,e,boss['actor'],base),base)
 def test_baoyu_selected_pojun_six_actual_puppet_phases(self):
  f,e,r,tx,rx=self.ready(group=14201424);f.route(14109001,895);self.step(f)
  f.route(tm.BAOYU,896);self.assertTrue(e.last_result['accepted'],e.last_result)
  packet=r.bridge.pending_outbox()[0];r.send_owned_response(tx,packet);self.assertEqual(rx.recv(4096),wire(packet))
  self.assertEqual(len(e.pending['plan']['stages']),6)
  self.step(f)
  for _ in range(5):self.step(f,.60001)
  self.assertEqual(len(self.hits(f,tm.BAOYU)),6)
  self.assertTrue(all(s['row']['_career_tangmen_channel']['source_mode']=='puppet'for s in e.pending['plan']['stages']))

if __name__=='__main__':unittest.main()
