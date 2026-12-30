"""Production real-C2S finite groups;temporary original Store only."""
import copy,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
import native_changsheng_five_source as chains
import native_career_manual_groups as groups

class ManualGroupsTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def ready(self,career,root,*,summoned=False):
  if career==11:
   from static.skill_semantics.test_career_sister_production import ProductionTests
   ProductionTests.setUpClass();sx=ProductionTests();self.addCleanup(sx.doCleanups);f,e,r,tx,rx=sx.summon()if summoned else sx.ready();f.clock.advance(1 if summoned else .26)
  else:f=fixture.RouteCase(dict(copy.deepcopy(self.profiles[career]),_description_semantics_enabled=True));self.addCleanup(f.close);e=f.skills.entry_skills
  f.r.rng.seed(1);b=f.f.terrain.point
  f.r.boss['physical']=(b[0]+200,*b[1:]);f.r.boss['wire']=(b[0]+200,b[1],f.f.terrain.wire_z,b[3])
  if career==6:
   f.route(11015001,1970);self.assertTrue(e.last_result['accepted'],e.last_result);self.poll(f,1)
  return f,e
 def poll(self,f,seconds=0):f.clock.advance(seconds);return f.r.accepted(f.skills.poll_replies())
 def hits(self,f,root):return[v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==root]
 def settle(self,f,e):
  # Real pending schedule only;never construct an issued phase or accepted15F.
  for _ in range(25):
   for call in f.f.terrain.calls:
    if call['id']not in f.f.terrain.results:f.f.terrain.results[call['id']]=dict(scene=call['scene'],points=[dict(**q,ok=True,physical_z=1000,wire_z=10)for q in call['points']])
   pending=e.pending
   if not pending:break
   self.poll(f,max(0,pending['next_at']-f.clock())+.00001)
  c=chains._rows(e).get(e.last_result.get('spell'))
  if c is not None and f.clock()<c.eligible_at:self.poll(f,c.eligible_at-f.clock()+.00001)
 def test_each_actual_input_owns_exact_original_group_and_first_server_cd(self):
  for (career,root),spec in groups.SPECS.items():
   if career==9:continue # charge consumer independently audited;first3 tested separately
   with self.subTest(career=career,root=root):
    f,e=self.ready(career,root);cd=None
    for i,wanted in enumerate(spec['groups']):
     f.route(root,1980+i);self.assertTrue(e.last_result['accepted'],(e.last_result,f.events[-6:]));self.assertEqual(tuple(s['skill']for s in e.pending['plan']['stages']),wanted)
     if cd is None:cd=f.r.cooldowns[root]
     self.settle(f,e);self.assertEqual(f.r.cooldowns[root],cd)
     c=chains._rows(e)[root];self.assertEqual(c.index,i)
     if i<len(spec['groups'])-1:self.assertIsNotNone(chains.lease(e,root,e.scope,f.clock()),(root,i,f.clock(),c.eligible_at,e.pending))
    from native_career_phase_sources import can_damage
    positive=[sid for group in spec['groups']for sid in group if can_damage(e,e.stage_row(root,sid))]
    # 当前玄武末式保留11118411动作，明确LOCAL借同捕获11118401数值。
    if career==10 and root==11118001:positive.append(11118411)
    self.assertEqual([v['resolved']for v in self.hits(f,root)],positive);self.assertTrue(all(v['damage']>0 for v in self.hits(f,root)))
    hp=f.r.boss['hp'];f.route(root,1990);self.assertIsNot(f.r.casts.get((root,1990),{}).get('charged'),True);self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(f.r.cooldowns[root],cd)
 def test_yihua_first_three_actual_inputs_and_typed_previous_source(self):
  root=20001001;f,e=self.ready(9,root)
  for i in range(3):
   f.route(root,1991+i);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(e.pending['plan']['stages'][0]['skill'],groups.SPECS[(9,root)]['groups'][i][0]);self.settle(f,e)
  c=chains.source_for_next_input(e,root,dict(scope=e.scope),previous_index=2)
  self.assertIs(type(c),chains.Source);self.assertEqual(c.stage,20001401);self.assertEqual([h['resolved']for h in self.hits(f,root)],[20001301,20001401]) # Original first numeric is zero;not an RNG miss.
  f.clock.advance(3.01);self.assertIsNone(chains.source_for_next_input(e,root,dict(scope=e.scope),previous_index=2))

 def test_cl_per_actual_cast_resources_no_second_hit_gain(self):
  for root,gains in ((11112000,(3,3,3,3,3)),(11118001,(2,2,3,3))):
   with self.subTest(root=root):
    f,e=self.ready(10,root);f.effect.powers[9]=(0,100)
    for i,gain in enumerate(gains):
     before=f.effect.powers[9][0];f.route(root,2010+i);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(f.effect.powers[9][0]-before,gain)
     after=f.effect.powers[9][0];self.poll(f);self.assertEqual(f.effect.powers[9][0],after);self.settle(f,e)
 def test_gb_grouped_auto_settlement_owns_input_two_and_never_a_fourth_input(self):
  root=13101001;f,e=self.ready(3,root);f.effect.powers[9]=(0,100)
  f.route(root,2020);self.settle(f,e);self.assertEqual(f.effect.powers[9],(25,100))
  f.route(root,2021);self.assertEqual(len(e.pending['plan']['stages']),2);self.poll(f);self.assertEqual(f.effect.powers[9],(50,100));self.assertIsNone(chains.lease(e,root,e.scope,f.clock()))
  self.poll(f,.80001);self.assertEqual(f.effect.powers[9],(50,100));self.settle(f,e);self.assertIsNotNone(chains.lease(e,root,e.scope,f.clock()))
  f.route(root,2022);self.settle(f,e);self.assertEqual(f.effect.powers[9],(75,100));self.assertEqual([h['resolved']for h in self.hits(f,root)],[13101101,13101201,13101901,13101301])
  rows=list(e.state['status'][groups.LEDGER].values());self.assertEqual([x['count']for x in rows[0]['groups'].values()],[1,2,1]);self.assertIsNone(chains.lease(e,root,e.scope,f.clock()))
 def test_xy_actual_registry_armor_two_owned_phases_once_twenty_and_normal_five(self):
  root=11141026;f,e=self.ready(11,root,summoned=True);f.r.boss['super_armor']=True;f.effect.powers[9]=(0,100);f.effect.powers[10]=(0,100)
  f.route(root,2030);self.assertTrue(e.last_result['accepted'],e.last_result);plan=e.pending['plan'];self.assertEqual([s['skill']for s in plan['stages']],[11141027,11141027]);self.assertTrue(all(s['override']==11142012 for s in plan['stages']));self.assertEqual(f.effect.powers[9],(20,100))
  self.settle(f,e);self.assertEqual([h['resolved']for h in self.hits(f,root)],[11141027,11141027]);self.assertEqual(f.effect.powers[9],(20,100));self.assertIsNone(chains.lease(e,root,e.scope,f.clock()));self.assertTrue(all(s['row']['_current_jingang_local_source']['original_numeric_leaf']==11141027 for s in plan['stages']))
  self.assertNotIn(11142012,e.profile['skills']);self.assertEqual(f.effect.powers[10],(0,100));self.assertTrue(f.c.sister_runtime.service.augment(dict(scope=e.scope))['sister']['exists'])
 def test_first_and_next_actual_cast_store_io_keep_cursor_resources_and_original_cd(self):
  for career,root in ((1,16101001),(3,13101001),(10,11112000),(11,11141026),(13,11160501)):
   with self.subTest(root=root):
    f,e=self.ready(career,root);before=copy.deepcopy((e.state,e.serial,e.generation,f.r.cooldowns,f.effect.powers));disk=f.store.path.read_bytes()
    with patch.object(f.store,'_commit',side_effect=OSError('actual first grouped CastStore')):f.route(root,2040)
    self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,e.serial,e.generation,f.r.cooldowns,f.effect.powers),before);self.assertEqual(f.store.path.read_bytes(),disk)
    f.route(root,2041);self.assertTrue(e.last_result['accepted'],e.last_result);self.settle(f,e);old=chains._rows(e)[root];before=copy.deepcopy((e.state,e.serial,e.generation,f.r.cooldowns,f.effect.powers));disk=f.store.path.read_bytes()
    with patch.object(f.store,'_commit',side_effect=OSError('actual next grouped CastStore')):f.route(root,2042)
    self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,e.serial,e.generation,f.r.cooldowns,f.effect.powers),before);self.assertEqual(f.store.path.read_bytes(),disk);self.assertIs(chains._rows(e)[root],old)
    f.route(root,2043);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(chains._rows(e)[root].index,1)
 def test_previous_default_store_failure_never_unlocks_next_input_and_retry_once(self):
  root=17102001;f,e=self.ready(5,root);f.route(root,2050);raw=f.skills.poll_replies();before=copy.deepcopy((e.state,e.serial,f.r.boss,f.r.rng.getstate(),f.effect.powers));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('actual grouped DEFAULT Store')):self.assertEqual(f.r.accepted(raw),[])
  f.clock.advance(.9);self.assertIsNone(chains.lease(e,root,e.scope,f.clock()));self.assertEqual((e.state,e.serial,f.r.boss,f.r.rng.getstate(),f.effect.powers),before);self.assertEqual(f.store.path.read_bytes(),disk)
  f.r.accepted(raw);self.assertIsNotNone(chains.lease(e,root,e.scope,f.clock()));self.assertEqual(len(self.hits(f,root)),1);hp=f.r.boss['hp'];f.r.accepted(raw);self.assertEqual(f.r.boss['hp'],hp)

 def test_cross_input_completion_skips_original_zero_numeric_but_requires_its_actual_store(self):
  import native_career_sequence_hits as completion
  original=completion.record
  for root,count,positive in ((11112000,5,4),(11118001,4,4)):
   with self.subTest(root=root):
    f,e=self.ready(10,root);seen=[]
    def spy(*a,**k):
     result=original(*a,**k);seen.append((a[1]['skill'],dict(result)));return result
    with patch.object(completion,'record',side_effect=spy):
     for i in range(count):f.route(root,2060+i);self.settle(f,e)
    final=[v for sid,v in seen if v.get('sequence_complete')]
    self.assertTrue(final);self.assertTrue(final[-1]['complete_hit']);self.assertEqual(len(self.hits(f,root)),positive)
    ledger=next(iter(e.state['status'][groups.LEDGER].values()));stages=[p for group in ledger['groups'].values()for p in group['phases'].values()]
    self.assertEqual(len(stages),count);self.assertEqual(sum(p['damaging']for p in stages),positive)
 def test_only_actual_taibai_fifth_settlement_grants_one_sword_and_keeps_empowered_metadata(self):
  import native_career_phase_bridge as bridge
  root=16101001;f,e=self.ready(1,root);f.effect.powers[9]=(0,5)
  f.route(16102001,2070);self.assertTrue(e.last_result['accepted'],e.last_result);self.settle(f,e);f.clock.advance(.81)
  original=bridge.prepare;seen=[]
  def spy(*a,**k):
   p=original(*a,**k)
   if p and p.issued['root']==root:seen.append((p.facts['input_segment'],p.math.damage_factor))
   return p
  with patch.object(bridge,'prepare',side_effect=spy):
   for i in range(5):
    f.route(root,2071+i);self.assertTrue(e.last_result['accepted'],e.last_result);self.settle(f,e);self.assertEqual(f.effect.powers[9][0],1 if i==4 else 0)
  self.assertEqual({n for n,factor in seen},set(range(1,6)));self.assertTrue(all(factor==2 for n,factor in seen),seen)
 def test_each_new_manual_root_one_input_does_not_autoplay_remaining_budget(self):
  for career,root in ((0,18103001),(1,16101001),(3,13101001),(4,14101001),(5,17102001),(6,11012000),(7,12107001),(10,11112000),(10,11118001),(11,11141026),(13,11160501)):
   with self.subTest(root=root):
    f,e=self.ready(career,root);f.route(root,2080);self.settle(f,e);self.poll(f,3.01)
    self.assertEqual([h['resolved']for h in self.hits(f,root)],[groups.SPECS[(career,root)]['groups'][0][0]]);self.assertIsNone(chains.lease(e,root,e.scope,f.clock()))
 def cdrows(self,packets,root):
  from cooldown_protocol import decode_cooldown
  from native_skill_cooldowns import binding
  bid=binding(root)['cd_id']
  return[r for p in packets if int.from_bytes(p[4:8],'big')==0x4269 for r in decode_cooldown(p)[1]if r.type==1 and r.id==bid]
 def test_grouped_cd_wire_zero_only_after_both_actual_defaults_and_full_original_hold(self):
  root=13101001;f,e=self.ready(3,root);f.effect.powers[9]=(0,100);f.route(root,2090);self.settle(f,e);server=copy.deepcopy(f.r.cooldowns)
  self.assertIn(root,e._career_recast_views);out=f.route(root,2091);rows=self.cdrows(out,root);self.assertGreater(rows[-1].left,0);self.assertNotIn(root,e._career_recast_views)
  self.poll(f);out=self.poll(f,.80001);self.assertFalse(any(r.left==0 for r in self.cdrows(out,root)));self.assertIsNone(chains.lease(e,root,e.scope,f.clock()))
  self.assertEqual(f.r.cooldowns,server);out=self.poll(f,.80001);self.assertTrue(any(r.left==0 for r in self.cdrows(out,root)));self.assertIsNotNone(chains.lease(e,root,e.scope,f.clock()))
  out=self.poll(f,1.40001);rows=self.cdrows(out,root);self.assertEqual(len(rows),1);self.assertGreater(rows[0].left,0);self.assertEqual(f.r.cooldowns,server)
 def test_manual_dedicated_gcd_opens_and_restores_with_finite_input_window(self):
  from cooldown_protocol import decode_cooldown
  for career,root,gcd in ((0,18103001,43),(3,13101001,33),(10,11112000,81),(10,11118001,80),(11,11141026,74)):
   with self.subTest(root=root):
    f,e=self.ready(career,root);f.route(root,2095);server=copy.deepcopy(f.r.cooldowns)
    packets=[];writer=f.r.accepted
    def accept(raw):
     result=writer(raw);packets.extend(result);return result
    with patch.object(f.r,'accepted',side_effect=accept):self.settle(f,e)
    rows=[r for p in packets if int.from_bytes(p[4:8],'big')==0x4269 for r in decode_cooldown(p)[1]if r.type==0]
    self.assertEqual([(r.id,r.left,r.total)for r in rows],[(gcd,0,0)])
    ended=self.poll(f,3.01)
    rows=[r for p in ended if int.from_bytes(p[4:8],'big')==0x4269 for r in decode_cooldown(p)[1]if r.type==0]
    self.assertEqual(len(rows),1);self.assertEqual(rows[0].id,gcd);self.assertGreater(rows[0].left,0)
    self.assertEqual(f.r.cooldowns,server)
 def test_new_group_permission_revoked_by_window_nonce_profile_new_cast_and_no_child_learning(self):
  for mode in ('window','nonce','profile','othercast'):
   with self.subTest(mode=mode):
    root=11160501;f,e=self.ready(13,root);f.route(root,2100);self.settle(f,e);self.assertIsNotNone(chains.lease(e,root,e.scope,f.clock()))
    if mode=='window':f.clock.advance(3.1)
    elif mode=='nonce':f.c.session_nonce='different original connection'
    elif mode=='profile':e.update_profile(dict(e.profile,level=e.profile['level']-1));f.c.profile=e.profile
    else:f.route(11160101,2101);self.assertTrue(e.last_result['accepted'],e.last_result)
    self.assertIsNone(chains.lease(e,root,e.scope,f.clock()))
    self.assertTrue(all(sid not in e.profile['skills']for group in groups.SPECS[(13,root)]['groups']for sid in group))

 def test_gb_first_full_force_once_cost_and_multiplier_survive_three_real_input_generations(self):
  import native_career_phase_bridge as bridge
  root=13101001;f,e=self.ready(3,root);f.effect.powers[9]=(100,100);original=bridge.prepare;seen=[]
  def spy(*a,**k):
   p=original(*a,**k)
   if p and p.issued['root']==root:seen.append((p.facts['input_segment'],p.math.damage_factor))
   return p
  with patch.object(bridge,'prepare',side_effect=spy):
   for i in range(3):
    before=f.effect.powers[9][0];f.route(root,2110+i);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(f.effect.powers[9][0],0 if i==0 else before);self.settle(f,e)
  self.assertEqual(f.effect.powers[9],(75,100));self.assertTrue(all(factor==1.5 for n,factor in seen),seen);self.assertEqual({n for n,factor in seen},{1,2,3})
 def test_xy_normal_five_actual_inputs_keep_real_sister_coattack_and_each_impact_resource(self):
  root=11141026;f,e=self.ready(11,root,summoned=True);f.effect.powers[9]=(0,100);f.effect.powers[10]=(0,100)
  for i in range(5):f.route(root,2120+i);self.assertTrue(e.last_result['accepted'],e.last_result);self.settle(f,e)
  self.assertEqual(len(self.hits(f,root)),5);self.assertEqual(f.effect.powers[9],(25,100));self.assertEqual(f.effect.powers[10],(50,100))
 def test_public_real_default_receipt_unlocks_next_input_and_public_store_io_retries(self):
  from static.combat import test_entry_world as public
  public.WorldEntryTests.setUpClass();profile=copy.deepcopy(self.profiles[5]);profile['_description_semantics_enabled']=True
  x=public.WorldEntryTests()
  setup=public.fixture.RuntimeTests.setUp
  def scene_ready(f):setup(f);f.c.npcs.scene='b'*32
  with patch.object(public.fixture.RuntimeTests,'profile',profile),patch.object(public.fixture.RuntimeTests,'setUp',scene_ready):x.setUp()
  self.addCleanup(x.doCleanups);w=x.w;e=x.skills.entry_skills;root=17102001;c=x.c
  x.route(root,2130);self.assertTrue(e.last_result['accepted'],e.last_result);raw=x.skills.poll_replies();before=copy.deepcopy((w.state,e.state,w.rng.getstate()));disk=w.store.path.read_bytes()
  with patch.object(w.store,'_commit',side_effect=OSError('actual public manual DEFAULT Store')):w.accepted(raw)
  self.assertEqual((w.state,e.state,w.rng.getstate()),before);self.assertEqual(w.store.path.read_bytes(),disk);x.f.clock.now+=.9;self.assertIsNone(chains.lease(e,root,e.scope,x.f.clock()))
  w.accepted(raw);self.assertIsNotNone(chains.lease(e,root,e.scope,x.f.clock()));self.assertTrue(any(k=='world_mob_hit'for k,v in x.events))
  other=next(a for a,node in w.state['mobs'].items()if node['alive']);x.f.terrain.pos=(1100,1000,1000,0)
  raw=public.fixture.request(root,2131,other);pre=w.preflight(0x172,raw);self.assertIsNone(pre);w.accepted(x.skills.handle_request(0x172,raw)or[])
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(e.pending['plan']['stages'][0]['skill'],17102201)

 def test_prior_actual_whiff_never_becomes_complete_hit_after_zero_utility_and_final_hit(self):
  import native_career_sequence_hits as completion
  root=11112000;f,e=self.ready(10,root);original=completion.record;seen=[];body=f.f.terrain.point;victim=f.r.boss['physical']
  def spy(*a,**k):
   result=original(*a,**k);seen.append(dict(result));return result
  with patch.object(completion,'record',side_effect=spy):
   for i in range(5):
    f.route(root,2140+i);self.assertTrue(e.last_result['accepted'],e.last_result)
    if i==1:f.r.boss['physical']=(body[0]+9000,*victim[1:])
    self.settle(f,e);f.r.boss['physical']=victim
  finals=[v for v in seen if v.get('sequence_complete')];self.assertTrue(finals);self.assertFalse(finals[-1]['complete_hit']);self.assertEqual(len(self.hits(f,root)),3)

if __name__=='__main__':unittest.main()
