from pathlib import Path
from copy import deepcopy
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from identity_vitality_items import Catalog,quote_use,initial_state,VitalityItemError,period_keys

class QualifiedCatalog:
 def __init__(self):self.original=Catalog()
 def row(self,tid):
  r=self.original.row(tid);r.update(qualifications_verified=True,martial_art_demand=[-1],job_demand=[],sex_demand=[1,2,3]);return r

class UnverifiedCatalog(QualifiedCatalog):
 def row(self,tid):
  r=super().row(tid);r['qualifications_verified']=False;return r

class VitalityMedicineTests(unittest.TestCase):
 def setUp(self):
  self.cat=QualifiedCatalog();self.role={'level':130};self.item=dict(template_id=9554016,container=2,slot=4,count=3,uid=987,flags=1)
  self.req=dict(amount=1,target_type=0,reward=0);self.limits={'5':dict(native_verified=True,day_limit=2,week_limit=-1),'10':dict(native_verified=True,day_limit=-1,week_limit=10)}
  self.periods={'5':dict(day='dayA',week='weekA'),'10':dict(day='dayA',week='weekA')}
 def quote(self,state=None,**change):
  kw=dict(now_ms=100000,vitality_current=63000,vitality_max=64000,limits=self.limits,periods=self.periods,cd_unit_ms=1,catalog=self.cat);kw.update(change)
  return quote_use({}if state is None else state,self.role,self.item,self.req,**kw)
 def test_original_nine_direct_values(self):
  self.assertEqual([self.cat.row(i)['restore_amount']for i in(9554016,9554017,9554018,9554019,9554020,9554021,9554052,9554057,9554070)],[300,600,900,1200,1500,1800,2000,3000,2000])
 def test_atomic_plan_preserves_exact_stack_and_no_reward(self):
  state=initial_state();before=deepcopy(state);p=self.quote(state)
  self.assertEqual(state,before);self.assertEqual(p['vitality_restore'],300);self.assertEqual(p['cooldown_ms'],200)
  self.assertEqual(p['consumes'],[dict(container=2,slot=4,template_id=9554016,amount=1,expected_amount=3,uid=987,expected_flags=1)])
  self.assertEqual(p['grants'],[])
 def test_shared_daily_limit_across_tiers(self):
  a=self.quote()['after'];self.item['template_id']=9554017;b=self.quote(a,now_ms=100001)['after']
  self.item['template_id']=9554018
  with self.assertRaisesRegex(VitalityItemError,'day_limit'):self.quote(b,now_ms=100002)
 def test_day_rollover_preserves_week_count(self):
  a=self.quote()['after'];self.periods['5']['day']='dayB';b=self.quote(a,now_ms=100201)['after']
  self.assertEqual(b['counts']['5']['day_count'],1);self.assertEqual(b['counts']['5']['week_count'],2)
 def test_full_and_clamp_native_predicate(self):
  with self.assertRaisesRegex(VitalityItemError,'full'):self.quote(vitality_current=64000)
  p=self.quote(vitality_current=63999);self.assertEqual(p['after_vitality'],64000);self.assertEqual(p['vitality_restore'],300)
 def test_explicit_cd_replay_and_clock_guard(self):
  a=self.quote()['after']
  with self.assertRaisesRegex(VitalityItemError,'cooldown'):self.quote(a,now_ms=100199)
  with self.assertRaisesRegex(VitalityItemError,'clock'):self.quote(a,now_ms=99999)
  with self.assertRaisesRegex(VitalityItemError,'milliseconds'):self.quote(cd_unit_ms=1000)
 def test_missing_native_limits_and_unverified_qualifications_close(self):
  with self.assertRaisesRegex(VitalityItemError,'original_limit'):self.quote(limits={})
  with self.assertRaisesRegex(VitalityItemError,'qualifications'):self.quote(catalog=UnverifiedCatalog())
 def test_original_level_batch_and_target_rules(self):
  self.role['level']=29
  with self.assertRaisesRegex(VitalityItemError,'level'):self.quote()
  self.role['level']=130;self.req['amount']=2
  with self.assertRaisesRegex(VitalityItemError,'single_self'):self.quote()
  self.req['amount']=1;self.req['target_type']=1
  with self.assertRaisesRegex(VitalityItemError,'single_self'):self.quote()
class MedicinePeriodTests(unittest.TestCase):
 def epoch(self,text):
  from datetime import datetime
  return int(datetime.fromisoformat(text).timestamp())
 def limit(self,**fields):
  row=dict(native_verified=True,day_hour=0,day_minute=0,week_day=0,week_hour=0,week_minute=0);row.update(fields);return row
 def test_original_zero_means_monday_not_sunday(self):
  sunday=self.epoch('2026-11-01T23:59:59+08:00');monday=sunday+1
  self.assertEqual(period_keys(sunday,self.limit())['week'],str(self.epoch('2026-10-26T00:00:00+08:00')))
  self.assertEqual(period_keys(monday,self.limit())['week'],str(monday))
  self.assertEqual(period_keys(monday,self.limit()),period_keys(monday,self.limit(week_day=1)))
 def test_utc_epoch_uses_fixed_eight_hours(self):
  now=self.epoch('2026-11-01T16:00:00+00:00');p=period_keys(now,self.limit())
  self.assertEqual(p,dict(day=str(now),week=str(now)))
 def test_daily_configured_minute_boundary(self):
  limit=self.limit(day_hour=6,day_minute=15);boundary=self.epoch('2026-11-02T06:15:00+08:00')
  self.assertEqual(period_keys(boundary-1,limit)['day'],str(boundary-86400))
  self.assertEqual(period_keys(boundary,limit)['day'],str(boundary))
 def test_sunday_explicit_seven_is_not_default_zero(self):
  now=self.epoch('2026-11-01T08:00:00+08:00')
  self.assertEqual(period_keys(now,self.limit(week_day=7))['week'],str(self.epoch('2026-11-01T00:00:00+08:00')))
  self.assertNotEqual(period_keys(now,self.limit(week_day=7))['week'],period_keys(now,self.limit())['week'])
 def test_weekly_configured_hour_and_minute_boundary(self):
  limit=self.limit(week_day=3,week_hour=15,week_minute=30);boundary=self.epoch('2026-11-04T15:30:00+08:00')
  self.assertEqual(period_keys(boundary-1,limit)['week'],str(boundary-604800))
  self.assertEqual(period_keys(boundary,limit)['week'],str(boundary))
 def test_unproven_missing_or_invalid_fields_are_rejected(self):
  row=self.limit();del row['week_minute']
  with self.assertRaises(VitalityItemError):period_keys(1793539200,row)
  with self.assertRaises(VitalityItemError):period_keys(1793539200,self.limit(week_day=8))
  with self.assertRaises(VitalityItemError):period_keys(True,self.limit())
if __name__=='__main__':unittest.main()
