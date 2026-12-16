"""Pure unactivated local escort supply; no live shop, wallet or inventory."""
from pathlib import Path
import copy,datetime,hashlib,json,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_escort_local_supply as supply

ACTOR=281475032260659
def receipt(i):return 'id_'+f'{i:064x}'
def stamp(day,hour=0,minute=0,second=0):
 return int(datetime.datetime(2026,11,day,hour,minute,second,tzinfo=datetime.timezone(datetime.timedelta(hours=8))).timestamp())
def buy(state=None,*,now=None,count=1,token=1,actor=ACTOR):
 return supply.quote_purchase(supply.initial_state(ACTOR)if state is None else state,actor=actor,
  now=stamp(1,12)if now is None else now,count=count,receipt=receipt(token))

class Tests(unittest.TestCase):
 def test_actual_source_local_price_and_untouched_currency_offer(self):
  meta=supply.metadata();source=meta['source']
  raw=(Path(supply.__file__).parent/supply.SOURCE).read_bytes();self.assertEqual(hashlib.sha256(raw).hexdigest(),supply.SOURCE_SHA256)
  self.assertEqual(source['item_name'],'高级镖旗');self.assertEqual(source['original_shelf']['shelf_id'],2225)
  self.assertEqual(source['original_shelf']['shop_ids'],[]);self.assertEqual(source['original_shelf']['costs'][0]['cost_param1'],40)
  self.assertEqual(source['original_shelf']['costs'][0]['cost_param2'],[2100103])
  self.assertEqual(source['untouched_shelf']['shelf_id'],4156);self.assertEqual(source['untouched_shelf']['shop_ids'],[4063])
  self.assertEqual(source['untouched_shelf']['costs'][0]['money_type'],19);self.assertEqual(source['untouched_shelf']['costs'][0]['cost_param1'],80)
  self.assertEqual(meta['price_silver'],5000);self.assertEqual(meta['daily_limit'],10);self.assertEqual(meta['host_min_level'],61)
  self.assertTrue(meta['price_is_local']);self.assertFalse(meta['original_silver_price_recovered']);self.assertFalse(meta['ui_ready']);self.assertFalse(meta['production_enabled'])
  source['original_shelf']['costs'][0]['cost_param1']=0
  self.assertEqual(supply.metadata()['source']['original_shelf']['costs'][0]['cost_param1'],40)
 def test_exact_cost_quantity_bound_grant_and_canonical_cas(self):
  initial=supply.initial_state(ACTOR);saved=copy.deepcopy(initial);q=buy(initial,count=3)
  self.assertEqual(initial,saved);self.assertEqual(q['expected_state'],initial);self.assertEqual(q['costs'],{'silver':15000})
  self.assertEqual(q['grants'],[dict(template_id=10301022,amount=3,flags=1)]);self.assertEqual(q['remaining'],7)
  self.assertEqual(q['next_refresh'],stamp(2));self.assertEqual(q['dayUTC8'],(stamp(1,12)+28800)//86400)
  self.assertEqual(q['state_after']['purchased'],3);self.assertFalse(q['replayed']);self.assertEqual(q['packets'],[])
  self.assertFalse(q['production_enabled']);self.assertFalse(q['ui_ready'])
  self.assertEqual(supply.validate_state(json.loads(json.dumps(q['state_after'])),ACTOR),q['state_after'])
 def test_exact10_partial_accumulation_no11_and_no_implicit_gift(self):
  q=buy(count=4);q=buy(q['state_after'],count=6,token=2);self.assertEqual(q['remaining'],0)
  self.assertEqual(q['costs'],{'silver':30000});self.assertEqual(q['grants'][0]['amount'],6)
  before=copy.deepcopy(q['state_after'])
  with self.assertRaisesRegex(ValueError,'daily10'):buy(before,token=3)
  self.assertEqual(before,q['state_after']);self.assertEqual(len(before['receipts']),2)
 def test_utc8_midnight_exact_boundary_and_fresh_daily10(self):
  q=buy(now=stamp(1,23,59,59),count=10);old=q['state_after']
  with self.assertRaises(ValueError):buy(old,now=stamp(1,23,59,59),token=2)
  new=buy(old,now=stamp(2),count=10,token=2)
  self.assertEqual(new['remaining'],0);self.assertEqual(new['dayUTC8'],q['dayUTC8']+1);self.assertEqual(new['next_refresh'],stamp(3))
  self.assertEqual(len(new['state_after']['receipts']),2);self.assertEqual(old['day_utc8'],q['dayUTC8'])
 def test_utc_not_midnight_and_no_elapsed24h_rolling_window(self):
  # Local08:00 is UTC00:00; the quota must NOT reset here.
  q=buy(now=stamp(1,7,59,59),count=10)
  with self.assertRaisesRegex(ValueError,'daily10'):buy(q['state_after'],now=stamp(1,8),token=2)
  self.assertEqual(buy(q['state_after'],now=stamp(2),count=10,token=2)['remaining'],0)
 def test_same_receipt_same_day_no_debit_or_delivery(self):
  first=buy(count=4);again=buy(first['state_after'],count=4)
  self.assertTrue(again['replayed']);self.assertEqual(again['costs'],{});self.assertEqual(again['grants'],[])
  self.assertEqual(again['state_after'],first['state_after']);self.assertEqual(again['remaining'],6)
 def test_receipt_cross_midnight_and_many_days_never_reissues(self):
  first=buy(now=stamp(1,23,59,59),count=10)
  replay=buy(first['state_after'],now=stamp(2),count=10)
  self.assertTrue(replay['replayed']);self.assertEqual(replay['grants'],[]);self.assertEqual(replay['costs'],{})
  self.assertEqual(replay['remaining'],10);self.assertEqual(replay['state_after']['purchased'],0)
  new=buy(replay['state_after'],now=stamp(2),count=10,token=2)
  self.assertEqual(new['remaining'],0)
  old=buy(new['state_after'],now=stamp(30),count=10)
  self.assertEqual(old['grants'],[]);self.assertEqual(old['costs'],{});self.assertEqual(old['remaining'],10)
  self.assertEqual(len(old['state_after']['receipts']),2)
 def test_receipt_quantity_collision_even_across_midnight(self):
  first=buy(count=1)
  for now in(stamp(1,12),stamp(2)):
   with self.assertRaisesRegex(ValueError,'collision'):buy(first['state_after'],now=now,count=2)
 def test_rollback_rejected_including_old_receipts_and_failed_new_purchase(self):
  q=buy(now=stamp(2,0,0,1));state=copy.deepcopy(q['state_after'])
  for token in(1,2):
   with self.assertRaisesRegex(ValueError,'rollback'):buy(state,now=stamp(2),token=token)
  self.assertEqual(q['state_after'],state)
 def test_strict_actor_count_now_receipt_bounds_no_client_override(self):
  for count in(0,-1,11,True,1.0,'1',None):
   with self.assertRaises(ValueError):buy(count=count)
  for now in(-1,True,1.0,'1',None,supply.MAX_NOW):
   with self.assertRaises(ValueError):supply.quote_purchase(supply.initial_state(ACTOR),actor=ACTOR,now=now,count=1,receipt=receipt(1))
  for actor in(None,False,ACTOR+1,0,2**64):
   with self.assertRaises(ValueError):buy(actor=actor)
  for token in('client','id_'+64*'G','cv_'+64*'1',None,1):
   with self.assertRaises(ValueError):supply.quote_purchase(supply.initial_state(ACTOR),actor=ACTOR,now=0,count=1,receipt=token)
  with self.assertRaises(TypeError):supply.quote_purchase(supply.initial_state(ACTOR),actor=ACTOR,now=0,count=1,receipt=receipt(1),price=0)
 def test_typed_state_rejects_tamper_or_orphan_count(self):
  valid=buy(count=2)['state_after']
  for change in('actor','source','price','count','day','order','future','unknown','float'):
   bad=copy.deepcopy(valid);row=bad['receipts'][receipt(1)]
   if change=='actor':bad['actor']=ACTOR+1
   elif change=='source':bad['source_sha256']='0'*64
   elif change=='price':row['silver_cost']=1
   elif change=='count':bad['purchased']=1
   elif change=='day':bad['day_utc8']-=1
   elif change=='order':row['purchased_before']=1;row['purchased_after']=3
   elif change=='future':row['at']+=1
   elif change=='unknown':bad['gift']=True
   elif change=='float':bad['last_now']=float(bad['last_now'])
   with self.assertRaises(ValueError,msg=change):supply.validate_state(bad,actor=ACTOR)
  bad=supply.initial_state(ACTOR);bad['purchased']=1
  with self.assertRaises(ValueError):supply.validate_state(bad)
 def test_ledger4096_no_eviction_and_existing_receipt_still_replays(self):
  state=supply.initial_state(ACTOR);records={};last=0
  for i in range(supply.MAX_RECEIPTS):
   day=i//10;before=i%10;at=day*86400
   records[receipt(i+1)]=dict(count=1,at=at,day_utc8=day,purchased_before=before,purchased_after=before+1,silver_cost=5000)
   last=at
  state.update(last_now=last,day_utc8=supply.day_utc8(last),purchased=supply.MAX_RECEIPTS%10,receipts=records)
  supply.validate_state(state,ACTOR);before=copy.deepcopy(state)
  with self.assertRaisesRegex(ValueError,'ledger full'):supply.quote_purchase(state,actor=ACTOR,now=last+86400,count=1,receipt=receipt(5000))
  self.assertEqual(state,before)
  q=supply.quote_purchase(state,actor=ACTOR,now=last+86400,count=1,receipt=receipt(1))
  self.assertTrue(q['replayed']);self.assertEqual(q['costs'],{});self.assertEqual(q['grants'],[])
  self.assertEqual(len(q['state_after']['receipts']),4096);self.assertIn(receipt(1),q['state_after']['receipts'])
 def test_independent_role_quotas_and_initial_epoch_zero(self):
  a=buy(count=10);other=supply.initial_state(ACTOR+1)
  b=supply.quote_purchase(other,actor=ACTOR+1,now=0,count=10,receipt=receipt(1))
  self.assertEqual(b['remaining'],0);self.assertEqual(b['next_refresh'],57600);self.assertEqual(b['dayUTC8'],0)
  self.assertEqual(a['state_after']['actor'],ACTOR);self.assertEqual(b['state_after']['actor'],ACTOR+1)
 def test_quote_and_metadata_do_not_modify_original_capture(self):
  path=Path(supply.__file__).parent/supply.SOURCE;before=path.read_bytes();state=supply.initial_state(ACTOR)
  for i in range(1,11):state=buy(state,token=i)['state_after']
  self.assertEqual(path.read_bytes(),before);self.assertEqual(hashlib.sha256(before).hexdigest(),supply.SOURCE_SHA256)

if __name__=='__main__':unittest.main()
