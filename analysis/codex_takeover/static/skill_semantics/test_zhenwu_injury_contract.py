"""真实内伤生产/属性消费与动愈反转；玩家受伤条件使用已存在租约fixture。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_zhenwu_passive_contract as fixture
from static.skill_semantics import test_career_tangmen_owned_channel as tangmen_fixture
import native_career_effects as effects
from native_career_internal_injury import POLICY
from native_dungeon_damage import npc_from_content


class InjuryContractTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  fixture.ZhenwuPassiveContractTests.setUpClass();cls.profile=fixture.ZhenwuPassiveContractTests.profile
 ready=fixture.ZhenwuPassiveContractTests.ready
 settle=fixture.ZhenwuPassiveContractTests.settle
 hit=fixture.ZhenwuPassiveContractTests.hit

 def injured(self,*,group=None,layers=2,expired=False,wrong_scope=False):
  f,r,e=self.ready(group);f.route(18110001,100);f.clock.advance(1)
  scope=e.scope if not wrong_scope else(*e.scope[:3],'other')
  # 当前没有敌对玩家施法入口，此fixture只验证真实施法对已登记内伤的消费。
  row=dict(target=e.actor,source=14101001,source_actor=e.actor+1,scope=scope,generation=None,
           until=f.clock()+(-1 if expired else 10),kind='internal_injury',layers=layers,
           modifiers={'internal_attack_multiplier':1-.05*layers},policy=POLICY)
  e.state['status'].setdefault('career_effect_leases',{})['fixture-injury']=row
  return f,r,e

 def test_shouzhong_removes_existing_injury_and_adds_actual_lost_inner_attack(self):
  quotes=[]
  for injured in(False,True):
   f,r,e=self.injured()if injured else self.ready()
   f.route(18109501,111);self.assertTrue(e.last_result['accepted'],e.last_result)
   self.assertNotIn('fixture-injury',e.state['status']['career_effect_leases'])
   f.clock.advance(.5);r.rng.seed(3);quotes.append(self.hit(f,r,e,18108001,112))
  a,b=[q['hits'][0]for q in quotes];factor=a['original_fields']['m_fLifeDamageFactor']
  self.assertAlmostEqual(b['raw_damage']-a['raw_damage'],sum(self.profile['fight'][2:4])/2*.1*factor)

 def test_reversal_does_not_refresh_on_early_ready_or_survive_five_seconds(self):
  f,r,e=self.injured();f.route(18109501,111)
  status=copy.deepcopy(e.state['career_semantics']['0']['statuses']['reversed_injury'])
  f.clock.advance(3);f.route(18109501,112)
  self.assertEqual(e.state['career_semantics']['0']['statuses']['reversed_injury'],status)
  f.clock.advance(5);r.rng.seed(3);expired=self.hit(f,r,e,18108001,113)
  f,r,e=self.ready();r.rng.seed(3);base=self.hit(f,r,e,18108001,113)
  self.assertEqual(expired['hits'][0]['raw_damage'],base['hits'][0]['raw_damage'])

 def test_expired_or_foreign_scope_injury_does_not_create_gain(self):
  for kwargs in({'expired':True},{'wrong_scope':True}):
   with self.subTest(kwargs=kwargs):
    f,r,e=self.injured(**kwargs);f.route(18109501,111);self.assertTrue(e.last_result['accepted'])
    self.assertNotIn('reversed_injury',e.state['career_semantics']['0']['statuses'])

 def test_reversed_inner_attack_also_applies_to_qisha_array_damage(self):
  import native_career_tick_owner as tick
  rows=[]
  for has_injury in(False,True):
   f,r,e=self.injured(group=18109601)if has_injury else self.ready(18109601)
   f.route(18109501,111);self.assertTrue(e.last_result['accepted']);f.clock.advance(1)
   p=tick.prepare(e);rows.append(p.action.quotes[0]['damage_plan']['hits'][0])
  self.assertAlmostEqual(rows[1]['raw_damage']-rows[0]['raw_damage'],
                         sum(self.profile['fight'][2:4])/2*.1*rows[0]['original_fields']['m_fLifeDamageFactor'])

 def test_reversal_store_failure_keeps_negative_and_grants_no_gain(self):
  f,r,e=self.injured();before=copy.deepcopy((e.state,r.store.state,f.effect.powers));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('reversal failed')):f.route(18109501,111)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,r.store.state,f.effect.powers),before)
  self.assertEqual(f.store.path.read_bytes(),disk)
  f.route(18109501,112);self.assertTrue(e.last_result['accepted']);self.assertNotIn('fixture-injury',e.state['status']['career_effect_leases'])

 def test_actual_tangmen_counter_produces_two_layer_injury_and_expires(self):
  tangmen_fixture.OwnedChannelTests.setUpClass();t=tangmen_fixture.OwnedChannelTests();self.addCleanup(t.doCleanups)
  f,e,_,_=t.ready(14201421);r=f.r;r._attack(f.f.terrain.point)
  rows=[v for v in e.state['status']['career_effect_leases'].values()if v.get('kind')=='internal_injury']
  self.assertEqual(len(rows),1);self.assertEqual(rows[0]['layers'],2)
  self.assertEqual(rows[0]['policy'],POLICY)
  b=r.boss;value=npc_from_content(b['row'],b['actor'],hp=b['hp'],dingli=b['dingli'],position=b['physical'])
  altered=effects.modify_combatant(e,value)
  self.assertEqual(altered.stats.internal_attack,tuple(v*.9 for v in value.stats.internal_attack))
  f.clock.advance(10)
  self.assertEqual(effects.modify_combatant(e,value).stats.internal_attack,value.stats.internal_attack)


class PlayerInjuryContractTests(unittest.TestCase):
 def ready(self,*,fusion=False):
  from static.skill_semantics.test_player_combat_session import PlayerCombatSessionTests
  from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
  from static.world_mobs.test_world_mob_runtime import request
  x=PlayerCombatSessionTests();x.setUp(role_level=200 if fusion else 130,careers=(0,4));self.addCleanup(x.doCleanups)
  if fusion:
   import struct
   replies=x.a.request(0x1b3b,struct.pack('>ii',14,0))
   merge=next(packet for packet in replies if int.from_bytes(packet[4:8],'big')==0x1b3c)
   self.assertEqual(struct.unpack_from('>i',merge,20)[0],0)
   x.flush(3)
  select_knack(x,43002,14201421,owner=x.b);x.duel()
  x.b.dispatch(request(14103001,2300,0,actor=x.b.e.actor,direction=0.));x.flush(3)
  self.assertTrue(x.b.call(lambda:x.b.e.last_result['accepted']))
  return x

 def test_actual_baoyu_counter_produces_internal_injury_then_shouzhong_reverses_it(self):
  from static.world_mobs.test_world_mob_runtime import request
  x=self.ready()
  hp=x.b.state()['hp']
  raw,_=x.cast(2301);x.flush(3)
  job,=x.service.transfers.jobs.values()
  self.assertTrue(job.target_committed,job.ack)
  self.assertEqual(x.b.state()['hp'],hp)
  self.assertEqual(x.b.state()['entry']['career_semantics']['4']['statuses']['baoyu']['mode'],'puppet_only')
  state=x.a.state()['entry']
  injury,=[r for r in state['status']['career_effect_leases'].values()if r['kind']=='internal_injury']
  self.assertEqual((injury['source_actor'],injury['layers'],injury['modifiers']['internal_attack_multiplier']),
                   (x.b.e.actor,2,.9))
  self.assertIn('suppression',state['status']['player_control_layers'])
  x.a.dispatch(raw);x.flush(2)
  self.assertEqual(len(x.service.transfers.jobs),1)
  x.advance(1)
  x.a.dispatch(request(18109501,2302,0,actor=x.a.e.actor,direction=0.));x.flush(3)
  self.assertTrue(x.a.call(lambda:x.a.e.last_result['accepted']),x.a.events[-12:])
  state=x.a.state()['entry']
  self.assertFalse(any(r['kind']=='internal_injury'for r in state['status']['career_effect_leases'].values()))
  fight=x.a.call(lambda:x.a.e.profile['fight'])
  self.assertAlmostEqual(state['career_semantics']['0']['statuses']['reversed_injury']['amount'],
                         .1*sum(fight[2:4])/2)
  x.advance(1.25)
  later=[row for name,row in x.b.events if name=='career_tangmen_owned_phase_committed'and row['source_flow']==2300]
  self.assertTrue(any(row['source']=='puppet'and row['ordinal']>1 for row in later),x.b.events[-14:])

 def test_failed_defender_store_cannot_apply_injury_or_transfer_until_retry(self):
  x=self.ready();x.cast(2301);x.a.pump()
  job,=x.service.transfers.jobs.values()
  with patch.object(x.b.store,'_commit',side_effect=OSError('test Baoyu defender Store failure')):
   x.b.pump()
  self.assertFalse(job.target_committed)
  self.assertEqual(x.b.state()['entry']['career_semantics']['4']['statuses']['baoyu']['mode'],'owner')
  self.assertFalse(any(r['kind']=='internal_injury'for r in x.a.state()['entry']['status'].get('career_effect_leases',{}).values()))
  x.advance(.26);x.flush(3)
  self.assertTrue(job.target_committed,job.ack)
  self.assertEqual(x.b.state()['entry']['career_semantics']['4']['statuses']['baoyu']['mode'],'puppet_only')
  self.assertEqual(sum(r['kind']=='internal_injury'for r in x.a.state()['entry']['status']['career_effect_leases'].values()),1)

 def test_pojun_player_pulses_use_reversed_inner_attack_only_before_expiry(self):
  from native_zhenwu_fusion import FIELD,POJUN
  from static.world_mobs.test_world_mob_runtime import request
  x=self.ready(fusion=True)
  x.cast(2301);x.flush(3);x.advance(1)
  x.a.dispatch(request(18109501,2302,0,actor=x.a.e.actor,direction=0.));x.flush(3)
  reversal=x.a.state()['entry']['career_semantics']['0']['statuses']['reversed_injury']
  self.assertGreater(reversal['amount'],0)
  x.b.x=x.a.x+500
  x.advance(2.5)
  hp=x.b.state()['hp'][0]
  x.a.dispatch(request(POJUN,2303,0,actor=x.a.e.actor,direction=0.))
  self.assertTrue(x.a.call(lambda:x.a.e.last_result['accepted']),x.a.events[-15:])
  field=x.a.state()['entry']['career_semantics']['0']['statuses'][FIELD]
  for _ in range(35):x.advance(.125)
  x.flush(3)
  pulses=[job for job in x.service.transfers.jobs.values()if job.request.key.startswith('pojun-field:')]
  times=[job.request.payload['source']['facts']['pulse_at'] for job in pulses]
  self.assertEqual(len(times),4,[at-(field['until']-4) for at in times])
  self.assertLess(times[0],field['until']-3)
  self.assertTrue(all(job.target_committed for job in pulses),[job.ack for job in pulses])
  expected=[reversal['amount'] if at<reversal['until'] else 0 for at in times]
  self.assertIn(reversal['amount'],expected,(field,reversal))
  self.assertIn(0,expected,(field,reversal))
  self.assertEqual([job.request.payload['source']['career']['internal_attack_add']for job in pulses],expected)
  self.assertEqual(x.b.state()['hp'][0],hp-sum(job.ack.value['plan']['damage']for job in pulses))

 def test_missed_attack_keeps_baoyu_on_owner_and_grants_no_injury(self):
  x=self.ready()
  def evade():
   e=x.b.e
   e.state['status'].setdefault('career_effect_leases',{})['fixture-evasion']=dict(
    target=e.actor,scope=e.scope,source=14103001,kind='stats',until=x.now+10,modifiers={'evasion_add':1000},generation=None)
  x.b.call(evade);x.flush(2)
  x.cast(2301);x.flush(3)
  job,=x.service.transfers.jobs.values()
  self.assertTrue(job.target_committed,job.ack)
  self.assertFalse(job.ack.value['hit'])
  self.assertEqual(x.b.state()['entry']['career_semantics']['4']['statuses']['baoyu']['mode'],'owner')
  self.assertFalse(any(r['kind']=='internal_injury'for r in x.a.state()['entry']['status'].get('career_effect_leases',{}).values()))


if __name__=='__main__':unittest.main()
