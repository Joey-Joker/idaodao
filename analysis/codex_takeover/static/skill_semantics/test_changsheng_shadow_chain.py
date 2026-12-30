"""Actual manual input ->paid shadow swap ->nativeactor ->remaining ownedTicks."""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_changsheng_shadow_owner as shadow_fixture
import native_changsheng_shadow_owner as shadow
import native_changsheng_shadow_chain as chain
import native_changsheng_five_source as manual

class ShadowChainTests(unittest.TestCase):
 setUpClass=classmethod(shadow_fixture.ShadowTests.setUpClass.__func__)
 ready=shadow_fixture.ShadowTests.ready;row=shadow_fixture.ShadowTests.row;ground=shadow_fixture.ShadowTests.ground;step=shadow_fixture.ShadowTests.step;send=shadow_fixture.ShadowTests.send;activate=shadow_fixture.ShadowTests.activate
 def setup_chain(self):
  f,e=self.ready();self.activate(f,e);self.step(f,.60001);original=self.row(e)['physical'];f.f.terrain.point=(original[0]+300,*original[1:]);f.f.terrain.wire_z=500
  f.effect.powers[9]=(0,100);f.route(manual.FIVE if hasattr(manual,'FIVE')else 11150101,2300);self.assertTrue(e.last_result['accepted'],e.last_result);self.step(f,.01);self.step(f,.80001)
  self.assertEqual(f.effect.powers[9][0],5);source=manual.transferable(e,e.scope,f.clock());self.assertIsNotNone(source);cd=copy.deepcopy(f.r.cooldowns)
  return f,e,source,cd
 def transfer(self,f,e,flow=2301):
  f.route(shadow.ROOT,flow);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertIsNone(manual.lease(e,11150101,e.scope,f.clock()));self.assertEqual(e.state[shadow.KEY]['chain']['owner'],'await_return')
  packets=[]
  for _ in range(30):
   out=self.step(f,.05);packets.extend(out);self.send(f,out)
   if e.state[shadow.KEY].get('chain',{}).get('owner')=='shadow':break
  self.assertEqual(e.state[shadow.KEY]['chain']['owner'],'shadow');self.assertEqual(self.row(e)['phase'],'active');return packets
 def test_actual_remaining_four_owned_stages_positive_once_body_budget_consumed_and_fengyi_control_same_store(self):
  import native_career_action_owner as actions
  import native_career_tick_owner as ticks
  original=actions.install_after_store;quotes=[];committed=[];tick_original=ticks.installed
  def tick_spy(p):
   out=tick_original(p);committed.append(p);return out
  def spy(p,**kw):
   result=original(p,**kw);quotes.extend(q for q in result['quotes']if chain.CAP in q['damage_plan']);return result
  f,e,source,cd=self.setup_chain();self.transfer(f,e);self.assertIn(id(source),e._career_manual_transferred);hp=f.r.boss['hp'][0];profile=copy.deepcopy(e.profile);out=[]
  with patch.object(actions,'install_after_store',side_effect=spy),patch.object(ticks,'installed',side_effect=tick_spy):
   for _ in range(20):
    packets=self.step(f,.2);out.extend(packets);self.send(f,packets)
  self.assertEqual([q['damage_plan']['original_numeric_leaf']for q in quotes],[11150103,11150104,11150105,11150106]);self.assertTrue(all(q['damage_plan']['damage']>0 for q in quotes));self.assertLess(f.r.boss['hp'][0],hp);self.assertEqual(len([x for x in e.state['career_semantics']['12']['once']if x.startswith('once:fengyi_gain:11150101:')]),5)
  hit_ticks=[p for p in committed if any(chain.CAP in q['damage_plan']for q in p.action.quotes)];self.assertEqual(len(hit_ticks),4)
  self.assertEqual([dict(p.action.power_changes)[9][0]-p.batch.merge_powers(p.context['powers'])[9][0]for p in hit_ticks],[5]*4)
  self.assertEqual({q['damage_plan']['damage_source_actor']for q in quotes},{self.row(e)['actor']});self.assertEqual(f.r.cooldowns,cd);self.assertEqual(e.profile,profile);self.assertIsNone(manual.lease(e,11150101,e.scope,f.clock()));self.assertEqual(e.state[shadow.KEY]['chain']['owner'],'done');self.assertEqual(self.row(e)['phase'],'missing')
  visuals={int.from_bytes(p[12:16],'big')for p in out if int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[16:24],'big')==self.row(e)['actor']};self.assertEqual(visuals,{11150103,11150104,11150105,11150106});self.assertFalse(any(v.get('root')==11150101 and v.get('generation')==e.generation for v in e.issued.values()))
 def test_handoff_cast_store_io_does_not_transfer_then_retry_single_budget(self):
  f,e,source,cd=self.setup_chain();before=copy.deepcopy(e.state);disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual CS budget handoffStore')):f.route(shadow.ROOT,2310)
  self.assertFalse(e.last_result['accepted']);self.assertNotIn(id(source),getattr(e,'_career_manual_transferred',{}));self.assertIsNotNone(manual.lease(e,11150101,e.scope,f.clock()));self.assertEqual(e.state,before);self.assertEqual(f.store.path.read_bytes(),disk)
  self.transfer(f,e,2311);self.assertIn(id(source),e._career_manual_transferred);self.assertEqual(f.r.cooldowns,cd)
 def test_stage_tick_store_io_preserves_hp_rng_resource_and_unspent_index_then_retry(self):
  f,e,source,cd=self.setup_chain();self.transfer(f,e);due=e.state[shadow.KEY]['chain']['next'];f.clock.advance(due-f.clock()+.00001);before=copy.deepcopy((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual CS ownedstageStore')):out=f.r.accepted(f.skills.poll_replies())
  self.assertEqual((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers),before);self.assertEqual(f.store.path.read_bytes(),disk);self.assertFalse(any(int.from_bytes(p[16:24],'big')==self.row(e)['actor']for p in out if int.from_bytes(p[4:8],'big')==0x15f))
  self.step(f,.01);self.assertEqual(e.state[shadow.KEY]['chain']['next_index'],2);self.assertLess(f.r.boss['hp'][0],before[1]['hp'][0]);self.assertEqual(len([x for x in e.state['career_semantics']['12']['once']if x.startswith('once:fengyi_gain:11150101:')]),2)
 def test_real_third_input_retake_consumes_shadow_budget_and_remaining_requires_real_body_inputs(self):
  f,e,source,cd=self.setup_chain();self.transfer(f,e);self.step(f,.80001);self.assertEqual(e.state[shadow.KEY]['chain']['next_index'],2)
  f.f.terrain.point=tuple(source.cast.before_state[shadow.KEY]['row']['physical']);f.f.terrain.wire_z=500
  f.route(shadow.ROOT,2320);self.assertTrue(e.last_result['accepted'],e.last_result)
  for _ in range(10):self.step(f,.05)
  self.assertEqual(e.state[shadow.KEY]['chain']['owner'],'player');self.assertEqual(self.row(e)['phase'],'missing');hp=f.r.boss['hp'][0]
  self.step(f,.80001);self.assertIsNotNone(manual.lease(e,11150101,e.scope,f.clock()));self.assertEqual(f.r.boss['hp'][0],hp)
  for i,sid in enumerate((11150104,11150105,11150106)):
   f.route(11150101,2321+i);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(e.pending['plan']['stages'][0]['skill'],sid);self.step(f);self.step(f,.80001)
  self.assertIsNone(manual.lease(e,11150101,e.scope,f.clock()));self.assertEqual(f.r.cooldowns,cd);self.assertEqual(len([x for x in e.state['career_semantics']['12']['once']if x.startswith('once:fengyi_gain:11150101:')]),5)
 def test_target_respawn_and_source_nonce_stop_remaining_without_backlog_or_hidden_learning(self):
  for mode in('target','nonce','expiry'):
   with self.subTest(mode=mode):
    f,e,source,cd=self.setup_chain();self.transfer(f,e);hp=f.r.boss['hp'][0]
    if mode=='target':f.r.boss=copy.deepcopy(f.r.boss)
    elif mode=='nonce':f.c.session_nonce='new-nonce'
    else:f.clock.advance(30)
    for _ in range(6):self.step(f,.25)
    self.assertEqual(f.r.boss['hp'][0],hp);self.assertFalse(set((11150103,11150104,11150105,11150106))&set(e.profile['skills']));self.assertEqual(f.r.cooldowns,cd)

 def test_public_real_entity_handoff_keeps_selected_generation_single_target_and_actual_world_store(self):
  import socket
  from static.skill_semantics.test_career_bound_selectors import BoundSelectorTests
  f,w,e=BoundSelectorTests.public(self,12);connection,peer=socket.socketpair();self.addCleanup(connection.close);self.addCleanup(peer.close);f.c.connection=connection;f.effect.powers[9]=(0,100)
  for node in w.state['mobs'].values():
   node['hp']=w.entries[node['point_id']]['hp']=(10000,10000)
   node['original_definition']=copy.deepcopy(node['original_definition']);node['original_definition']['attributes']['nMAX_HP']=10000
  def step(dt=.05):
   out=BoundSelectorTests.public_step(self,f,w,dt)
   for packet in out:shadow.send_owned_response(f.c,connection,packet)
   return out
  f.route(shadow.ROOT,2330);self.assertTrue(e.last_result['accepted'],e.last_result)
  for _ in range(24):step()
  self.assertEqual(self.row(e)['phase'],'active');original=self.row(e)['physical'];f.f.terrain.pos=(original[0]+200,original[1],original[2],original[3]);f.effect.powers[9]=(0,100)
  f.route(11150101,2331);self.assertTrue(e.last_result['accepted'],e.last_result)
  for _ in range(20):step()
  target=f.f.target();before={a:n['hp'][0]for a,n in w.state['mobs'].items()};cd=copy.deepcopy(w.cooldowns);f.route(shadow.ROOT,2332);self.assertTrue(e.last_result['accepted'],e.last_result)
  for _ in range(100):step()
  after={a:n['hp'][0]for a,n in w.state['mobs'].items()};self.assertLess(after[target],before[target]);self.assertTrue(all(after[a]==before[a]for a in after if a!=target));self.assertEqual(w.cooldowns,cd)
  hits=[v for k,v in f.events if k=='world_mob_hit'and v.get('spell')==11150101];self.assertEqual(len(hits),5);self.assertEqual({v['actor']for v in hits},{target});self.assertEqual(self.row(e)['phase'],'missing');self.assertFalse([v for k,v in f.events if k=='career_description_tick_rejected'])
 def test_exact_prepared_cap_rejects_modified_numeric_action_and_spent_body_input(self):
  import native_career_tick_owner as ticks
  f,e,source,cd=self.setup_chain();self.transfer(f,e);f.clock.advance(e.state[shadow.KEY]['chain']['next']-f.clock()+.00001)
  p=ticks.prepare(e);self.assertIsNotNone(p);q=next(q for q in p.action.quotes if chain.CAP in q['damage_plan']);service=getattr(f.c,shadow.ATTR);frame=service.chain_frames[(q['damage_plan'][chain.CAP],q['damage_plan']['shadow_index'])];a=copy.deepcopy(frame['action']);a['multiplier']=2
  with self.assertRaisesRegex(ValueError,'Exact prepared'):chain.coefficient(e,a,p.context,11150101)
  disk=f.store.path.read_bytes();hp=f.r.boss['hp'];f.route(11150101,2340);self.assertIsNot(f.r.casts.get((11150101,2340),{}).get('charged'),True);self.assertEqual(f.store.path.read_bytes(),disk);self.assertEqual(f.r.boss['hp'],hp)

 def test_retake_cast_and_phase_store_io_never_duplicated_body_and_shadow_budget(self):
  f,e,source,cd=self.setup_chain();self.transfer(f,e);self.step(f,.80001);before=copy.deepcopy(e.state);disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual retake CastStore')):f.route(shadow.ROOT,2350)
  self.assertFalse(e.last_result['accepted']);self.assertEqual(e.state,before);self.assertEqual(f.store.path.read_bytes(),disk);self.assertIsNone(manual.lease(e,11150101,e.scope,f.clock()));self.assertEqual(e.state[shadow.KEY]['chain']['owner'],'shadow')
  f.f.terrain.point=tuple(source.cast.before_state[shadow.KEY]['row']['physical']);f.f.terrain.wire_z=500;f.route(shadow.ROOT,2351);self.assertTrue(e.last_result['accepted']);self.assertEqual(e.state[shadow.KEY]['chain']['owner'],'retake_pending');self.step(f,.01);before=copy.deepcopy((e.state,f.r.boss,f.effect.powers));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual retake motion PhaseStore')):self.step(f,.05)
  self.assertEqual((e.state,f.r.boss,f.effect.powers),before);self.assertEqual(f.store.path.read_bytes(),disk);self.assertIsNone(manual.lease(e,11150101,e.scope,f.clock()))
  for _ in range(12):self.step(f,.05)
  self.assertEqual(e.state[shadow.KEY]['chain']['owner'],'player');self.assertEqual(self.row(e)['phase'],'missing');self.step(f,.80001);self.assertIsNotNone(manual.lease(e,11150101,e.scope,f.clock()));self.assertEqual(manual.lease(e,11150101,e.scope,f.clock())[1]['next_index'],2)
 def test_old_committed_attack_frame_is_consumed_without_socket_write_after_actual_retake(self):
  import socket
  f,e,source,cd=self.setup_chain();self.transfer(f,e);out=self.step(f,.80001);packet=next(p for p in out if int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[16:24],'big')==self.row(e)['actor'])
  while True:
   try:f.peer.recv(4096)
   except socket.timeout:break
  f.route(shadow.ROOT,2360);self.assertTrue(e.last_result['accepted']);self.assertEqual(e.state[shadow.KEY]['chain']['owner'],'retake_pending');self.assertTrue(shadow.send_owned_response(f.c,f.c.connection,packet))
  with self.assertRaises(socket.timeout):f.peer.recv(4096)

if __name__=='__main__':unittest.main()
