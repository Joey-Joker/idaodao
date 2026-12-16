"""Real Roles source + real Dungeon/Entry/Effects + temporary Store only."""
from pathlib import Path
from dataclasses import replace
import copy,struct,sys,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.combat import audit_normal_skill_routes as audit
from native_entry_runtime import _snapshot
from native_roles import Roles
from native_career_target_registry import bind
from native_career_state_patch import apply
import native_career_effects as effects
import native_career_speed_owner as speed

class CareerSpeedTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
 def start(self,career=9,root=20004001,*,movement=False):
  profile=copy.deepcopy(self.profiles[career]);profile['_description_semantics_enabled']=True
  if movement:
   from native_offline_learning import decorate_profile
   profile=decorate_profile(profile)
  f=audit.RouteCase(profile);self.addCleanup(f.close);e=f.skills.entry_skills
  f.c.role=dict(actor_id=e.actor,career=career)
  f.c.roles=Roles(ROOT/'player_speed_candidate.dat',Path(f.f.tmp.name)/'roles.json',f.emit,lambda *a:None,lambda *a:True,lambda *a:[])
  if not movement:
   # Preserve the explicit zero-back fixture for the generic speed composer.
   for index,packet in enumerate(f.c.roles.scene_packets):
    if len(packet)==32 and packet[4:8]==b'\0\0\x0d\xa3' and packet[22]==11:
     base=speed.decode(packet)
     f.c.roles.scene_packets[index]=speed.encode(packet,base['actor'],base['walk'],0)
  c=_snapshot(f.r,dict(spell=root,observe_only=True));c.update(root=root,flow=17,generation=e.generation,now=e.clock(),ordinal=1,event_id='speed-test')
  e.state=e.fresh_state(c['scope']);e.scope=c['scope'];return f,e,c
 def prepare(self,f,e,c,*rows):
  actions=[dict(source_root=c['root'],**a)for a in rows]
  fx=effects.prepare(e,actions,e.state,c,registry=bind(f.r,e,c),cooldowns=f.r.cooldowns)
  p=speed.prepare(f.r,e,fx.state,c,actions=actions);return fx,p
 def commit(self,f,e,fx,p,*,draft=None):
  speed.validate(p);effects.validate(fx,cooldowns=f.r.cooldowns)
  p=speed.bind_store(p,f.store.state if draft is None else draft);f.store._commit(copy.deepcopy(p.expected_store))
  effects.install(fx,cooldowns=f.r.cooldowns,merge_state=True)
  return speed.install_after_store(p,committed_store=f.store.state),p
 def lease(self,**kw):return dict(kind='stat_lease',target='self',tag='test',seconds=3,modifiers={'speed_multiplier':1.5},**kw)
 def test_actual_scene_packet_roundtrip_keeps_four_u16_reason_sync_and_remaps_only_rid(self):
  f,e,c=self.start();raw=next(p for p in f.c.roles.scene_packets if len(p)==32 and p[22]==11)
  row=speed.decode(raw);self.assertEqual(row['walk'],500);self.assertEqual(row['back'],0)
  altered=raw[:21]+bytes([7])+raw[22:27]+struct.pack('>HHB',123,456,9)
  encoded=speed.encode(altered,e.actor,750,0);decoded=speed.decode(encoded)
  self.assertEqual((decoded['reason'],decoded['sync'],decoded['acceleration'],decoded['acceleration_down']),(7,9,123,456))
  self.assertEqual(encoded[20:23],altered[20:23]);self.assertEqual(encoded[27:],altered[27:])
 def test_detached_speed_never_changes_store_lease_or_packet_until_successful_shared_write(self):
  f,e,c=self.start();before=copy.deepcopy((f.store.state,e.state));disk=f.store.path.read_bytes()
  fx,p=self.prepare(f,e,c,self.lease());self.assertEqual((f.store.state,e.state),before);self.assertEqual(f.store.path.read_bytes(),disk)
  self.assertEqual(speed.decode(p.packets[0])['walk'],750);self.assertEqual(speed.decode(p.packets[0])['back'],0)
  with self.assertRaises(ValueError):speed.install_after_store(p,committed_store=f.store.state)
  result,_=self.commit(f,e,fx,p);self.assertEqual(result['effective'],(750,0));self.assertFalse(result['native_physics_speed_verified'])
 def test_shared_hp_resource_and_reward_draft_is_preserved(self):
  f,e,c=self.start();fx,p=self.prepare(f,e,c,self.lease());draft=copy.deepcopy(f.store.state)
  hp=draft.powers[0];draft.powers[0]=(hp[0]-10,hp[1]);draft.wallets['coin']=123456
  result,p=self.commit(f,e,fx,p,draft=draft);self.assertEqual(f.store.state,draft);self.assertTrue(result['packets'])
  with self.assertRaises(ValueError):speed.install_after_store(p,committed_store=f.store.state)
 def test_io_failure_does_not_install_speed_or_leases_and_exact_retry_succeeds(self):
  f,e,c=self.start();fx,p=self.prepare(f,e,c,self.lease());before=copy.deepcopy((e.state,f.store.state));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('speed shared save failed')):
   with self.assertRaises(OSError):self.commit(f,e,fx,p)
  self.assertEqual((e.state,f.store.state),before);self.assertEqual(f.store.path.read_bytes(),disk)
  self.assertEqual(self.commit(f,e,fx,p)[0]['effective'],(750,0))
 def test_expiry_on_same_original_poll_restores_exact_baseline_once(self):
  f,e,c=self.start();fx,p=self.prepare(f,e,c,self.lease());self.commit(f,e,fx,p);f.clock.advance(3.1)
  c['now']=e.clock();expiry=speed.prepare(f.r,e,e.state,c);self.assertEqual(speed.decode(expiry.packets[0])['walk'],500)
  expiry=speed.bind_store(expiry,f.store.state);f.store._commit(copy.deepcopy(expiry.expected_store))
  speed.install_after_store(expiry,committed_store=f.store.state)
  again=speed.prepare(f.r,e,e.state,c);self.assertFalse(again.packets);self.assertEqual(again.effective,(500,0))
 def test_refresh_does_not_multiply_previous_packet_and_other_lease_expiry_recomputes(self):
  f,e,c=self.start();fx,p=self.prepare(f,e,c,self.lease());self.commit(f,e,fx,p)
  c['now']=e.clock();fx,p=self.prepare(f,e,c,self.lease());self.assertEqual(p.effective,(750,0));self.assertFalse(p.packets)
  self.commit(f,e,fx,p)
  fx,p=self.prepare(f,e,c,dict(kind='stat_lease',tag='other',seconds=1,modifiers={'speed_walk_add':100,'speed_back_add':25}))
  self.assertEqual(p.effective,(900,38));self.commit(f,e,fx,p);f.clock.advance(1.1);c['now']=e.clock()
  expiry=speed.prepare(f.r,e,e.state,c);self.assertEqual(expiry.effective,(750,0))
 def test_native260002_owns_original_100_property_without_duplicate_da3(self):
  f,e,c=self.start(12,11151101)
  rows=[dict(kind='buff_lease_request',target='self',buff_id=260002,milliseconds=3000),
        dict(kind='stat_lease',target='self',tag='fengling_sword_flight',seconds=3,
             modifiers={'speed_walk_add':100,'speed_back_add':100},suppress_duplicate_buff260002_property=True)]
  fx,p=self.prepare(f,e,c,*rows);self.assertFalse(p.packets);self.assertEqual(p.effective,(500,0))
  self.assertTrue(any(a.get('suppress_duplicate_buff260002_property')for a in p.applied));self.commit(f,e,fx,p)
  f.clock.advance(1);c['now']=e.clock();p=speed.prepare(f.r,e,e.state,c);self.assertFalse(p.packets)
 def test_suppression_requires_exact_real_native_buff_and_original_values(self):
  f,e,c=self.start(12,11151101)
  a=dict(kind='stat_lease',tag='fengling_sword_flight',seconds=3,modifiers={'speed_walk_add':100,'speed_back_add':100},suppress_duplicate_buff260002_property=True)
  with self.assertRaisesRegex(ValueError,'original native Buff260002'):self.prepare(f,e,c,a)
  a['modifiers']['speed_walk_add']=101
  with self.assertRaisesRegex(ValueError,'exact original'):self.prepare(f,e,c,a)
 def test_baseline_absent_multiple_malformed_and_changed_fail_without_guessing_back(self):
  for mode in('absent','multiple','malformed','changed'):
   f,e,c=self.start();fx,p=self.prepare(f,e,c,self.lease());packets=f.c.roles.scene_packets
   i=next(i for i,p in enumerate(packets)if len(p)==32 and p[22]==11);raw=packets[i]
   if mode=='absent':packets.pop(i)
   elif mode=='multiple':packets.append(raw)
   elif mode=='malformed':packets[i]=raw[:-1]
   else:packets[i]=speed.encode(raw,speed.decode(raw)['actor'],501,0)
   with self.assertRaises(ValueError):speed.validate(p)
 def test_other_targets_explicitly_deferred_without_invented_player_speed(self):
  f,e,c=self.start();fx,p=self.prepare(f,e,c,dict(kind='stat_lease',target=f.r.boss['actor'],seconds=3,modifiers={'speed_multiplier':.5}))
  self.assertFalse(p.packets);self.assertTrue(p.unexecuted_deferred);self.assertFalse(p.unexecuted_deferred[0]['executed'])
 def test_scene_cast_profile_and_pre_store_hp_changes_reject(self):
  for mode in('scene','cast','profile','hp'):
   f,e,c=self.start();fx,p=self.prepare(f,e,c,self.lease())
   if mode=='scene':f.c.npcs.scene='b'*32
   elif mode=='cast':e.generation+=1
   elif mode=='profile':e.profile['level']+=1
   else:
    draft=copy.deepcopy(f.store.state);hp=draft.powers[0];draft.powers[0]=(hp[0]-1,hp[1]);f.store._commit(draft)
   with self.assertRaises(ValueError):speed.validate(p)
 def test_delayed_commit_past_lease_expiry_must_requote(self):
  f,e,c=self.start();fx,p=self.prepare(f,e,c,self.lease());f.clock.advance(3)
  with self.assertRaisesRegex(ValueError,'expired'):speed.validate(p)
 def test_disjoint_fx_install_preserves_foreign_namespace_and_never_resurrects_removed_buff(self):
  f,e,c=self.start();fx,p=self.prepare(f,e,c,self.lease());p=speed.bind_store(p,f.store.state);f.store._commit(copy.deepcopy(p.expected_store))
  effects.install(fx,cooldowns=f.r.cooldowns,merge_state=True)
  e.state['career_semantics']={'other':{'stacks':7}};e.state.setdefault('buffs',{}).setdefault(str(e.actor),{}).pop('171091',None)
  speed.install_after_store(p,committed_store=f.store.state)
  self.assertEqual(e.state['career_semantics'],{'other':{'stacks':7}});self.assertNotIn('171091',e.state['buffs'].get(str(e.actor),{}))
 def test_overflow_negative_or_nonfinite_modifier_is_not_clipped(self):
  for value in(10000,-1,float('nan')):
   f,e,c=self.start()
   with self.assertRaises(ValueError):self.prepare(f,e,c,dict(kind='stat_lease',tag='huge',seconds=3,modifiers={'speed_multiplier':value}))
 def test_gate_off_and_no_speed_lease_do_not_create_speed_authority(self):
  f,e,c=self.start();self.assertIsNone(speed.prepare(f.r,e,e.state,c));e.profile['_description_semantics_enabled']=False
  self.assertIsNone(speed.prepare(f.r,e,e.state,c))
 def test_claims_only_exact_materialized_self_receipt_not_foreign_or_mismatched_speed(self):
  f,e,c=self.start();fx,p=self.prepare(f,e,c,self.lease());a=copy.deepcopy(fx.deferred[0])
  rows=[a,dict(a,target=f.r.boss['actor']),dict(a,until=a['until']+1),dict(a,modifiers={'speed_multiplier':2}),dict(a,kind='movement_speed_request')]
  claimed,remaining=speed.claim_deferred(p,rows);self.assertEqual(len(claimed),1);self.assertEqual(len(remaining),4)
  self.assertTrue(claimed[0]['executed']);self.assertEqual(claimed[0]['lease'],a['lease'])
 def test_speed_install_does_not_retry_successful_disk_commit_when_wall_time_crosses_expiry(self):
  f,e,c=self.start();fx,p=self.prepare(f,e,c,self.lease());p=speed.bind_store(p,f.store.state)
  speed.validate(p);f.store._commit(copy.deepcopy(p.expected_store));f.clock.advance(3.01)
  effects.install(fx,cooldowns=f.r.cooldowns,merge_state=True)
  result=speed.install_after_store(p,committed_store=f.store.state)
  self.assertEqual(result['effective'],(750,0));c['now']=e.clock()
  expiry=speed.prepare(f.r,e,e.state,c);self.assertEqual(expiry.effective,(500,0))
 def test_old_lifecycle_revoke_restores_baseline_without_clearing_attack_or_other_actor_fields(self):
  f,e,c=self.start();fx,p=self.prepare(f,e,c,dict(kind='stat_lease',tag='combined',seconds=3,
       modifiers={'speed_multiplier':1.5,'external_attack_multiplier':1.2}))
  self.commit(f,e,fx,p);revoke=speed.prepare_revoke(f.r,e,c)
  self.assertEqual(revoke.effective,(500,0));self.assertTrue(revoke.packets)
  merged=speed.merge_state(revoke,e.state);lease=next(iter(merged['status']['career_effect_leases'].values()))
  self.assertEqual(lease['modifiers'],{'external_attack_multiplier':1.2})
  self.assertEqual(f.store.state.powers,revoke.expected_store.powers)
 def test_successful_store_alone_cannot_emit_speed_before_exact_effect_lease_install(self):
  f,e,c=self.start();fx,p=self.prepare(f,e,c,self.lease());p=speed.bind_store(p,f.store.state)
  f.store._commit(copy.deepcopy(p.expected_store))
  with self.assertRaisesRegex(ValueError,'lease must install'):speed.install_after_store(p,committed_store=f.store.state)
  self.assertNotIn(speed.KEY,e.state.get('status',{}))
  effects.install(fx,cooldowns=f.r.cooldowns,merge_state=True)
  result=speed.install_after_store(p,committed_store=f.store.state);self.assertEqual(result['effective'],(750,0))
 def speed_packets(self,packets):return [p for p in packets if len(p)==32 and int.from_bytes(p[4:8],'big')==0xda3 and p[22]==11]
 def test_real_wusheng_cast_sends600_then_existing_entry_tick_restores500_once(self):
  f,e,c=self.start(6,11013002);f.route(11013002,995);f.drain()
  self.assertTrue(e.last_result['accepted'],e.last_result)
  packets=self.speed_packets(f.outputs);self.assertEqual([speed.decode(p)['walk']for p in packets],[600])
  self.assertEqual(e.state['status'][speed.KEY]['effective'],(600,0))
  f.clock.advance(10.1);due=e.poll();self.assertEqual([speed.decode(p)['walk']for p in self.speed_packets(due)],[500])
  f.clock.advance(1);self.assertFalse(self.speed_packets(e.poll()))
 def test_original_pursuit_start_stop_updates_speed_and_keeps_scene_back_speed(self):
  from static.movement.test_native_jump_cleanup import frame
  f,e,_=self.start(5,1105013,movement=True)
  scene=next(p for p in f.c.roles.scene_packets if len(p)==32 and p[22]==11)
  self.assertEqual((speed.decode(scene)['walk'],speed.decode(scene)['back']),(500,300))
  for spell,expected in ((1105013,1000),(1105002,500)):
   request=frame(spell,e.actor,spell%100)
   self.assertIsNone(f.r.preflight(0x172,request))
   out=f.r.accepted(f.skills.handle_request(0x172,request))
   self.assertTrue(e.last_result['accepted'],e.last_result)
   self.assertEqual([(speed.decode(p)['walk'],speed.decode(p)['back']) for p in self.speed_packets(out)],
                    [(expected,300)])
   f.clock.advance(1.1)
   self.assertFalse(self.speed_packets(e.poll()))
 def test_real_profile_revoke_restores_cached_actual_base_without_another_store(self):
  f,e,c=self.start(6,11013002);f.route(11013002,996);f.drain()
  before=f.store.path.read_bytes()
  from native_career_lifecycle import revoke
  packets=revoke(e,'real_equipment_profile_change',new_profile=dict(e.profile,level=e.profile['level']+1))
  self.assertEqual([speed.decode(p)['walk']for p in self.speed_packets(packets)],[500])
  self.assertNotIn(speed.KEY,e.state['status']);self.assertEqual(f.store.path.read_bytes(),before)

if __name__=='__main__':unittest.main(verbosity=2)
