"""Real original Entry/career Batch,actual socketpair,temp Store,no client."""
from pathlib import Path
import copy,random,socket,struct,sys,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'static/mall')]
from static.combat import audit_normal_skill_routes as audit
from native_entry_runtime import _snapshot
from native_career_mechanic_dispatch import Builder
from native_local_server import wire
from native_career_sister_owner import SisterOwner,NAMESPACE
from emulate_empty_actor import CPU,OUTPUT

class SisterOwnerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
 def start(self):
  p=copy.deepcopy(self.profiles[11]);p['_description_semantics_enabled']=True
  f=audit.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills
  f.c.role=dict(actor_id=e.actor,career=11,model='00000002');f.c.session_nonce='sister-real-fixture'
  tx,rx=socket.socketpair();self.addCleanup(tx.close);self.addCleanup(rx.close);rx.settimeout(.1)
  c=_snapshot(f.r,dict(spell=11141068,observe_only=True));c.update(root=11141068,flow=29,now=f.clock(),generation=e.generation+1,ordinal=0,event_id='summon:29',accepted=True)
  e.state=e.fresh_state(c['scope']);e.scope=c['scope'];s=SisterOwner(f.r,e,tx,c,old_scene_released=True)
  return f,e,s,tx,rx,c
 def proof(self,f,s,c):
  j=s.begin_summon(c);f.f.terrain.results[j.ticket]=dict(scene=s.scope[2],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in j.points]);return s.ground(j)
 def prepare(self,f,e,s,c,ground=None):
  facts=s.augment(c,ground=ground);builder=Builder(e.profile,e.state,facts);builder.add('cast');b=builder.finish()
  return s.prepare_actions(b,facts,b.apply_to_state(e.state),ground=ground),b,facts
 def commit(self,f,s,p):
  s.validate(p);f.store._commit(p.after_store_state);return s.install_after_store(p,committed_store=f.store.state)
 def present(self):
  f,e,s,tx,rx,c=self.start();g=self.proof(f,s,c);p,b,ctx=self.prepare(f,e,s,c,g)
  self.commit(f,s,p);receipt=s.send_packet(tx,p.packets[0]);self.assertEqual(rx.recv(4096),wire(p.packets[0]));self.commit(f,s,s.prepare_transport(receipt))
  return f,e,s,tx,rx,c
 def test_absent_fact_is_actual_scene_bootstrap_and_not_fake_sister_actor(self):
  f,e,s,tx,rx,c=self.start();snap=s.augment(c)['sister'];self.assertFalse(snap['exists']);self.assertNotIn('actor',snap)
  self.assertTrue(snap['pose_fresh']);self.assertFalse(snap['client_physics_observed'])
  with self.assertRaises(ValueError):SisterOwner(f.r,e,tx,c)
 def test_real_template_ground_shared_store_socket_then_ack_presence_and_original_owner_decoder(self):
  f,e,s,tx,rx,c=self.start();g=self.proof(f,s,c);before=copy.deepcopy((f.store.state,e.state));p,b,ctx=self.prepare(f,e,s,c,g)
  self.assertEqual((f.store.state,e.state),before);self.assertFalse(s.augment(c)['sister']['exists'])
  out=self.commit(f,s,p);self.assertFalse(s.augment(c)['sister']['exists'])
  packet=out['packets'][0];cpu=CPU(packet[12:]);self.assertEqual(cpu.run(0x3aee950),(0,len(packet)-12))
  self.assertEqual(cpu.read(OUTPUT+0x15a,4),11113001);self.assertEqual(cpu.read(OUTPUT+0x53d6,8),e.actor)
  r=s.send_packet(tx,packet);self.assertEqual(rx.recv(4096),wire(packet));self.assertFalse(s.augment(c)['sister']['exists'])
  self.commit(f,s,s.prepare_transport(r));snap=s.augment(c)['sister'];self.assertTrue(snap['exists']);self.assertEqual(tuple(snap['position']),g.physical)
  self.assertFalse(snap['client_physics_observed']);self.assertEqual(snap['revision'],2)
 def test_summon_store_failure_no_lease_outbox_or_packets_then_same_proposal_retry(self):
  f,e,s,tx,rx,c=self.start();g=self.proof(f,s,c);p,b,ctx=self.prepare(f,e,s,c,g);before=copy.deepcopy((e.state,f.store.state));disk=f.store.path.read_bytes()
  with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')):
   with self.assertRaises(OSError):self.commit(f,s,p)
  self.assertEqual((e.state,f.store.state),before);self.assertEqual(f.store.path.read_bytes(),disk);self.assertFalse(s.pending_outbox())
  with self.assertRaises(ValueError):s.send_packet(tx,p.packets[0])
  self.commit(f,s,p);self.assertTrue(s.pending_outbox())
 def test_failed_sendall_no_presence_and_successful_sent_ack_io_retry_does_not_resend(self):
  f,e,s,tx,rx,c=self.start();g=self.proof(f,s,c);p,b,ctx=self.prepare(f,e,s,c,g);self.commit(f,s,p)
  tx.shutdown(socket.SHUT_WR)
  with self.assertRaises(OSError):s.send_packet(tx,p.packets[0])
  self.assertFalse(s.augment(c)['sister']['exists'])
  f,e,s,tx,rx,c=self.start();g=self.proof(f,s,c);p,b,ctx=self.prepare(f,e,s,c,g);self.commit(f,s,p)
  r=s.send_packet(tx,p.packets[0]);rx.recv(4096);q=s.prepare_transport(r)
  with patch('native_purchase_store.os.replace',side_effect=OSError('ack save failed')):
   with self.assertRaises(OSError):self.commit(f,s,q)
  self.assertIs(s.send_packet(tx,p.packets[0]),r)
  with self.assertRaises(socket.timeout):rx.recv(1)
  self.commit(f,s,s.prepare_transport(r));self.assertTrue(s.augment(c)['sister']['exists'])
 def test_35second_recall_then_30second_rest_and_leave_transport(self):
  f,e,s,tx,rx,c=self.present();c.update(root=11141006,flow=30,event_id='recall:30',now=f.clock())
  with self.assertRaisesRegex(ValueError,'thirty-five'):self.prepare(f,e,s,c)
  f.clock.advance(35);c['now']=f.clock();p,b,ctx=self.prepare(f,e,s,c);out=self.commit(f,s,p)
  self.assertFalse(s.augment(c)['sister']['exists']);self.assertTrue(s.augment(c)['sister_exit_owner_verified'])
  r=s.send_packet(tx,out['packets'][0]);rx.recv(4096);self.commit(f,s,s.prepare_transport(r))
  c.update(root=11141068,flow=31,event_id='summon:31')
  with self.assertRaisesRegex(ValueError,'rest active'):s.begin_summon(c)
  f.clock.advance(30);c['now']=f.clock();self.assertIsNotNone(s.begin_summon(c))
 def test_actual_hands_toggle_requires_same_sister_in_100cm(self):
  f,e,s,tx,rx,c=self.present();c.update(root=11141007,target=s.ledger()['entity']['actor'],flow=30,event_id='hands:30',now=f.clock())
  p,b,ctx=self.prepare(f,e,s,c);self.commit(f,s,p);self.assertTrue(s.ledger()['hands']);self.assertTrue(p.unexecuted_deferred)
  c.update(flow=31,event_id='hands:31');p,b,ctx=self.prepare(f,e,s,c);self.commit(f,s,p);self.assertFalse(s.ledger()['hands'])
 def test_foreign_scene_new_cast_target_collision_ground_and_stale_store_rejected(self):
  for mode in('scene','new_cast','drift','store'):
   f,e,s,tx,rx,c=self.start();g=self.proof(f,s,c);p,b,ctx=self.prepare(f,e,s,c,g)
   if mode=='scene':f.c.npcs.scene='b'*32
   elif mode=='new_cast':e.generation+=1
   elif mode=='drift':f.f.terrain.point=(f.f.terrain.point[0]+61,*f.f.terrain.point[1:])
   else:f.store._commit(copy.deepcopy(f.store.state))
   with self.assertRaises(ValueError):s.validate(p)
 def test_sister_allocator_reuses_typed2_but_checks_current_service_collision(self):
  f,e,s,tx,rx,c=self.start();rid=s._allocate(1);f.c.npcs.by_actor={rid:{'actor':rid}}
  other=s._allocate(1);self.assertNotEqual(rid,other);self.assertEqual((other>>48)&15,2)
 def test_unknown_c2s_vectors_never_become_invented_forward_or_target_offset(self):
  f,e,s,tx,rx,c=self.start();c.update(target_raw='ff'*16,target_type=2)
  g=self.proof(f,s,c);self.assertEqual(g.physical,tuple((*f.f.terrain.point[:3],f.f.terrain.point[3])))
  self.assertIn('feet fallback',s.augment(c,ground=g)['summon_position_origin'])
 def test_only_post_send_ack_installs_original_presence_buff_and_exit_removes_own_instance(self):
  f,e,s,tx,rx,c=self.present();b=e.state['buffs'][str(e.actor)]['231004']
  self.assertTrue(b['native']);self.assertEqual(b['sister_owner_scope'],s.scope)
  before=copy.deepcopy(e.state);p=s.prepare_remove('reset:own');self.assertEqual(e.state,before)
  self.commit(f,s,p);self.assertNotIn('231004',e.state['buffs'][str(e.actor)])
  self.assertFalse(s.augment(c)['sister']['exists'])
 def test_expired_unconfirmed_spawn_is_removed_not_promoted_to_present(self):
  f,e,s,tx,rx,c=self.start();g=self.proof(f,s,c);p,b,ctx=self.prepare(f,e,s,c,g);self.commit(f,s,p)
  f.clock.advance(5.01);p=s.prepare_expiry('timeout');self.assertIsNotNone(p);self.commit(f,s,p)
  self.assertFalse(s.augment(c)['sister']['exists']);self.assertEqual(s.ledger()['last_exit_reason'],'unconfirmed_spawn_timeout')
  self.assertEqual(int.from_bytes(s.pending_outbox()[0][4:8],'big'),0x597)
 def test_actual_tick_sacrifice_debits_sister_once_heals_owner_once_and_retains180_icd(self):
  f,e,s,tx,rx,c=self.present();draft=copy.deepcopy(f.store.state);maximum=draft.powers[0][1]
  draft.powers[0]=(max(1,maximum//20),maximum);f.store._commit(draft);f.effect.powers[0]=draft.powers[0]
  c.update(root=0,flow=0,generation=e.generation,ordinal=0,event_id='tick-sacrifice',now=f.clock(),powers={**f.effect.powers,**f.store.state.powers})
  facts=s.augment(c);builder=Builder(e.profile,e.state,facts);builder.add('tick');batch=builder.finish()
  self.assertTrue(any(a['kind']=='sacrifice_owned_sister'for a in batch.actions))
  state=batch.apply_to_state(e.state);draft=copy.deepcopy(f.store.state)
  for i,pair in batch.power_changes().items():
   if i in(0,1,4):draft.powers[i]=pair
  p=s.prepare_actions(batch,facts,state,store_draft=draft);old=f.store.state.powers[0]
  with patch('native_purchase_store.os.replace',side_effect=OSError('sacrifice IO failed')):
   with self.assertRaises(OSError):self.commit(f,s,p)
  self.assertEqual(f.store.state.powers[0],old);self.assertTrue(s.augment(c)['sister']['exists'])
  self.commit(f,s,p);self.assertEqual(f.store.state.powers[0],draft.powers[0]);self.assertFalse(s.augment(c)['sister']['exists'])
  self.assertEqual(e.state['career_semantics']['11']['counters']['rebirth_ready_at'],f.clock()+180)
  with self.assertRaises(ValueError):s.install_after_store(p,committed_store=f.store.state)
 def test_foreign_replacement_connection_cannot_mint_successful_sister_receipt(self):
  f,e,s,tx,rx,c=self.start();other_tx,other_rx=socket.socketpair();self.addCleanup(other_tx.close);self.addCleanup(other_rx.close)
  g=self.proof(f,s,c);p,b,ctx=self.prepare(f,e,s,c,g);self.commit(f,s,p)
  with self.assertRaises(ValueError):s.send_packet(other_tx,p.packets[0])
  s.connection=other_tx
  with self.assertRaises(ValueError):s.send_packet(other_tx,p.packets[0])
 def npc_quote(self,f,s):
  from native_dungeon_damage import quote_npc_attack,POLICY,DamageRejected
  from native_career_friendly_damage import bind_incoming
  data=f.r._npc_data();defender=s.defender()
  for sid in f.r.boss['row']['skills']+[62105]:
   if str(sid)not in data['nodes']:continue
   cap=bind_incoming(s,sid,f.r._npc(),defender,dict(scope=s.scope,attacker_generation=id(f.r.boss)))
   try:q=quote_npc_attack(sid,f.r._npc(),defender,policy=POLICY,rng=random.Random(1),catalog_data=data,incoming=True,friendly_actor=cap)
   except DamageRejected:continue
   if not q['non_damaging']and q['incoming_damage']>0:return q
  self.fail('Actual original NPC damaging coefficient unavailable')
 def test_real_original_npc_sister_quote_never_deducts_player_hp_and_area_reduces_before_clamp(self):
  for area in(False,True):
   f,e,s,tx,rx,c=self.present();q=self.npc_quote(f,s);row=s.ledger();before=row['entity']['hp'][0];player=f.store.state.powers[0]
   facts=dict(scope=s.scope,event_id='actual-npc-sister-hit',attacker_generation=id(f.r.boss),is_area_damage=area)
   p=s.prepare_damage(q,facts);amount=min(before,max(1,round(q['incoming_damage']*.2))if area else q['incoming_damage'])
   self.assertEqual(p.state[NAMESPACE]['entity']['hp'][0],before-amount);self.assertEqual(s.ledger()['entity']['hp'][0],before)
   self.commit(f,s,p);self.assertEqual(f.store.state.powers[0],player)
   self.assertIsNone(s.prepare_damage(self.npc_quote(f,s),facts))
 def test_incoming_store_failure_and_attacker_generation_CAS_keep_sister_hp(self):
  f,e,s,tx,rx,c=self.present();q=self.npc_quote(f,s);facts=dict(scope=s.scope,event_id='npc-sister-fail',attacker_generation=id(f.r.boss),is_area_damage=False)
  p=s.prepare_damage(q,facts);before=copy.deepcopy(s.ledger());hp=f.store.state.powers[0]
  with patch('native_purchase_store.os.replace',side_effect=OSError('incoming sister failure')):
   with self.assertRaises(OSError):self.commit(f,s,p)
  self.assertEqual(s.ledger(),before);self.assertEqual(f.store.state.powers[0],hp)
  f.r.boss['hp']=(f.r.boss['hp'][0]-1,f.r.boss['hp'][1])
  with self.assertRaises(ValueError):s.validate(p)
 def test_runtime_original_scene_and_poll_join_store_then_real_transport(self):
  from native_career_sister_runtime import SisterRuntime
  f,e,s,tx,rx,c=self.start();f.c.dungeon=f.r;f.c.npcs.map_id=s.scope[1]
  runtime=SisterRuntime(f.c,tx,f.emit);f.c.sister_runtime=runtime
  runtime.scene_loaded(s.scope[1]);s=runtime.ensure();g=self.proof(f,s,c);p,b,ctx=self.prepare(f,e,s,c,g)
  self.commit(f,s,p);packet=runtime.poll()[0]
  self.assertTrue(runtime.send_owned_response(tx,packet));self.assertEqual(rx.recv(4096),wire(packet))
  self.assertFalse(runtime.augment(c)['sister']['exists']);ack=runtime.prepare_poll();s.validate(ack)
  f.store._commit(ack.after_store_state);runtime.installed(ack,committed_store=f.store.state)
  self.assertTrue(runtime.augment(c)['sister']['exists']);self.assertFalse(runtime.poll());self.assertFalse(runtime.receipts)
 def test_actual_typed_point_preflight_keeps_xy_and_queries_height_without_encoded_z_guess(self):
  f,e,s,tx,rx,c=self.start();x,y,z,layer=f.f.terrain.point
  body=struct.pack('>IIHB4iffQB',11141068,11141068,29,2,layer,int(x+600),int(y+300),0x123456,0.,0.,0,0)
  raw=struct.pack('>II',28+len(body),0x172)+bytes(8)+e.actor.to_bytes(8,'big')+struct.pack('>I',0x172)+body
  self.assertIsNone(f.r.preflight(0x172,raw));self.assertFalse(f.r.casts[(11141068,29)]['charged'])
  job=s.begin_summon(c);self.assertEqual((job.points[-1]['x'],job.points[-1]['y']),(x+600,y+300))
  f.f.terrain.results[job.ticket]=dict(scene=s.scope[2],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in job.points]);g=s.ground(job)
  self.assertEqual(g.physical,(x+600,y+300,1000,layer));self.assertEqual(g.wire,(x+600,y+300,10,layer))
  self.assertIn('encoded_z unused',g.source)
  f.r.casts[(11141068,29)]['request']['target_raw']='00'*16
  with self.assertRaises(ValueError):s.augment(c,ground=g)
 def test_hands_friend_facts_do_not_grant_hostile_target_or_other_skill_permission(self):
  f,e,s,tx,rx,c=self.present();actor=s.ledger()['entity']['actor'];facts=s.friend_target(actor,root=11141007)
  self.assertFalse(facts['target_is_enemy']);self.assertFalse(facts['target_is_player'])
  with self.assertRaises(ValueError):s.friend_target(actor,root=11141037)
  with self.assertRaises(ValueError):s.friend_target(f.r.boss['actor'],root=11141007)

if __name__=='__main__':unittest.main(verbosity=2)
