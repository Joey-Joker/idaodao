"""唐门当前菜单文字：原输入、原结算与隔离 Store 的实际效果。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_tangmen_channels as channels_fixture
from static.skill_semantics import test_career_puppet_runtime as puppet_fixture
from native_entry_runtime import _snapshot
import native_career_phase_bridge as phase
import native_career_self_conditions as conditions

BAOYU=14103001;EXPLODE=14113001;RUYAN=14119001;SUB=14111001

class TangmenCurrentDescriptionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):channels_fixture.TangmenChannelTests.setUpClass()
 def ready(self,group=None,*,miss=False):
  h=channels_fixture.TangmenChannelTests();self.addCleanup(h.doCleanups)
  p=copy.deepcopy(puppet_fixture.RuntimeTests.profiles[4])
  if miss:p['level']=73;p['fight'][37]=1000
  with patch.dict(puppet_fixture.RuntimeTests.profiles,{4:p}):f,e,*_=h.ready(group=group)
  f.effect.powers[9]=(80,f.effect.powers[9][1])
  if miss:f.r.rng.seed(2)
  return h,f,e
 def facts(self,f,e):return conditions.facts(e,_snapshot(f.r,dict(spell=0,flow=0,target=0,observe_only=True)))
 def test_baoyu_each_actual_hit_restores5_including_owned_remaining_phases(self):
  h,f,e=self.ready();f.route(BAOYU,951);h.step(f)
  self.assertEqual(f.effect.powers[9][0],85)
  h.step(f,.60001);self.assertEqual(f.effect.powers[9][0],90)
  self.assertEqual(len(h.hits(f,BAOYU)),2)
 def test_baoyu_miss_has_no_restore_and_actual_hit_clamps_to_maximum(self):
  h,f,e=self.ready(miss=True);f.route(BAOYU,952);h.step(f)
  self.assertEqual(h.hits(f,BAOYU)[0]['damage'],0);self.assertEqual(f.effect.powers[9][0],80)
  h,f,e=self.ready();mx=f.effect.powers[9][1];f.effect.powers[9]=(mx-2,mx)
  f.route(BAOYU,953);h.step(f);self.assertEqual(f.effect.powers[9],(mx,mx))
 def test_baoyu_store_failure_and_replay_do_not_duplicate_restore(self):
  h,f,e=self.ready();f.route(BAOYU,954);raw=f.skills.poll_replies()
  before=copy.deepcopy((e.state,f.effect.powers,f.r.boss,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('唐门命中存储失败')):self.assertEqual(f.r.accepted(raw),[])
  self.assertEqual((e.state,f.effect.powers,f.r.boss,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
  f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw);f.r.accepted(retry)
  self.assertEqual(f.effect.powers[9][0],85);f.r.accepted(retry);self.assertEqual(f.effect.powers[9][0],85)
 def test_explosion_second_empty_actual_area_restores5_only_once(self):
  h,f,e=self.ready();f.route(EXPLODE,955);h.step(f);self.assertEqual(f.effect.powers[9][0],40)
  p=f.r.boss['physical'];f.r.boss['physical']=(p[0]+5000,*p[1:])
  f.clock.advance(.30001);raw=f.skills.poll_replies();f.r.accepted(raw)
  self.assertEqual(f.effect.powers[9][0],45);f.r.accepted(raw);self.assertEqual(f.effect.powers[9][0],45)
 def test_explosion_second_all_miss_restores5_and_successful_hit_does_not(self):
  for miss,expected in((True,45),(False,40)):
   with self.subTest(miss=miss):
    h,f,e=self.ready(miss=miss);f.route(EXPLODE,956);h.step(f);h.step(f,.30001)
    self.assertEqual(f.effect.powers[9][0],expected)
 def test_explosion_superarmor_bonus_consumed_in_both_actual_phases(self):
  for armored,factor in((True,1.44),(False,1)):
   h,f,e=self.ready();f.r.boss['super_armor']=armored;rows=[];original=phase.quote_player
   def capture(p,*a,**kw):rows.append(p.math.damage_factor);return original(p,*a,**kw)
   with patch.object(phase,'quote_player',side_effect=capture):
    f.route(EXPLODE,957);h.step(f);h.step(f,.30001)
   self.assertEqual(rows,[factor,factor])
 def test_explosion_wuqu_second_phase_is_earlier_than_normal(self):
  for group,count in((None,1),(14113100,2)):
   h,f,e=self.ready(group);f.route(EXPLODE,958);h.step(f);h.step(f,.15001)
   self.assertEqual(len(h.hits(f,EXPLODE)),count)
 def test_ruyan_single_bonus_is_consumed_by_actual_damage_quote(self):
  h,f,e=self.ready();rows=[];original=phase.quote_player
  p=f.f.terrain.point;f.r.boss['physical']=(p[0]+100,*p[1:])
  def capture(p,*a,**kw):rows.append(p.math.damage_factor);return original(p,*a,**kw)
  with patch.object(phase,'quote_player',side_effect=capture):
   f.route(RUYAN,959)
   for _ in range(30):h.step(f,.05)
  self.assertEqual(rows,[2.2])
 def test_substitute_wuqu_clears_actual_npc_break_without_restoring_dp(self):
  h,f,e=self.ready(14111100);mx=f.effect.powers[3][1];f.effect.powers[3]=(1,mx);f.r.rng.seed(1)
  f.r._attack(f.f.terrain.point);self.assertTrue(self.facts(f,e)['source_dingli_broken'])
  f.route(SUB,960);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(f.effect.powers[3],(0,mx));self.assertFalse(self.facts(f,e)['source_dingli_broken'])
 def test_substitute_wuqu_store_failure_preserves_break_then_retry_clears(self):
  h,f,e=self.ready(14111100);f.effect.powers[3]=(1,f.effect.powers[3][1]);f.r.rng.seed(1);f.r._attack(f.f.terrain.point)
  before=copy.deepcopy((e.state,f.effect.powers,f.r.cooldowns));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('唐门武曲存储失败')):f.route(SUB,961)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,f.effect.powers,f.r.cooldowns),before)
  self.assertEqual(f.store.path.read_bytes(),disk);self.assertTrue(self.facts(f,e)['source_dingli_broken'])
  f.route(SUB,962);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertFalse(self.facts(f,e)['source_dingli_broken']);self.assertEqual(f.effect.powers[3][0],0)
 def test_substitute_empty_pool_without_source_does_not_mint_dp(self):
  h,f,e=self.ready(14111100);f.effect.powers[3]=(0,f.effect.powers[3][1]);f.route(SUB,963)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(f.effect.powers[3][0],0)
  self.assertNotIn(conditions.KEY,e.state['status'])
 def test_bind_pojun_actual_tick_deals_periodic_damage(self):
  h,f,e=self.ready(14112300);f.route(14112001,964);hp=f.r.boss['hp'][0]
  h.step(f,1.01);self.assertLess(f.r.boss['hp'][0],hp)
  leases=e.state['status']['career_controls'];self.assertEqual(leases[str(f.r.boss['actor'])]['source'],14112001)
 def test_bind_wuqu_natural_and_early_end_knock_down(self):
  for early in(False,True):
   with self.subTest(early=early):
    h,f,e=self.ready(14112100);f.route(14112001,965)
    if early:f.clock.advance(.5);f.route(SUB,966)
    else:h.step(f,5.01)
    self.assertEqual(e.state['status']['career_controls'][str(f.r.boss['actor'])]['control'],'knockdown')
    self.assertAlmostEqual(f.r.boss['next_attack'],f.clock()+2)

class TangmenCurrentPublicTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):channels_fixture.TangmenChannelTests.setUpClass()
 def ready(self,*,low_hit=False,group=None):
  h=channels_fixture.TangmenChannelTests();self.addCleanup(h.doCleanups)
  p=copy.deepcopy(puppet_fixture.RuntimeTests.profiles[4])
  from native_dungeon_damage import TYPE_WIRES
  for index in(7,8,2,3,49,91,*[a for a,d in TYPE_WIRES.values()]):p['fight'][index]=1
  if low_hit:p['level']=24;p['fight'][37]=1000
  if group:
   from native_knack_effects import expand_groups
   p['_knack_deco_groups']=[group];p['deco_ids']=expand_groups([group])
  f,w,e,*_=h.public(profile=p);f.effect.powers[9]=(80,200)
  return h,f,w,e
 def test_ruyan_width_includes327cm_excludes328cm_and_behind(self):
  for x,y,count,factor in((1300,1327,2,1.2),(1300,1328,1,2.2),(900,1000,1,2.2)):
   with self.subTest(x=x,y=y):
    h,f,w,e=self.ready();other=next(a for a in w.state['mobs']if a!=f.f.target())
    n=w.state['mobs'][other];n['physical_position']=(x,y,1000,0);n['wire_position']=(x,y,500,0)
    rows=[];original=phase.quote_player
    def capture(p,*a,**kw):rows.append((p.math.damage_factor,p.facts['primary_area_geometry']));return original(p,*a,**kw)
    with patch.object(phase,'quote_player',side_effect=capture):f.route(RUYAN,970);f.drain(1.5)
    self.assertEqual(len(rows),count);self.assertTrue(all(v==factor for v,g in rows));self.assertTrue(all(g['width']==654 for v,g in rows))
 def test_ruyan_generation_change_excludes_unselected_target(self):
  h,f,w,e=self.ready();f.route(RUYAN,971)
  other=next(a for a in w.state['mobs']if a!=f.f.target());n=w.state['mobs'][other];old=n['hp']
  n['generation']+=1;w.entries[n['point_id']]['generation']=n['generation'];f.drain(1.5)
  self.assertEqual(w.state['mobs'][other]['hp'],old)
  self.assertEqual(len([v for k,v in f.events if k=='world_mob_hit'and v['spell']==RUYAN]),1)
 def test_ruyan_parallel_wuqu_preserves_root_launch_for_each_actual_hit(self):
  for seed,connected in((22,1),(0,2),(2,0)):
   with self.subTest(seed=seed):
    h,f,w,e=self.ready(low_hit=True,group=14119100)
    target=f.f.target();other=next(a for a in w.state['mobs']if a!=target)
    for actor,y in ((target,1000),(other,1200)):
     n=w.state['mobs'][actor];n.update(physical_position=(1300,y,1000,0),wire_position=(1300,y,500,0))
    f.f.clock.now+=6.1;w.accepted(f.skills.poll_replies())
    f.route(RUYAN,975);self.assertTrue(e.last_result['accepted'],e.last_result)
    f.route(14112001,976);self.assertTrue(e.last_result['accepted'],e.last_result)
    w.rng.seed(seed);rows=[];original=phase.quote_player
    def capture(p,*a,**kw):
     plan=original(p,*a,**kw)
     if p.issued['root']==RUYAN:
      self.assertEqual(p.issued['kind'],'dedicated')
      rows.append((p.facts['target'],p.math.damage_factor,plan['damage']))
     return plan
    with patch.object(phase,'quote_player',side_effect=capture):f.drain(.8)
    self.assertEqual([a for a,_,_ in rows[:2]],[target,other])
    self.assertEqual(sum(d>0 for _,_,d in rows[-2:]),connected)
    controls=e.state['status']['career_controls']
    if connected==1:self.assertEqual([(a,m)for a,m,d in rows[-2:]if d>0],[(other,2.2)])
    for actor,_,damage in rows[-2:]:
     if damage>0:self.assertEqual(controls[str(actor)]['control'],'knockup')
     elif actor==target:self.assertEqual(controls[str(actor)]['source'],14112001)
     else:self.assertNotIn(str(actor),controls)
 def test_explosion_second_empty_batch_store_failure_and_retry(self):
  h,f,w,e=self.ready();f.route(EXPLODE,972);w.accepted(f.skills.poll_replies())
  for n in w.state['mobs'].values():
   x,y,z,layer=n['physical_position'];n['physical_position']=(x+5000,y,z,layer);n['wire_position']=(x+5000,y,500,layer)
  f.f.clock.now+=.30001;raw=f.skills.poll_replies();before=copy.deepcopy((w.state,e.state,f.effect.powers,w.rng.getstate()));disk=w.store.path.read_bytes()
  from battle_state_protocol import build_battle_state_sync
  self.assertTrue(any(k=='world_mob_hit' and v['damage']>0 for k,v in f.events))
  with patch.object(w.store,'_commit',side_effect=OSError('爆天星空批存储失败')) as save:
   self.assertEqual(w.accepted(raw),[build_battle_state_sync(e.actor,2)])
   save.assert_called_once()
  self.assertEqual((w.state,e.state,f.effect.powers,w.rng.getstate()),before);self.assertEqual(w.store.path.read_bytes(),disk)
  f.f.clock.now+=.31;retry=f.skills.poll_replies();self.assertEqual(raw,[build_battle_state_sync(e.actor,2),*retry]);w.accepted(retry)
  self.assertEqual(f.effect.powers[9][0],45);w.accepted(retry);self.assertEqual(f.effect.powers[9][0],45)
 def test_bind_qisha_damage_does_not_follow_a_replaced_target(self):
  from native_career_action_owner import prepare_actions
  import native_career_action_owner as actions
  from native_entry_world import snapshot
  for replaced in (False,True):
   with self.subTest(replaced=replaced):
    h,f,w,e=self.ready(group=14112200)
    f.route(14112001,978);self.assertTrue(e.last_result['accepted'],e.last_result)
    f.drain(.6)
    actor=f.f.target();node=w.state['mobs'][actor]
    bind=e.state['career_semantics']['4']['statuses']['bind']
    self.assertEqual((bind['target'],bind['target_generation']),(actor,node['generation']))
    self.assertLess(e.clock(),bind['until'])
    if replaced:
     node['generation']+=1;w.entries[node['point_id']]['generation']=node['generation']
    multiplier=1 if replaced else 1.3
    ctx=snapshot(w,dict(spell=RUYAN,flow=0,target=0,observe_only=True))
    ctx.update(root=RUYAN,now=e.clock(),flow=978,generation=e.generation,ordinal=1,event_id='bind-generation')
    # No target generation on this action: the quote owner resolves it from the live registry.
    action=dict(kind='counter_attack',source_root=RUYAN,target=actor,multiplier=.01)
    with patch.object(actions,'quote_player',wraps=actions.quote_player)as quote:
     proposal=prepare_actions(w,e,[action],e.fresh_state(e.scope),ctx,cooldowns=w.cooldowns)
    self.assertEqual([q['generation']for q in proposal.quotes],[node['generation']])
    quote.assert_called_once()
    self.assertAlmostEqual(quote.call_args.kwargs['career_modifiers'].damage_factor,.01*multiplier)
    with patch.object(phase,'quote_player',wraps=phase.quote_player)as quote:
     f.route(RUYAN,979);self.assertTrue(e.last_result['accepted'],e.last_result)
     f.drain(1)
    target_quotes=[call.args[0]for call in quote.call_args_list if call.args[0].facts['target']==actor]
    self.assertEqual([q.facts['target_generation']for q in target_quotes],[node['generation']])
    self.assertAlmostEqual(target_quotes[0].math.damage_factor,1.2*multiplier)
 def test_bind_pojun_spreads_and_damages_then_cancels_all_bound_targets(self):
  h=channels_fixture.TangmenChannelTests();self.addCleanup(h.doCleanups)
  p=copy.deepcopy(puppet_fixture.RuntimeTests.profiles[4]);p['_knack_deco_groups']=[14112300]
  from native_knack_effects import expand_groups
  p['deco_ids']=expand_groups([14112300])
  from native_dungeon_damage import TYPE_WIRES
  for index in(7,8,2,3,49,91,*[a for a,d in TYPE_WIRES.values()]):p['fight'][index]=1
  f,w,e,*_=h.public(profile=p);f.route(14112001,973);hp={a:n['hp'][0]for a,n in w.state['mobs'].items()}
  f.f.clock.now+=1.01;w.accepted(f.skills.poll_replies())
  self.assertTrue(all(e.controlled(a)for a in hp));self.assertTrue(all(w.state['mobs'][a]['hp'][0]<v for a,v in hp.items()))
  f.route(SUB,974);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertTrue(all(not e.controlled(a)for a in hp))

if __name__=='__main__':unittest.main(verbosity=2)
