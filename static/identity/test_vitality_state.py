"""Literal native branch golden cases plus persistence/transaction boundaries."""
from pathlib import Path
from datetime import datetime,timezone,timedelta
import copy,json,os,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from vitality_state import *

CST=timezone(timedelta(hours=8))
def epoch(day,hour=0,minute=0,second=0):return int(datetime(2026,11,day,hour,minute,second,tzinfo=CST).timestamp())
SCHEDULE=((43200,14),)
def initial(now,current=10,period=0,count=0):return initialize(5,130,now,current=current,restore_sec=period,restore_count=count)

class VitalityStateTests(unittest.TestCase):
    def test_all_original_career_caps_and_level_boundaries(self):
        for career in range(14):
            for level,maximum in ((1,0),(9,0),(10,24000),(40,24000),(41,32000),(50,32000),(51,40000),(60,40000),(61,48000),(70,48000),(71,56000),(80,56000),(81,64000),(130,64000),(200,64000)):
                self.assertEqual(base_maximum(career,level),maximum)
        for career,level in ((14,130),(0,0),(0,201),(True,130)):
            with self.assertRaises(VitalityStateError):base_maximum(career,level)
    def test_initial_parameters_must_be_explicit(self):
        with self.assertRaises(TypeError):initialize(5,130,epoch(1),current=10)
        state=initial(epoch(1),current=64000)
        self.assertEqual(state,dict(current=64000,maximum=64000,next_restore=UINT32_MAX,last_update=epoch(1),restore_sec=0,restore_count=0))
    def test_native_golden_daily_end_is_exclusive(self):
        state=initial(epoch(1,11,59,59))
        state=advance(state,epoch(1,12),SCHEDULE)
        self.assertEqual(state['current'],10)
        state=advance(state,epoch(1,12,0,1),SCHEDULE)
        self.assertEqual(state['current'],24) # Native literal14, not14% of64000.
        self.assertEqual(advance(initial(epoch(1,11)),epoch(1,13),((43200,14),(43200,2)))['current'],26)
    def test_native_golden_continuous_multiple_due_periods(self):
        now=epoch(1,8);state=initial(now,period=10,count=3)
        state=advance(state,now+10,())
        self.assertEqual((state['current'],state['next_restore']),(13,now+20))
        state=advance(state,now+35,())
        self.assertEqual((state['current'],state['next_restore']),(19,now+40))
    def test_native_sentinel_starts_timer_without_immediate_grant(self):
        now=epoch(1,8);state=initial(now,period=10,count=3)
        state['next_restore']=UINT32_MAX
        after=advance(state,now+20,())
        self.assertEqual((after['current'],after['next_restore']),(10,now+30))
    def test_cap_stops_recovery_and_consumption_restarts_anchor(self):
        now=epoch(1,8);state=initial(now,current=63999,period=10,count=5)
        after=advance(state,now+10,())
        self.assertEqual((after['current'],after['next_restore']),(64000,UINT32_MAX))
        consumed=consume(after,7,now+100,())
        self.assertEqual((consumed['current'],consumed['next_restore']),(63993,now+110))
        self.assertEqual(advance(consumed,now+120,())['current'],64000)
    def test_daily_cap_does_not_bank_overflow_for_later_consumption(self):
        state=initial(epoch(1,11),current=63999)
        state=advance(state,epoch(1,12,0,1),SCHEDULE)
        state=consume(state,100,epoch(1,12,0,2),SCHEDULE)
        self.assertEqual(advance(state,epoch(1,12,0,3),SCHEDULE)['current'],63900)
    def test_relogin_json_roundtrip_never_refills(self):
        state=consume(initial(epoch(1,11),current=500),400,epoch(1,11),SCHEDULE)
        loaded=json.loads(json.dumps(state))
        self.assertEqual(advance(loaded,epoch(1,11,1),SCHEDULE)['current'],100)
        self.assertEqual(state['current'],100)
    def test_native_cross_midnight_before_today_noon_no_grant(self):
        state=initial(epoch(1,23))
        after=advance(state,epoch(2,1),SCHEDULE)
        self.assertEqual(after['current'],10)
        self.assertEqual(after['last_update'],epoch(2,1))
    def test_native_short_offline_cross_midnight_limitation_is_preserved(self):
        state=initial(epoch(1,23))
        # 1E38850 truncates negative day fraction toward zero, so[23h,13h)
        # contains no row. This is NOT an authoritative server catch-up claim.
        self.assertEqual(advance(state,epoch(2,13),SCHEDULE)['current'],10)
    def test_native_long_offline_only_old_tail_and_current_head(self):
        state=initial(epoch(1,11))
        self.assertEqual(advance(state,epoch(4,13),SCHEDULE)['current'],38)
    def test_same_epoch_is_idempotent_and_never_mutates_input(self):
        now=epoch(1,13);state=initial(now);before=copy.deepcopy(state)
        after=advance(state,now,SCHEDULE)
        self.assertEqual(after,before);self.assertIsNot(after,state)
        self.assertEqual(state,before)
    def test_clock_rollback_rejects_without_rewinding_anchor(self):
        now=epoch(1,13);state=initial(now);before=copy.deepcopy(state)
        with self.assertRaisesRegex(VitalityStateError,'rollback'):advance(state,now-1,SCHEDULE)
        with self.assertRaisesRegex(VitalityStateError,'rollback'):consume(state,1,now-1,SCHEDULE)
        self.assertEqual(state,before)
    def test_insufficient_debit_is_atomic(self):
        now=epoch(1,11);state=initial(now);before=copy.deepcopy(state)
        with self.assertRaises(VitalityInsufficient):consume(state,100,now,SCHEDULE)
        self.assertEqual(state,before)
    def test_host_timezone_environment_does_not_control_calendar(self):
        old=os.environ.get('TZ');state=initial(epoch(1,11))
        try:
            outputs=[]
            for zone in ('UTC','America/New_York','Asia/Shanghai'):
                os.environ['TZ']=zone;outputs.append(advance(state,epoch(1,13),SCHEDULE))
            self.assertEqual(outputs[0],outputs[1]);self.assertEqual(outputs[1],outputs[2]);self.assertEqual(outputs[0]['current'],24)
        finally:
            if old is None:os.environ.pop('TZ',None)
            else:os.environ['TZ']=old
    def test_corruption_schedule_bounds_and_clock_overflow_reject(self):
        now=epoch(1);state=initial(now)
        for field,value in (('current',True),('current',64001),('maximum',-1),('next_restore',2**32),('restore_sec',-1),('last_update',1.5)):
            bad=dict(state);bad[field]=value
            with self.assertRaises(VitalityStateError):validate(bad)
        with self.assertRaises(VitalityStateError):validate(state,expected_maximum=48000)
        with self.assertRaises(VitalityStateError):validate(dict(state,unknown=1))
        for bad in (None,((86400,14),),((43200,-1),),((True,14),)):
            with self.assertRaises(VitalityStateError):advance(state,now,bad)
        with self.assertRaises(VitalityStateError):initial(UINT32_MAX-5,period=10,count=1)

if __name__=='__main__':unittest.main()
