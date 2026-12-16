"""Original typed requests/temporary Store, not fabricated status fixtures."""
import copy,unittest
import struct,json
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as audit
import native_wudu_parasite_owner as parasite

class ParasiteProductionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
 def fixture(self,form=None):
  p=copy.deepcopy(self.profiles[5]);p['_description_semantics_enabled']=True
  if form:
   from native_knack_effects import expand_groups
   from native_career_enhancements import enhance_profile
   p['_knack_deco_groups']=[form];p['deco_ids']=sorted(set(p.get('deco_ids',()))|set(expand_groups([form])));p=enhance_profile(p)
  f=audit.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills
  from static.skill_semantics import test_career_target_motion_bridge as motion
  motion.TargetBridgeTests().facing(f.r)
  x,y,z,layer=f.r.boss['physical'];f.f.terrain.point=(x-100,y,z,layer);f.r.rng.seed(1)
  return f,e
 def implant(self,form=None):
  f,e=self.fixture(form);f.route(parasite.ROOT,960);self.assertTrue(e.last_result['accepted'],e.last_result);f.drain()
  mark=e.state['career_semantics']['5']['statuses']['parasite:'+str(f.r.boss['actor'])]
  self.assertEqual(mark['stacks'],0);self.assertEqual(mark[parasite.META]['target_generation'],id(f.r.boss))
  native=e.state['buffs'][str(f.r.boss['actor'])][str(parasite.BUFF)];self.assertTrue(native['native']);self.assertEqual(native['source'],e.actor)
  return f,e
 def hit(self,f,flow):
  f.clock.advance(.7);f.r.rng.seed(1);hp=f.r.boss['hp'][0];f.route(17100001,flow);f.drain()
  self.assertTrue(f.skills.entry_skills.last_result['accepted'],f.skills.entry_skills.last_result)
  self.assertLess(f.r.boss['hp'][0],hp)
 def test_actual_implant_and_original_hits_have_one_stack_owner_and_original_depth_buff(self):
  f,e=self.implant();target=str(f.r.boss['actor']);self.hit(f,961)
  mark=e.state['career_semantics']['5']['statuses']['parasite:'+target];self.assertGreater(mark['stacks'],0)
  native=e.state['buffs'][target][str(parasite.DEPTH)];self.assertTrue(native['native']);self.assertEqual(native['layers'],mark['stacks'])
  self.assertEqual(native[parasite.META],mark[parasite.META]);self.assertEqual(mark['until'],115)
 def test_actual_shenyi_consumes_only_own_mark_and_quotes_original_child_numeric(self):
  f,e=self.implant();self.hit(f,961);f.clock.advance(.7);target=str(f.r.boss['actor']);hp=f.r.boss['hp'][0];before=f.effect.powers[9]
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:f.route(parasite.ACTIVATE,962);self.assertEqual(saves.call_count,1)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertLess(f.r.boss['hp'][0],hp)
  self.assertNotIn('parasite:'+target,e.state['career_semantics']['5']['statuses']);self.assertNotIn(str(parasite.BUFF),e.state['buffs'][target]);self.assertNotIn(str(parasite.DEPTH),e.state['buffs'][target])
  self.assertEqual(f.effect.powers[9],before) # No20percent Tracking credit for a parasite.
 def test_actual_detonation_store_failure_preserves_layers_native_hp_rng_and_retry(self):
  f,e=self.implant();self.hit(f,961);f.clock.advance(.7);before=copy.deepcopy((f.store.state,e.state,f.r.boss,f.effect.powers));rng=f.r.rng.getstate()
  with patch.object(f.store,'_commit',side_effect=OSError('actual parasite detonation')):f.route(parasite.ACTIVATE,962)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((f.store.state,e.state,f.r.boss,f.effect.powers),before);self.assertEqual(f.r.rng.getstate(),rng)
  f.route(parasite.ACTIVATE,962);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertLess(f.r.boss['hp'][0],before[2]['hp'][0])
 def test_expired_or_replaced_target_mark_never_detonates_old_spawn(self):
  for case in('expired','spawn'):
   with self.subTest(case=case):
    f,e=self.implant()
    if case=='expired':f.clock.advance(15.01)
    else:f.r.boss=copy.deepcopy(f.r.boss);f.clock.advance(.7)
    hp=f.r.boss['hp'];power=f.effect.powers[9];f.route(parasite.ACTIVATE,962);f.drain()
    self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(f.effect.powers[9],power)
 def public(self,count,*,low_accuracy=False):
  from static.combat import test_entry_world as public
  from native_knack_effects import expand_groups
  from native_career_enhancements import enhance_profile
  from native_dungeon_damage import TYPE_WIRES
  public.WorldEntryTests.setUpClass();p=copy.deepcopy(self.profiles[5]);p['_description_semantics_enabled']=True
  p['_knack_deco_groups']=[17110301];p['deco_ids']=sorted(set(p.get('deco_ids',()))|set(expand_groups([17110301])))
  # Explicit test arrangement: original template112HP; harmless low-offense
  # owned character and4 catalog spawn points,not invented hit/target facts.
  for i in(2,3,7,8):p['fight'][i]=5
  if low_accuracy:p['level']=61;p['fight'][37]=0 # Genuine original formula miss;meets actual61Knack gate.
  for i,_ in TYPE_WIRES.values():p['fight'][i]=0
  p=enhance_profile(p);original=public.fixture.Catalog.__init__
  def catalog_init(c):
   original(c);seed=c.data['points'][0];c.data['points']=[dict(seed,point_id=i,x=1200+(i-1)*100)for i in range(1,count+1)]
  f=public.WorldEntryTests()
  with patch.object(public.fixture.RuntimeTests,'profile',p),patch.object(public.fixture.Catalog,'__init__',catalog_init):f.setUp()
  self.addCleanup(f.doCleanups);f.r=f.w;f.clock=f.f.clock;f.store=f.w.store;e=f.skills.entry_skills
  f.c.npcs.scene='a'*32;f.w.scene_loaded(10011);f.w.poll_replies();f.f.terrain.complete();f.w.poll_replies()
  from static.skill_semantics import test_career_target_motion_bridge as motion
  motion.TargetBridgeTests().facing(f.w);f.w.rng.seed(1)
  self.assertEqual(len(f.w.visible),count);f.route(parasite.ROOT,970);self.assertTrue(e.last_result['accepted'],e.last_result);f.drain(.1)
  return f,e
 def test_pojun_true_four_public_hits_requote_same_rng_boost_and_one_final_full_sync(self):
  for count in(3,4):
   with self.subTest(count=count):
    f,e=self.public(count);maximum=f.effect.powers[9][1];f.effect.powers[9]=(1,maximum);f.clock.now+=.7
    before=copy.deepcopy(f.w.state);rng=f.w.rng.getstate()
    with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:packets=f.route(parasite.ACTIVATE,971);self.assertEqual(saves.call_count,1)
    self.assertTrue(e.last_result['accepted'],e.last_result)
    self.assertTrue(all(f.w.state['mobs'][actor]['hp'][0]<node['hp'][0]for actor,node in before['mobs'].items()))
    self.assertEqual(f.effect.powers[9][0],maximum if count==4 else min(maximum,1+maximum//5)) # Existing Tracking only for3.
    actual=[]
    for packet in packets:
     if len(packet)<28 or int.from_bytes(packet[4:8],'big')!=0xda3 or int.from_bytes(packet[12:20],'big')!=e.actor or packet[22]!=26:continue
     mask=int.from_bytes(packet[23:27],'big');offset=28
     for i in range(15):
      if mask&(1<<i):
       pair=struct.unpack_from('>ii',packet,offset);offset+=8
       if i==9:actual.append(pair)
    self.assertEqual(actual,[(f.effect.powers[9][0],maximum)])
    self.assertNotIn(9,f.store.state.powers) # Existing Custom0 is deliberately scene-only,not a forged save field.
    saved=json.loads(f.store.path.read_text(encoding='utf8'));self.assertNotIn('9',saved['powers'])
    reloaded=type(f.store)(f.store.path,e.actor,f.store.policies);self.assertEqual(reloaded.state.powers,f.store.state.powers)
 def test_pojun_four_hit_store_failure_keeps_mark_all_real_hp_resource_rng_and_retry(self):
  f,e=self.public(4);maximum=f.effect.powers[9][1];f.effect.powers[9]=(1,maximum);f.clock.now+=.7
  before=copy.deepcopy((f.w.state,f.store.state,e.state,f.effect.powers));rng=f.w.rng.getstate()
  with patch.object(f.store,'_commit',side_effect=OSError('four-hit detonation')):f.route(parasite.ACTIVATE,971)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((f.w.state,f.store.state,e.state,f.effect.powers),before);self.assertEqual(f.w.rng.getstate(),rng)
  f.route(parasite.ACTIVATE,971);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(f.effect.powers[9],(maximum,maximum))
 def test_real_ten_hits_cap_and_qisha_tenth_detonation_has_one_extra_original_base(self):
  for form in(None,17110201):
   with self.subTest(form=form):
    f,e=self.implant(form);target=str(f.r.boss['actor'])
    for flow in range(961,972):
     f.clock.advance(.001);f.route(17100001,flow);f.drain()
     self.assertTrue(e.last_result['accepted'],e.last_result)
    mark=e.state['career_semantics']['5']['statuses']['parasite:'+target];self.assertEqual(mark['stacks'],10)
    self.assertEqual(e.state['buffs'][target][str(parasite.DEPTH)]['layers'],10)
    before=f.r.boss['hp'][0];f.clock.advance(.7)
    from native_career_action_owner import prepare_actions as original
    quotes=[]
    def capture(*args,**kw):
     result=original(*args,**kw);quotes.extend(result.quotes);return result
    with patch('native_career_action_owner.prepare_actions',side_effect=capture):f.route(parasite.ACTIVATE,972)
    self.assertTrue(e.last_result['accepted'],e.last_result);self.assertLess(f.r.boss['hp'][0],before)
    actual=[q for q in quotes if q['damage_plan'].get('coefficient_policy','').startswith(parasite.POLICY)]
    self.assertEqual(len(actual),2 if form else 1);self.assertTrue(all(q['damage_plan']['trigger_recursive']is False for q in actual))
    self.assertNotIn('parasite:'+target,e.state['career_semantics']['5']['statuses'])
 def test_actual_primary_kill_removes_owned_parasite_buffs_without_resource_refund(self):
  f,e=self.implant();target=str(f.r.boss['actor']);draft=copy.deepcopy(f.store.state)
  f.r.boss['hp']=(1,f.r.boss['hp'][1]);draft.travel['instance']['hp'][target]=list(f.r.boss['hp']);f.store._commit(draft)
  before=f.effect.powers[9];self.hit(f,961)
  self.assertEqual(f.r.boss['hp'][0],0);self.assertNotIn('parasite:'+target,e.state['career_semantics']['5']['statuses'])
  self.assertNotIn(str(parasite.BUFF),e.state['buffs'].get(target,{}));self.assertEqual(f.effect.powers[9],before)
 def test_actual_explosion_killing_one_of_four_still_counts_that_real_hit(self):
  f,e=self.public(4);maximum=f.effect.powers[9][1];f.effect.powers[9]=(1,maximum);f.clock.now+=.7
  # Standard current-HP boundary arrangement. Original registered template/
  # max112 remain;the actual explosion killing this1HP target is a true hit.
  target=f.f.target();node=f.w.state['mobs'][target];pair=(1,node['hp'][1]);node['hp']=pair;f.w.entries[node['point_id']]['hp']=pair
  from native_career_action_owner import prepare_actions as original
  captured=[]
  def trace(*a,**kw):
   result=original(*a,**kw);captured.append(result);return result
  with patch('native_career_action_owner.prepare_actions',side_effect=trace):packets=f.route(parasite.ACTIVATE,971)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertFalse(f.w.state['mobs'][target]['alive'])
  self.assertEqual(len(parasite._actual_hits(captured[0])),4)
  self.assertEqual(f.effect.powers[9],(maximum,maximum))
 def test_four_true_candidates_with_original_seeded_miss_do_not_grant_three_hit_bonus(self):
  f,e=self.public(4,low_accuracy=True);maximum=f.effect.powers[9][1];f.effect.powers[9]=(1,maximum);f.clock.now+=.7;f.w.rng.seed(22)
  from native_career_action_owner import prepare_actions as original
  captured=[]
  def trace(*args,**kw):
   result=original(*args,**kw);captured.append(result);return result
  with patch('native_career_action_owner.prepare_actions',side_effect=trace):f.route(parasite.ACTIVATE,971)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(len(parasite._actual_hits(captured[0])),3)
  actual=[q for q in captured[0].quotes if q['damage_plan'].get('coefficient_policy','').startswith(parasite.POLICY)]
  self.assertEqual(len(actual),4);self.assertEqual(sum(any(h['hit']for h in q['damage_plan']['hits'])for q in actual),3)
  self.assertTrue(any(not h['hit']and h['hit_chance']<1 for q in actual for h in q['damage_plan']['hits']))
  self.assertEqual(f.effect.powers[9],(1+maximum//5,maximum))
 def test_actual_cd_ready_reimplant_replaces_only_old_owned_cached_instances_and_io_keeps_them(self):
  f,e=self.implant();self.hit(f,961);target=str(f.r.boss['actor']);old=copy.deepcopy(e.state['buffs'][target])
  # Real current55sec cooldown exceeds the15sec lease. No intervening poll:
  # expired native cache rows still exist when the next real request arrives.
  deadline=f.r.cooldowns[f.r._cd_key(parasite.ROOT)];f.clock.advance(deadline-f.clock()+.01)
  self.assertIn(str(parasite.DEPTH),e.state['buffs'][target]);before=copy.deepcopy((e.state,f.store.state,f.effect.powers))
  with patch.object(f.store,'_commit',side_effect=OSError('same owner replacement')):f.route(parasite.ROOT,980)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.store.state,f.effect.powers),before)
  packets=f.route(parasite.ROOT,980);self.assertTrue(e.last_result['accepted'],e.last_result)
  new=e.state['buffs'][target][str(parasite.BUFF)];self.assertNotEqual(new['serial'],old[str(parasite.BUFF)]['serial'])
  self.assertNotIn(str(parasite.DEPTH),e.state['buffs'][target])
  from native_buff_protocol import build_buff_remove
  for bid in(parasite.BUFF,parasite.DEPTH):self.assertIn(build_buff_remove(int(target),bid,old[str(bid)]['serial']),packets)
 def test_actual_profile_change_cleans_owned_display_and_new_legal_cast_succeeds(self):
  f,e=self.implant();self.hit(f,961);target=str(f.r.boss['actor']);old=copy.deepcopy(e.state['buffs'][target])
  from native_knack_effects import expand_groups
  from native_career_enhancements import enhance_profile
  p=copy.deepcopy(self.profiles[5]);p['_description_semantics_enabled']=True;p['_knack_deco_groups']=[17110101]
  p['deco_ids']=sorted(set(p.get('deco_ids',()))|set(expand_groups([17110101])));p=enhance_profile(p)
  f.skills.update_profile(p);f.c.profile=p
  self.assertFalse(e.state['buffs'].get(target));self.assertNotIn('parasite:'+target,e.state['career_semantics']['5']['statuses'])
  from native_buff_protocol import build_buff_remove
  for bid in(parasite.BUFF,parasite.DEPTH):self.assertIn(build_buff_remove(int(target),bid,old[str(bid)]['serial']),e._career_cleanup)
  f.clock.advance(f.r.cooldowns[f.r._cd_key(parasite.ROOT)]-f.clock()+.01)
  f.route(parasite.ROOT,980);self.assertTrue(e.last_result['accepted'],e.last_result)
  mark=e.state['career_semantics']['5']['statuses']['parasite:'+target];self.assertEqual(mark['stacks'],0)
  self.assertEqual(mark[parasite.META]['profile'],parasite.profile_fingerprint(p))
 def test_replaced_target_spawn_reimplant_replaces_only_this_helpers_old_instance(self):
  f,e=self.implant();self.hit(f,961);target=str(f.r.boss['actor']);old=copy.deepcopy(e.state['buffs'][target])
  f.r.boss=copy.deepcopy(f.r.boss);f.clock.advance(f.r.cooldowns[f.r._cd_key(parasite.ROOT)]-f.clock()+.01)
  packets=f.route(parasite.ROOT,980);self.assertTrue(e.last_result['accepted'],e.last_result)
  mark=e.state['career_semantics']['5']['statuses']['parasite:'+target];self.assertEqual(mark[parasite.META]['target_generation'],id(f.r.boss))
  self.assertNotIn(str(parasite.DEPTH),e.state['buffs'][target])
  from native_buff_protocol import build_buff_remove
  self.assertIn(build_buff_remove(int(target),parasite.BUFF,old[str(parasite.BUFF)]['serial']),packets)
 def test_foreign_or_untagged_old_buff_is_never_deleted_as_helper_replacement(self):
  for invalid in('foreign','untagged','scope','serial'):
   with self.subTest(invalid=invalid):
    f,e=self.implant();target=str(f.r.boss['actor']);buff=e.state['buffs'][target][str(parasite.BUFF)]
    if invalid=='foreign':buff['source']+=1
    elif invalid=='untagged':buff.pop('career_effect_policy')
    elif invalid=='scope':buff['career_effect_scope']=(e.actor,123,'f'*32,0)
    else:buff['serial']=e.serial+1
    f.clock.advance(f.r.cooldowns[f.r._cd_key(parasite.ROOT)]-f.clock()+.01);before=copy.deepcopy((e.state,f.store.state))
    f.route(parasite.ROOT,980);self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.store.state),before)

if __name__=='__main__':unittest.main(verbosity=2)
