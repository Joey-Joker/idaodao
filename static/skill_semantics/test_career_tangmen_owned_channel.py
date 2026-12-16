"""Actual paid original DEFAULT handoff and real new-generation casts."""
import copy,struct,unittest
from unittest.mock import patch
from static.skill_semantics.test_career_tangmen_channels import TangmenChannelTests
from native_career_mechanic_state import NAMESPACE
import native_career_tangmen_owned_channel as owned

class OwnedChannelTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):TangmenChannelTests.setUpClass()
 def ready(self,group=None):
  fixture=TangmenChannelTests();self.addCleanup(fixture.doCleanups)
  f,e,r,tx,rx=fixture.ready(group=group)
  f.route(owned.ROOT,1101);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.step(f);s=getattr(e,owned.ATTR);self.assertEqual(s.done,{1});self.assertTrue(s.owned)
  return f,e,r,s
 def step(self,f,seconds=0):f.clock.advance(seconds);return f.r.accepted(f.skills.poll_replies())
 def hits(self,f):return [v for k,v in f.events if k=='dungeon_player_hit'and v.get('spell')==owned.ROOT]
 def owned_hits(self,f):return [v for k,v in f.events if k=='career_tangmen_owned_phase_committed'and v['root']==owned.ROOT]
 def test_real_new_puppet_cast_with_learned_parallel_keeps_original_body_channel_budget(self):
  f,e,r,s=self.ready();source=s.source;generation=e.generation;f.clock.advance(.1)
  f.route(14112001,1102);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertGreater(e.generation,generation);self.assertEqual(e.state[NAMESPACE]['4']['statuses']['baoyu']['mode'],'owner')
  self.step(f);self.step(f,.50001)
  self.assertEqual(len(self.owned_hits(f)),1);self.assertEqual(self.owned_hits(f)[0]['source'],'owner')
  self.assertEqual(self.owned_hits(f)[0]['source_generation'],source.generation)
  self.assertEqual(self.owned_hits(f)[0]['current_generation'],e.generation)
  self.assertTrue(all(p['root']!=owned.ROOT for p in e.issued.values()))
  for _ in range(4):self.step(f,.60001)
  self.assertEqual(len(self.owned_hits(f)),5)
  self.assertEqual(e.state[NAMESPACE]['4']['statuses']['baoyu']['until'],source.until)
 def test_real_substitute_qisha_cancels_remaining_body_channel_and_backsteps_before_more_new_casts(self):
  f,e,r,s=self.ready(14111200);generation=e.generation;f.clock.advance(.1)
  f.route(14111001,1103);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertGreater(e.generation,generation);self.assertNotIn('baoyu',e.state[NAMESPACE]['4']['statuses'])
  self.assertIsNone(s.source);self.assertIsNone(s.pending);self.assertFalse(s.owned)
  for _ in range(80):
   self.step(f)
   bridge=getattr(e,'_career_motion_bridge',None)
   rows=[]if bridge is None else[row['pending']for row in bridge.rows.values()if row['pending'].job.authority.root==14111001]
   if rows:break
   f.clock.advance(.05)
  self.assertEqual(len(rows),1,'自替身七杀未进入真实地面后撤Owner')
  pending=rows[0];self.assertEqual(pending.job.authority.behavior,141323)
  self.assertEqual(pending.job.action['direction'],'backward');self.assertIn('LOCAL',pending.job.action['policy'])
  from static.skill_semantics.test_career_described_motion import DescribedMotionTests
  from native_dungeon_packets import _cast_layout
  output=DescribedMotionTests.finish(DescribedMotionTests(),f,e,pending)
  self.assertEqual(sum(31 in _cast_layout(packet)[3]for packet in output if int.from_bytes(packet[4:8],'big')==0x15f),1)
  self.assertEqual(f.r.accepted([pending.raw]),[])
  f.clock.advance(.1);f.route(14114001,1104)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertIsNone(s.source)
  import native_career_phase_bridge as bridge
  original=bridge.quote_player;factors=[]
  def quote(p,*args,**kwargs):
   if p.facts.get('owned_baoyu_source'):factors.append((p.math.damage_factor,p.facts['damage_source'],p.facts['damage_source_actor']))
   return original(p,*args,**kwargs)
  with patch.object(bridge,'quote_player',side_effect=quote):
   self.step(f,.40001)
   for _ in range(4):self.step(f,.60001)
  self.assertEqual(self.owned_hits(f),[]);self.assertEqual(factors,[])
  self.assertEqual(len(self.hits(f)),1);self.assertEqual(s.done,{1});self.assertEqual(s.poll(),[])
  self.assertTrue(all(p['root']!=owned.ROOT or p.get('valid')is not True for p in e.issued.values()))
 def test_failed_new_substitute_store_cannot_transfer_or_advance_independent_generation(self):
  f,e,r,s=self.ready(14111200);source=s.source;generation=e.generation;mode=e.state[NAMESPACE]['4']['statuses']['baoyu']['mode'];disk=f.store.path.read_bytes()
  f.clock.advance(.1)
  with patch.object(f.store,'_commit',side_effect=OSError('actual new substitute Cast failed')):f.route(14111001,1105)
  self.assertFalse(e.last_result['accepted']);self.assertEqual(e.generation,generation);self.assertIs(s.source,source)
  self.assertEqual(e.state[NAMESPACE]['4']['statuses']['baoyu']['mode'],mode);self.assertEqual(f.store.path.read_bytes(),disk)
  self.step(f,.50001);self.assertEqual(self.owned_hits(f)[0]['source'],'owner')
 def test_owned_phase_store_failure_retries_same_sealed_raw_without_double_hp_rng_or_resources(self):
  from static.combat.test_basic_attack_real_routes import watch_numbers,fallback_rows,decoded_number_rows
  f,e,r,s=self.ready()
  notices=watch_numbers(f.r,f.c.npcs.scene,e.actor,f.c.npcs.map_id)
  f.clock.advance(.60001);raw=f.skills.poll_replies();self.assertTrue(raw)
  self.assertTrue(all(e.authorize(p)is None for p in raw))
  before=copy.deepcopy((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers,s.done));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual owned Baoyu Store failed')):self.assertEqual(f.r.accepted(raw),[])
  self.assertEqual((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers,s.done),before);self.assertEqual(f.store.path.read_bytes(),disk)
  self.assertFalse(fallback_rows(notices))
  f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw);packets=f.r.accepted(retry)
  self.assertEqual(len(self.owned_hits(f)),1);hp=f.r.boss['hp'];f.r.accepted(retry);self.assertEqual(f.r.boss['hp'],hp)
  expected=decoded_number_rows(packets)
  self.assertTrue(expected);self.assertEqual(fallback_rows(notices),expected)
 def test_original_body_channel_is_cancelled_by_real_nonpuppet_new_cast(self):
  f,e,r,s=self.ready();f.clock.advance(.1);f.route(14114001,1106);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertIsNone(s.source);self.step(f,.60001);self.assertEqual(self.owned_hits(f),[])
 def test_queued_old_body_packet_is_rejected_after_qisha_substitute_cancels_channel(self):
  f,e,r,s=self.ready(14111200);f.clock.advance(.60001);raw=f.skills.poll_replies();self.assertTrue(raw)
  f.route(14111001,1107);self.assertTrue(e.last_result['accepted'],e.last_result);hp=f.r.boss['hp'];before=f.store.path.read_bytes()
  self.assertNotIn('baoyu',e.state[NAMESPACE]['4']['statuses']);self.assertIsNone(s.source);self.assertIsNone(s.pending)
  state=copy.deepcopy(e.state);rng=f.r.rng.getstate();powers=copy.deepcopy(f.effect.powers)
  self.assertEqual(f.r.accepted(raw),[]);self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(f.store.path.read_bytes(),before)
  self.assertEqual(e.state,state);self.assertEqual(f.r.rng.getstate(),rng);self.assertEqual(f.effect.powers,powers)
  self.step(f);self.assertEqual(self.owned_hits(f),[]);self.assertEqual(len(self.hits(f)),1)
  self.assertEqual(s.done,{1});self.assertEqual(s.poll(),[])
 def test_source_expiry_and_nonce_change_cannot_emit_or_settle_old_owned_packet(self):
  for reason in('expiry','nonce'):
   with self.subTest(reason=reason):
    f,e,r,s=self.ready();f.clock.advance(.60001);raw=f.skills.poll_replies();hp=f.r.boss['hp'];before=f.store.path.read_bytes()
    if reason=='expiry':f.clock.advance(4)
    else:f.c.session_nonce='replacement-session'
    self.assertEqual(f.r.accepted(raw),[]);self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(f.store.path.read_bytes(),before)
    self.assertEqual(owned.poll(e),[]);self.assertIsNone(s.source)
 def test_public_parallel_actual_owned_aoe_hits_only_original_generation_living_targets(self):
  from static.combat import audit_normal_skill_routes as audit
  from native_dungeon_damage import TYPE_WIRES
  p=copy.deepcopy(audit.load_profiles(130)[4])
  for i in(2,3,7,8,49,91,*[v[0]for v in TYPE_WIRES.values()]):p['fight'][i]=0
  fixture=TangmenChannelTests();self.addCleanup(fixture.doCleanups);f,w,e,r,tx,rx=fixture.public(profile=p)
  f.route(owned.ROOT,1108);w.accepted(f.skills.poll_replies());s=getattr(e,owned.ATTR);self.assertEqual(s.done,{1})
  f.f.clock.now+=.1;f.route(14112001,1109);self.assertTrue(e.last_result['accepted'],e.last_result)
  other=next(a for a in w.state['mobs']if a!=f.f.target());node=w.state['mobs'][other];hp=node['hp'];node['generation']+=1;w.entries[node['point_id']]['generation']=node['generation']
  f.f.clock.now+=.50001;w.accepted(f.skills.poll_replies())
  hits=[v for k,v in f.events if k=='career_tangmen_owned_phase_committed']
  self.assertEqual(len(hits),1);self.assertEqual(hits[0]['actual_targets'],[f.f.target()]);self.assertGreater(hits[0]['damage'],0)
  self.assertEqual(w.state['mobs'][other]['hp'],hp);self.assertTrue(all(p['root']!=owned.ROOT for p in e.issued.values()))
 def test_awaiting_new_puppet_ground_does_not_block_actual_existing_owned_channel(self):
  f,e,r,s=self.ready();generation=e.generation;p=f.f.terrain.point
  target_raw=struct.pack('>4i',p[3],round(p[0]+700),round(p[1]),-111)
  body=struct.pack('>IIHB',14110001,14110001,1110,2)+target_raw+struct.pack('>ffQB',0.,0.,0,0)
  raw=struct.pack('>IIQQI',28+len(body),0x172,0,e.actor,0x172)+body
  pre=f.r.preflight(0x172,raw);out=pre if pre is not None else f.r.accepted(f.skills.handle_request(0x172,raw)or[])
  self.assertEqual(out,[]);self.assertTrue(e.last_result['pending_ground']);self.assertEqual(e.generation,generation)
  self.step(f,.60001);self.assertEqual(len(self.owned_hits(f)),1);self.assertEqual(e.generation,generation)
  self.assertTrue(e._career_puppet_requests)
 def test_actual_incoming_wuqu_store_transfers_remaining_channel_without_new_generation(self):
  f,e,r,s=self.ready(14201421);source=s.source;generation=e.generation;hp=f.store.state.powers[0]
  f.r._attack(f.f.terrain.point)
  self.assertEqual(f.store.state.powers[0],hp);lease=e.state[NAMESPACE]['4']['statuses']['baoyu']
  self.assertEqual(lease['mode'],'puppet_only');self.assertTrue(lease['transferred']);self.assertEqual(e.generation,generation)
  injury=e.state['status']['career_effect_leases'][f'{f.r.boss["actor"]}:14103001:internal_injury']
  self.assertEqual((injury['layers'],injury['modifiers']['internal_attack_multiplier']),(2,.9))
  self.assertEqual(e.state['status']['career_controls'][str(f.r.boss['actor'])]['control'],'suppression')
  self.step(f,.60001);self.assertEqual(len(self.owned_hits(f)),1);self.assertEqual(self.owned_hits(f)[0]['source'],'puppet')
  self.assertIs(s.source,source);self.assertEqual(s.done,{1,2})

if __name__=='__main__':unittest.main()
