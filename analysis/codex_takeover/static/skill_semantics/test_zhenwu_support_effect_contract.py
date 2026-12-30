"""道生破军实际饮血/受击与动愈冷却、选择性清除；使用临时Store。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_zhenwu_passive_contract as passive
from static.skill_semantics import test_career_counter_production as counter_fixture
import native_career_incoming as incoming


class SupportEffectContractTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  passive.ZhenwuPassiveContractTests.setUpClass()
  cls.profile=passive.ZhenwuPassiveContractTests.profile
 ready=passive.ZhenwuPassiveContractTests.ready
 settle=passive.ZhenwuPassiveContractTests.settle
 hit=passive.ZhenwuPassiveContractTests.hit
 def drink(self,group=18105300,*,above=False):
  f,r,e=self.ready(group);r.rng.seed(3)
  r.boss['hp']=(r.boss['hp'][1]//5+int(above),r.boss['hp'][1])
  s=copy.deepcopy(f.store.state);s.travel['instance']['hp'][str(r.boss['actor'])]=list(r.boss['hp']);f.store._commit(s)
  f.effect.powers[3]=(0,f.effect.powers[3][1])
  return f,r,e
 def attack(self,f,r):
  quoted=[];original=incoming.Controller.attach_npc_quote;r.rng.seed(1)
  def observe(controller,plan):
   quoted.append(copy.deepcopy(plan));return original(controller,plan)
  with patch.object(incoming.Controller,'attach_npc_quote',observe):result=r._attack(tuple(f.f.terrain.point))
  self.assertTrue(result);self.assertEqual(len(quoted),1)
  return quoted[0]
 def test_actual_pojun_drinking_keeps_empty_pool_and_blocks_for_twenty_seconds(self):
  for offset,active in ((0,True),(19.999,True),(20,False)):
   with self.subTest(offset=offset):
    f,r,e=self.drink();q=self.hit(f,r,e,18105001,101)
    self.assertTrue(q['career_drinking']['base_threshold_selected']);self.assertGreater(q['damage'],0)
    # This fixture empties the pool without producing an incoming break receipt.
    self.assertEqual(f.effect.powers[3],(0,f.effect.powers[3][1]))
    lease=e.state['career_semantics']['0']['statuses']['daosheng_pojun_block']
    self.assertAlmostEqual(lease['until']-q['quoted_at'],20)
    f.clock.advance(q['quoted_at']+offset-f.clock())
    attack=self.attack(f,r)
    self.assertTrue(any(h['hit']for h in attack['hits']))
    for h in attack['hits']:
     self.assertEqual(h['block_chance']==1,active)
     if active and h['hit']:self.assertTrue(h['blocked'])
 def test_above_threshold_or_other_form_does_not_grant_pojun_block(self):
  for group,above in ((18105300,True),(None,False),(18105100,False)):
   with self.subTest(group=group,above=above):
    f,r,e=self.drink(group,above=above);q=self.hit(f,r,e,18105001,101)
    self.assertNotIn('daosheng_pojun_block',e.state['career_semantics']['0']['statuses'])
    self.assertEqual(f.effect.powers[3][0],0)
    attack=self.attack(f,r);self.assertTrue(all(h['block_chance']<1 for h in attack['hits']))
 def test_shouzhong_reduces_original_shangshan_cooldown_once_and_clamps_to_now(self):
  for elapsed in (1,20):
   with self.subTest(elapsed=elapsed):
    f,r,e=self.ready();f.route(18110001,101);self.assertTrue(e.last_result['accepted'])
    key=r._cd_key(18110001);old=r.cooldowns[key];f.clock.advance(elapsed)
    from cooldown_protocol import CooldownRow,decode_cooldown
    reply=f.route(18109501,102);self.assertTrue(e.last_result['accepted'],e.last_result)
    updates=[row for packet in reply if int.from_bytes(packet[4:8],'big')==0x4269 for row in decode_cooldown(packet)[1]]
    left=max(0,23000-elapsed*1000-7000)
    self.assertIn(CooldownRow(0,5,left,23000 if left else 0),updates)
    expected=max(f.clock(),old-7);self.assertEqual(r.cooldowns[key],expected)
    if elapsed==1:
     f.clock.advance(3);f.route(18109501,103);self.assertTrue(e.last_result['accepted'],e.last_result)
     self.assertEqual(r.cooldowns[key],expected)
    ready=max(expected,f.clock()+.5)
    from skill_support import build_cast_failure
    f.clock.advance(ready-f.clock()-.001)
    self.assertIn(build_cast_failure(18110001,104),f.route(18110001,104))
    f.clock.advance(ready-f.clock());f.route(18110001,105)
    self.assertTrue(r.casts[(18110001,105)]['charged'])
 def test_shouzhong_preserves_unrelated_suppression_and_airborne(self):
  for control in ('suppression','knockup'):
   with self.subTest(control=control):
    f,r,e=self.ready();f.route(18110001,101);f.clock.advance(1)
    current=dict(control=control,source=16105001,scope=e.scope,until=f.clock()+5,generation=e.generation)
    e.state['status'].setdefault('career_controls',{})[str(e.actor)]=copy.deepcopy(current)
    e.state['status'].update(control_actor=e.actor,control_until=f.clock()+5)
    f.route(18109501,102);self.assertTrue(e.last_result['accepted'],e.last_result)
    self.assertEqual(e.state['status']['career_controls'][str(e.actor)],current)
    self.assertTrue(e.controlled(e.actor))
 def test_shouzhong_consumes_only_same_scope_original_rumeng_bind_record(self):
  for source,control,scope_matches,removed in ((20011001,'bind',True,True),(20011001,'suppression',True,False),
                                             (16105001,'bind',True,False),(20011001,'bind',False,False)):
   with self.subTest(source=source,control=control,scope_matches=scope_matches):
    f,r,e=self.ready();f.route(18110001,101);f.clock.advance(1)
    # 此处只验证已存在的来源记录消费者，当前NPC未生产玩家入梦引。
    scope=e.scope if scope_matches else(*e.scope[:3],'other-instance')
    row=dict(source=source,control=control,scope=scope,until=f.clock()+5,generation=e.generation)
    e.state['status'].setdefault('career_controls',{})[str(e.actor)]=row
    f.route(18109501,102);self.assertTrue(e.last_result['accepted'],e.last_result)
    self.assertEqual(str(e.actor)not in e.state['status']['career_controls'],removed)
 def test_pojun_drinking_does_not_clear_unrelated_control(self):
  f,r,e=self.drink();f.route(18110001,100);f.clock.advance(1)
  row=dict(source=16105001,control='suppression',scope=e.scope,until=f.clock()+5,generation=e.generation)
  e.state['status'].setdefault('career_controls',{})[str(e.actor)]=copy.deepcopy(row)
  e.state['status'].update(control_actor=e.actor,control_until=f.clock()+5)
  self.hit(f,r,e,18105001,101)
  self.assertEqual(f.effect.powers[3][0],0)
  self.assertEqual(e.state['status']['career_controls'][str(e.actor)],row)
  self.assertTrue(e.controlled(e.actor))
 def test_shangshan_actual_incoming_restores_dingli_without_clearing_unrelated_control(self):
  counter_fixture.CounterProductionTests.setUpClass()
  for control in ('suppression','knockup'):
   with self.subTest(control=control):
    case=counter_fixture.CounterProductionTests();self.addCleanup(case.doCleanups);f,e,root=case.guard(0)
    # 当前NPC没有此类玩家控制生产方；账本夹具仅用于验证真实受击不会多清状态。
    row=dict(control=control,source=16105001,scope=e.scope,until=f.clock()+5,generation=e.generation)
    e.state['status'].setdefault('career_controls',{})[str(e.actor)]=copy.deepcopy(row)
    e.state['status'].update(control_actor=e.actor,control_until=f.clock()+5)
    maximum=f.effect.powers[3][1];f.effect.powers[3]=(0,maximum)
    f.r._attack(f.f.terrain.point)
    self.assertEqual(f.effect.powers[3],(maximum//2,maximum))
    self.assertEqual(e.state['status']['career_controls'][str(e.actor)],row)
    self.assertTrue(e.controlled(e.actor))
 def test_shangshan_actual_pursuit_fills_dingli_without_clearing_unrelated_control(self):
  counter_fixture.CounterProductionTests.setUpClass()
  for control in ('suppression','knockup'):
   with self.subTest(control=control):
    case=counter_fixture.CounterProductionTests();self.addCleanup(case.doCleanups);f,e,root=case.guard(0)
    f.r._attack(f.f.terrain.point)
    row=dict(control=control,source=16105001,scope=e.scope,until=f.clock()+5,generation=e.generation)
    e.state['status'].setdefault('career_controls',{})[str(e.actor)]=copy.deepcopy(row)
    e.state['status'].update(control_actor=e.actor,control_until=f.clock()+5)
    maximum=f.effect.powers[3][1];f.effect.powers[3]=(0,maximum)
    f.clock.advance(.5);f.route(root,851);self.assertTrue(e.last_result['accepted'],e.last_result)
    self.assertEqual(f.effect.powers[3],(maximum,maximum))
    self.assertEqual(e.state['status']['career_controls'][str(e.actor)],row)
    self.assertTrue(e.controlled(e.actor))


class ZhenwuBreakOwnershipTests(unittest.TestCase):
 def test_shouzhong_qisha_cleanses_the_actual_break_at_zero_after_store_retry(self):
  from native_career_self_conditions import KEY
  from native_player_combat_skills import HEGUANG
  from static.skill_semantics.player_daosheng_20261117.test_main import PlayerDaoshengTests
  from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
  from static.world_mobs.test_world_mob_runtime import request

  x=PlayerDaoshengTests();x.setUp();self.addCleanup(x.doCleanups)
  select_knack(x,45003,18109601,owner=x.b);x.duel()
  x.b.call(lambda:x.b.effect.powers.update({3:(1,x.b.effect.powers[3][1])}))
  x.a.dispatch(request(HEGUANG,9500,x.b.e.actor,actor=x.a.e.actor));x.advance(.65);x.flush(5)
  job,=x.service.transfers.jobs.values()
  before=x.b.state()
  self.assertTrue(job.target_committed)
  self.assertEqual(before['powers'][3][0],0)
  broken=before['entry']['status'][KEY]
  self.assertEqual(broken['source_event'],job.request.token)
  self.assertFalse(broken['cleared'])

  raw=request(18109501,9501,0,actor=x.b.e.actor)
  with patch.object(x.b.store,'_commit',side_effect=OSError('Shouzhong Store unavailable')):
   x.b.dispatch(raw)
  self.assertFalse(x.b.call(lambda:x.b.e.last_result['accepted']))
  failed=x.b.state()
  for key in ('file','powers','entry','cooldowns'):self.assertEqual(failed[key],before[key],key)

  x.b.dispatch(raw)
  self.assertTrue(x.b.call(lambda:x.b.e.last_result['accepted']))
  after=x.b.state()
  self.assertEqual(after['powers'][3],before['powers'][3])
  clear=after['entry']['status'][KEY]
  self.assertEqual(clear['cap'],broken['cap'])
  self.assertEqual(clear['cleared_by']['root'],18109501)

  x.advance(.35);x.cast(9502);hit=x.settle(9502)
  self.assertTrue(hit.ack.accepted)
  self.assertGreater(hit.ack.value['plan']['damage'],0)
  self.assertIs(hit.ack.value['plan']['target_dingli_broken'],False)
  self.assertNotIn('suppression',x.b.state()['entry']['status'].get('player_control_layers',{}))
  x.advance(1.2)
  self.assertEqual(x.b.state()['powers'][3],before['powers'][3])


if __name__=='__main__':unittest.main()
