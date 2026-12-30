"""飞燕一次读条和160ms LOCAL节奏：实际付款、时间线、末段和重试。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_taibai_current_description as fixture
from static.skill_semantics import test_taibai_current_area as public_fixture
import native_taibai_mechanics as tb
from native_career_sequence_immunity import active
from skill_cast_routines import DEFAULT,FINISH,INTERRUPT,PREPARE,START
from static.world_mobs.world_mob_packets import accepted_identity

def feiyan_routines(packets,actor,flow):
 result=[]
 for packet in packets:
  if packet[4:8]!=b'\0\0\x01\x5f':continue
  decoded=accepted_identity(packet)
  if (decoded['caster'],decoded['skill_id'],decoded['request_flow'])==(actor,tb.FEIYAN,flow):
   result.append(decoded['routine'])
 return result

class FeiyanTimingTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  fixture.CurrentDescriptionTests.setUpClass();public_fixture.CurrentAreaTests.setUpClass();cls.measurements={}
 def ready(self,sword=5,group=True,empowered=True):
  h=fixture.CurrentDescriptionTests();self.addCleanup(h.doCleanups);f,e=h.ready((16122300,)if group else(),sword=sword)
  if empowered:
   h.cast(f,e,tb.WUHEN,900)
   h.pump(f,f.c.fashion_summons.cooldowns[(e.actor,0)]-f.clock()+.05)
  return h,f,e
 def lease(self,e):return next((v for v in e.state['status']['career_effect_leases'].values()if v['source']==tb.FEIYAN),None)
 def next(self,f,e,*,accept=True):
  self.assertIsNotNone(e.pending);f.clock.now=max(f.clock(),e.pending['next_at'])+1e-7
  raw=f.skills.poll_replies()
  if accept:f.r.accepted(raw)
  return raw
 def record(self,f):
  times=[];original=f.r.emit
  def emit(kind,**values):
   original(kind,**values)
   if kind=='dungeon_player_hit'and values['spell']==tb.FEIYAN:times.append(f.clock())
  f.r.emit=emit;return times
 def test_actual_normal_one_to_five_sword_exact_hit_timeline_and_one_cost_cd(self):
  from native_buff_protocol import build_buff_add
  from native_skill_cooldowns import binding
  for selected in(False,True):
   for sword,count in enumerate((2,3,4,6,11),1):
    h,f,e=self.ready(sword,selected,False);times=self.record(f);profile=copy.deepcopy(e.profile);start=f.clock()
    packets=h.cast(f,e,tb.FEIYAN)
    self.assertIn(e.pending['plan']['ack'],packets)
    reading=(0,0,.32,.48,.8,1.6)[sword]
    first_reply=[START|PREPARE] if reading else [START|PREPARE,START|DEFAULT]
    self.assertEqual(feiyan_routines(packets,e.actor,1),first_reply)
    self.assertEqual(times,[] if reading else [start])
    self.assertEqual(e.pending['mode'],'default' if reading else 'open')
    self.assertAlmostEqual(e.pending['next_at']-start,reading if reading else .16)
    marker=e.state['buffs'].get(str(e.actor),{}).get('161064')
    if sword==5:
     self.assertTrue(marker['definition_captured'])
     self.assertEqual((marker['source'],marker['layers'],marker['until']),(e.actor,1,start+4))
     self.assertEqual(packets.count(build_buff_add(e.actor,161064,e.actor,marker['serial'],4000)),1)
    else:
     self.assertIsNone(marker)
    self.assertEqual(sum(s['delay']>0 for s in e.pending['plan']['stages']),int(reading>0))
    self.assertEqual(e.pending['plan']['stages'][0]['delay'],reading*1000)
    outgoing=[]
    while e.pending:outgoing.extend(f.r.accepted(self.next(f,e,accept=False)))
    self.assertEqual(feiyan_routines(outgoing,e.actor,1),[START|DEFAULT]*(count if reading else count-1)+[FINISH])
    self.assertEqual(len(times),count)
    for i,at in enumerate(times):self.assertAlmostEqual(at-start,reading+i*.16,places=5)
    self.assertEqual(f.effect.powers[9],(0,5));self.assertEqual(e.profile,profile)
    self.assertEqual(f.r.cooldowns[binding(tb.FEIYAN)['cd_id']],start+e.row(tb.FEIYAN)['cdLength']/1000-sword);self.doCleanups()
 def test_actual_wuhen_pojun_one_to_five_sword_uses_original_strengthened_reading(self):
  for sword,(reading_ms,count) in enumerate(((320,4),(640,6),(960,8),(1600,12),(3200,22)),1):
   with self.subTest(sword=sword):
    h,f,e=self.ready(sword);times=self.record(f);start=f.clock()
    packets=h.cast(f,e,tb.FEIYAN)
    plan=e.pending['plan'];self.assertIn(plan['ack'],packets)
    self.assertEqual([s['delay'] for s in plan['stages']],[reading_ms]+[0]*(count-1))
    self.assertEqual(plan['stages'][0]['open_routine'],3)
    self.assertEqual(f.effect.powers[9],(0,5))
    self.assertEqual(times,[])
    self.assertTrue(active(e,self.lease(e),f.clock()))
    self.assertAlmostEqual(e.pending['next_at']-start,reading_ms/1000)
    f.clock.now=start+reading_ms/1000
    at_deadline=f.r.accepted(f.skills.poll_replies())
    self.assertEqual(feiyan_routines(at_deadline,e.actor,1),[START|DEFAULT])
    self.assertEqual(times,[f.clock()])
    while e.pending:self.next(f,e)
    self.assertEqual(len(times),count)
    self.assertAlmostEqual(times[0]-start,reading_ms/1000,places=5)
    self.assertIsNone(self.lease(e))
    self.doCleanups()

 def test_actual_first_poll_at_delayed_reading_deadline_commits_first_hit(self):
  h,f,e=self.ready(sword=3,group=False,empowered=False)
  times=self.record(f);installed=f.clock()
  reply=h.cast(f,e,tb.FEIYAN)
  self.assertEqual(feiyan_routines(reply,e.actor,1),[START|PREPARE])
  self.assertEqual(times,[])
  f.clock.now=installed+.48
  out=f.r.accepted(f.skills.poll_replies())
  self.assertEqual(feiyan_routines(out,e.actor,1),[START|DEFAULT])
  self.assertEqual(times,[f.clock()])
  f.r.accepted(f.skills.poll_replies())
  self.assertEqual(times,[f.clock()])

 def test_actual_expired_wuhen_uses_ordinary_reading_and_stage_count(self):
  h,f,e=self.ready(sword=5)
  f.clock.advance(3.1)
  h.cast(f,e,tb.FEIYAN)
  self.assertEqual([s['delay'] for s in e.pending['plan']['stages']],[1600]+[0]*10)
  self.assertIsNone(self.lease(e))

 def test_actual_special_twenty_two_last_hit_at6560ms_then_immunity_and_extra12_finish_once(self):
  import native_career_phase_bridge as bridge
  h,f,e=self.ready();times=self.record(f);start=f.clock();h.cast(f,e,tb.FEIYAN);lease=self.lease(e)
  self.assertAlmostEqual(lease['until']-start,6.72);quotes=[];original=bridge.quote_player
  def quote(*args,**kw):
   result=original(*args,**kw);quotes.append(result);return result
  with patch.object(bridge,'quote_player',quote):
   while len(times)<21:self.next(f,e)
   self.assertTrue(active(e,lease,f.clock()));self.assertIsNotNone(self.lease(e));self.next(f,e)
  self.assertEqual(len(times),22);self.assertAlmostEqual(times[-1]-start,6.56,places=5)
  self.assertTrue(all(abs((b-a)-.16)<1e-5 for a,b in zip(times,times[1:])))
  self.assertIsNone(self.lease(e));self.assertEqual(f.r.boss['dingli'][0],quotes[-1]['new_dingli'][0]-12)
  self.assertEqual(f.effect.powers[9],(0,5));self.assertFalse([v for k,v in f.events if k=='career_description_phase_exception'])
  self.measurements['private_exact']=dict(reading_ms=3200,interval_ms=160,hit_times_seconds=[round(t-start,6)for t in times],nominal_sequence_seconds=6.72)
 def test_actual_50ms_poll_does_not_add_drift_per_hit(self):
  h,f,e=self.ready();times=self.record(f);start=f.clock();h.cast(f,e,tb.FEIYAN);h.pump(f,6.9)
  self.assertEqual(len(times),22);self.assertLessEqual(times[-1]-start,6.61)
  for i,at in enumerate(times):self.assertAlmostEqual(at-start,3.2+i*.16,delta=.051)
  self.assertIsNone(self.lease(e));self.assertIsNone(e.pending)
  self.measurements['private_poll_50ms']=dict(hit_times_seconds=[round(t-start,6)for t in times],poll_ms=50)
 def test_actual_public_twenty_two_stages_settle_both_targets_forty_four_times_by_seven_seconds(self):
  from native_skill_cooldowns import binding
  h=public_fixture.CurrentAreaTests();self.addCleanup(h.doCleanups);f,w,e,place=h.ready(16122300)
  f.effect.powers[9]=(5,5);h.cast(f,w,e,tb.WUHEN,900)
  h.pump(f,w,f.c.fashion_summons.cooldowns[(e.actor,0)]-f.f.clock()+.05)
  times=[];original=w.emit
  def emit(kind,**values):
   original(kind,**values)
   if kind=='world_mob_hit'and values['spell']==tb.FEIYAN:times.append((f.f.clock(),values['actor']))
  w.emit=emit;start=f.f.clock();h.cast(f,w,e,tb.FEIYAN,901);h.pump(f,w,6.9)
  self.assertEqual(len(times),44);self.assertEqual({a for t,a in times},set(w.state['mobs']))
  for actor in w.state['mobs']:
   hits=[t for t,a in times if a==actor];self.assertEqual(len(hits),22)
   for i,at in enumerate(hits):self.assertAlmostEqual(at-start,3.2+i*.16,delta=.051)
  self.assertLessEqual(times[-1][0]-start,6.61);self.assertIsNone(self.lease(e));self.assertIsNone(e.pending)
  self.assertEqual(f.effect.powers[9],(0,5));self.assertEqual(w.cooldowns[binding(tb.FEIYAN)['cd_id']],start+e.row(tb.FEIYAN)['cdLength']/1000-5)
  self.measurements['public_poll_50ms']=dict(poll_ms=50,target_count=2,hit_count=44,hit_times_seconds=[round(t-start,6)for t,a in times])
 def test_actual_initial_store_failure_preserves_empower_sword_cd_then_retry_uses_one_reading(self):
  h,f,e=self.ready();before=copy.deepcopy((e.state,e.generation,f.effect.powers,f.r.cooldowns,f.r.rng.getstate()));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('Feiyan initial Store')):f.route(tb.FEIYAN,1)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,e.generation,f.effect.powers,f.r.cooldowns,f.r.rng.getstate()),before);self.assertEqual(f.store.path.read_bytes(),disk)
  times=self.record(f);start=f.clock();h.cast(f,e,tb.FEIYAN,2)
  while e.pending:self.next(f,e)
  self.assertEqual(len(times),22);self.assertAlmostEqual(times[-1]-start,6.56,places=5);self.assertEqual(f.effect.powers[9],(0,5));self.assertIsNone(self.lease(e))
 def test_actual_initial_slow_store_preserves_immunity_through_reading(self):
  from native_buff_protocol import build_buff_add,build_buff_remove
  for delay in (4.25,14.1):
   with self.subTest(delay=delay):
    h,f,e=self.ready();times=self.record(f);original=f.store._commit
    def slow_save(draft):
     f.clock.advance(delay)
     return original(draft)
    with patch.object(f.store,'_commit',side_effect=slow_save) as save:
     initial=h.cast(f,e,tb.FEIYAN)
    self.assertEqual(save.call_count,1)
    installed=f.clock();lease=self.lease(e)
    marker=e.state['buffs'][str(e.actor)]['161064']
    self.assertEqual(marker['until'],installed+4)
    self.assertEqual(initial.count(build_buff_add(e.actor,161064,e.actor,marker['serial'],4000)),1)
    removal=build_buff_remove(e.actor,161064,marker['serial'])
    self.assertAlmostEqual(e.pending['next_at'],installed+3.2)
    f.clock.now=e.pending['next_at']-.001
    poll=f.r.accepted(f.skills.poll_replies())
    self.assertEqual(feiyan_routines(poll,e.actor,1),[])
    self.assertFalse(times)
    self.assertTrue(active(e,lease,f.clock()))
    self.assertAlmostEqual(lease['until']-installed,6.72)
    removals=0
    while e.pending:removals+=self.next(f,e).count(removal)
    self.assertEqual(removals,1)
    self.assertNotIn('161064',e.state['buffs'].get(str(e.actor),{}))
    self.assertEqual(len(times),22)
    self.assertAlmostEqual(times[0]-installed,3.2,places=5)
    self.assertAlmostEqual(times[-1]-installed,6.56,places=5)
    self.assertIsNone(self.lease(e))
    self.doCleanups()
 def test_actual_feiyan_seals_cover_the_last_stage_on_both_plans(self):
  from dataclasses import replace
  import native_career_sequence as sequence
  h,f,e=self.ready();original=sequence.adapted_plan
  def check(source):
   plan=original(source)
   self.assertEqual(len(plan['stages']),22)
   self.assertEqual(sequence._payload(source),source.payload_sha256)
   self.assertEqual(sequence._sha(sequence._meaning(plan)),source.schedule_sha256)
   sequence.validate(e,plan)
   changed=copy.deepcopy(plan)
   changed['stages'][-1]['hold']+=.01
   with self.assertRaisesRegex(ValueError,'schedule changed'):sequence.validate(e,changed)
   detached={key:value for key,value in changed.items() if key!='_career_sequence'}
   changed['_career_sequence']=replace(source,plan=detached)
   with self.assertRaisesRegex(ValueError,'CAS changed'):sequence.validate(e,changed)
   plan['_career_sequence']=replace(source,payload_sha256='changed')
   with self.assertRaisesRegex(ValueError,'CAS changed'):sequence.validate(e,plan)
   plan['_career_sequence']=source
   return plan
  with patch.object(sequence,'adapted_plan',side_effect=check) as checked:
   h.cast(f,e,tb.FEIYAN)
  self.assertEqual(checked.call_count,1)
 def test_actual_final_store_retry_past_nominal_end_keeps_immunity_and_debits_twelve_once(self):
  import native_career_phase_bridge as bridge
  h,f,e=self.ready();times=self.record(f);h.cast(f,e,tb.FEIYAN);lease=self.lease(e)
  while len(times)<21:self.next(f,e)
  raw=self.next(f,e,accept=False);before=copy.deepcopy((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers,f.r.cooldowns));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('Feiyan final Store')):self.assertEqual(f.r.accepted(raw),[])
  self.assertEqual((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers,f.r.cooldowns),before);self.assertEqual(f.store.path.read_bytes(),disk)
  f.clock.advance(.31);self.assertGreater(f.clock(),lease['until']);self.assertTrue(active(e,lease,f.clock()));retry=f.skills.poll_replies();self.assertEqual(retry,raw)
  quotes=[];original=bridge.quote_player
  def quote(*args,**kw):
   result=original(*args,**kw);quotes.append(result);return result
  with patch.object(bridge,'quote_player',quote):final=f.r.accepted(retry)
  self.assertEqual(feiyan_routines(final,e.actor,1),[START|DEFAULT,FINISH])
  self.assertEqual(len(times),22);self.assertEqual(f.r.boss['dingli'][0],quotes[-1]['new_dingli'][0]-12);self.assertIsNone(self.lease(e))
  after=copy.deepcopy((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers,f.r.cooldowns))
  self.assertEqual(feiyan_routines(f.r.accepted(retry),e.actor,1),[])
  self.assertEqual((e.state,f.r.boss,f.r.rng.getstate(),f.effect.powers,f.r.cooldowns),after)
 def test_actual_failed_interrupt_keeps_sequence_successful_interrupt_stops_remaining_hits(self):
  h,f,e=self.ready();times=self.record(f);h.cast(f,e,tb.FEIYAN);lease=self.lease(e)
  while len(times)<4:self.next(f,e)
  before=copy.deepcopy((e.state,e.generation,f.effect.powers,f.r.cooldowns));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('Feiyan interrupt Store')):failed=f.route(tb.HUIFENG,2)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,e.generation,f.effect.powers,f.r.cooldowns),before);self.assertEqual(f.store.path.read_bytes(),disk)
  self.assertEqual(feiyan_routines(failed,e.actor,1),[])
  self.assertTrue(active(e,lease,f.clock()))
  replacement=h.cast(f,e,tb.HUIFENG,3)
  visual,=[p for p in replacement if feiyan_routines([p],e.actor,1)]
  self.assertEqual(feiyan_routines([visual],e.actor,1),[INTERRUPT])
  self.assertLess(replacement.index(visual),replacement.index(e.pending['plan']['ack']))
  self.assertEqual(feiyan_routines(f.r.accepted([visual]),e.actor,1),[])
  self.assertFalse(active(e,lease,f.clock()));h.pump(f,6)
  self.assertEqual(len(times),4);self.assertEqual(f.effect.powers[9],(1,5));self.assertFalse([v for v in e.state['status']['career_effect_leases'].values()if v['source']==tb.FEIYAN])
 def test_actual_retry_authority_expiry_does_not_create_unbounded_immunity(self):
  h,f,e=self.ready();times=self.record(f);h.cast(f,e,tb.FEIYAN);lease=self.lease(e)
  while len(times)<21:self.next(f,e)
  raw=self.next(f,e,accept=False);phase=e.authorize(raw[-1]);self.assertIsNotNone(phase)
  with patch.object(f.store,'_commit',side_effect=OSError('Feiyan expiring Store')):f.r.accepted(raw)
  f.clock.now=phase['expires']+.01;self.assertFalse(active(e,lease,f.clock()));self.assertIsNone(e.authorize(raw[-1]));f.r.accepted(raw);self.assertEqual(len(times),21)

if __name__=='__main__':unittest.main()
