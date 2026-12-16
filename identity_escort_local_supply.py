"""Review-only local escort-flag purchase quote; NOT a live shop adapter.

User-selected5000 unbound game silver per flag, daily10 per role. The actual
shelf2225 is item2100103 barter40, NOT this local price. Shelf4156/shop4063's
original TianKui-coin offer is preserved. No source/drop/supply RULES changes,
inventory writes, packets, process access or automatic grants occur here.
"""
from pathlib import Path
from functools import lru_cache
import copy,hashlib,json,re
from cultivation_state import validate_json

POLICY='user-offline-escort-flag-silver5000-daily10-v1'
TEMPLATE_ID=10301022
LOCAL_SHELF_ID=2225
PRICE_SILVER=5000
DAILY_LIMIT=10
MAX_RECEIPTS=4096
DAY_SECONDS=86400
UTC8_SECONDS=28800
MAX_NOW=2**63-DAY_SECONDS-UTC8_SECONDS
SOURCE='static/identity/activity_resources_20261101_175115.json'
SOURCE_SHA256='cb758bb302aae711d558f298200c088d60721f785927dd2e2056fc4a1b32bea8'
RECEIPT=re.compile(r'id_[0-9a-f]{64}')
ROW_KEYS=frozenset(('count','at','day_utc8','purchased_before','purchased_after','silver_cost'))

class LocalSupplyError(ValueError):pass

def _int(value,lo=0,hi=2**63):
 if type(value)is not int or not lo<=value<hi:raise LocalSupplyError('escort local supply integer bounds')
 return value

def _receipt(value):
 if type(value)is not str or RECEIPT.fullmatch(value)is None:raise LocalSupplyError('actual identity purchase receipt required')
 return value

def day_utc8(now):return (_int(now,0,MAX_NOW)+UTC8_SECONDS)//DAY_SECONDS

def _refresh(day):return (day+1)*DAY_SECONDS-UTC8_SECONDS

@lru_cache(maxsize=1)
def _source():
 raw=(Path(__file__).resolve().parent/SOURCE).read_bytes()
 if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA256:raise LocalSupplyError('original175115 escort supply source SHA changed')
 doc=json.loads(raw);snap=doc['snapshot']['escort_supplies']
 if doc.get('read_only')is not True or doc.get('method')!='ReadProcessMemory'or snap['schema']!='original-escort-supply-resources-rpm-v1'or snap.get('currency_conversion_inferred')is not False:raise LocalSupplyError('original escort source provenance')
 normal=[r for r in snap['normal_items']['rows']if r['template_id']==TEMPLATE_ID]
 rows={r['source']['shelf_id']:r for r in snap['shelves']['rows']}
 if len(normal)!=1 or normal[0]['ext_param_type']!=0 or normal[0]['stack_limit']<DAILY_LIMIT:raise LocalSupplyError('original plain advanced escort flag item required')
 for row in [normal[0],rows[LOCAL_SHELF_ID],rows[4156]]:
  if hashlib.sha256(bytes.fromhex(row['raw'])).hexdigest()!=row['raw_sha256']:raise LocalSupplyError('original escort item/shelf row SHA changed')
 local=rows[LOCAL_SHELF_ID]['source'];other=rows[4156]['source']
 if(local['item_id']!=TEMPLATE_ID or local['shop_ids']!=[]or local['bound']!=1 or local['pack_num']!=1 or
    local['costs'][0]!={'money_type':7,'cost_param1':40,'price_param1':[],'cost_range':0,'cost_param2':[2100103]}):raise LocalSupplyError('original2225 barter40 source differs')
 if(other['item_id']!=TEMPLATE_ID or other['shop_ids']!=[4063]or other['costs'][0]['money_type']!=19 or other['costs'][0]['cost_param1']!=80):raise LocalSupplyError('original4156/4063 TianKui offer differs')
 return dict(source=SOURCE,source_sha256=SOURCE_SHA256,original_shelf=copy.deepcopy(local),
   untouched_shelf=copy.deepcopy(other),item_name=normal[0]['name'])

def metadata():
 source=_source()
 return dict(policy_id=POLICY,template_id=TEMPLATE_ID,local_shelf_id=LOCAL_SHELF_ID,
  price_silver=PRICE_SILVER,daily_limit=DAILY_LIMIT,utc_offset_seconds=UTC8_SECONDS,
  price_is_local=True,original_silver_price_recovered=False,ui_ready=False,production_enabled=False,
  host_min_level=61,source=copy.deepcopy(source),untouched_shelf_ids=[4156],untouched_shop_ids=[4063])

def initial_state(actor):
 return dict(version=1,policy_id=POLICY,source_sha256=SOURCE_SHA256,actor=_int(actor,1,2**64),
  last_now=0,day_utc8=-1,purchased=0,receipts={})

def validate_state(state,actor=None):
 validate_json(state)
 if type(state)is not dict or set(state)!=set(initial_state(1))or type(state['version'])is not int or state['version']!=1:raise LocalSupplyError('escort local supply state schema')
 owner=_int(state['actor'],1,2**64)
 if actor is not None and(type(actor)is not int or actor!=owner):raise LocalSupplyError('foreign escort local supply actor')
 if state['policy_id']!=POLICY or state['source_sha256']!=SOURCE_SHA256:raise LocalSupplyError('escort local supply policy/source changed')
 _int(state['last_now'],0,MAX_NOW);_int(state['day_utc8'],-1);_int(state['purchased'],0,DAILY_LIMIT+1)
 if type(state['receipts'])is not dict or len(state['receipts'])>MAX_RECEIPTS:raise LocalSupplyError('escort local supply receipt capacity')
 if state['day_utc8']==-1:
  if state['last_now']!=0 or state['purchased']!=0 or state['receipts']:raise LocalSupplyError('escort local supply initial day')
 elif day_utc8(state['last_now'])!=state['day_utc8']:raise LocalSupplyError('escort local supply saved day/clock mismatch')
 days={}
 for receipt,row in state['receipts'].items():
  _receipt(receipt)
  if type(row)is not dict or set(row)!=ROW_KEYS:raise LocalSupplyError('escort local supply receipt fields')
  _int(row['count'],1,DAILY_LIMIT+1);_int(row['at'],0,MAX_NOW);_int(row['day_utc8']);_int(row['silver_cost'])
  _int(row['purchased_before'],0,DAILY_LIMIT);_int(row['purchased_after'],1,DAILY_LIMIT+1)
  if(row['day_utc8']!=day_utc8(row['at'])or row['day_utc8']>state['day_utc8']or row['at']>state['last_now']or
     row['purchased_after']!=row['purchased_before']+row['count']or row['silver_cost']!=PRICE_SILVER*row['count']):raise LocalSupplyError('escort local supply receipt arithmetic/clock')
  days.setdefault(row['day_utc8'],[]).append(row)
 for day,rows in days.items():
  cursor=0;previous=-1
  for row in sorted(rows,key=lambda r:r['purchased_before']):
   if row['purchased_before']!=cursor or row['at']<previous:raise LocalSupplyError('escort local supply receipt sequence')
   cursor=row['purchased_after'];previous=row['at']
  if cursor>DAILY_LIMIT:raise LocalSupplyError('escort local supply historical daily limit')
  if day==state['day_utc8']and cursor!=state['purchased']:raise LocalSupplyError('escort local supply current count differs from receipts')
 if state['day_utc8']not in days and state['purchased']!=0:raise LocalSupplyError('escort local supply orphan daily count')
 return copy.deepcopy(state)

def quote_purchase(state,*,actor,now,count,receipt):
 """Pure CAS quote; host must atomically debit/grant/save before ACK.

 now is trusted epoch INTEGER SECONDS. Level61, actor alive/UI entitlement,
 actual wallet balance and bag delivery are checked by the future host/Tx.
 An old receipt across midnight advances the day but charges/grants nothing;
 changing its quantity is a collision. No ledger eviction or free recovery.
 """
 _source();_int(actor,1,2**64);before=validate_state(state,actor=actor);_int(now,0,MAX_NOW)
 _int(count,1,DAILY_LIMIT+1);_receipt(receipt)
 if now<before['last_now']:raise LocalSupplyError('escort local supply server clock rollback')
 old=before['receipts'].get(receipt)
 if old is not None and old['count']!=count:raise LocalSupplyError('escort local supply receipt quantity collision')
 after=copy.deepcopy(before);today=day_utc8(now)
 if today!=after['day_utc8']:after['day_utc8']=today;after['purchased']=0
 after['last_now']=now
 costs={};grants=[]
 if old is None:
  if len(after['receipts'])>=MAX_RECEIPTS:raise LocalSupplyError('escort local supply receipt ledger full; no eviction')
  if after['purchased']+count>DAILY_LIMIT:raise LocalSupplyError('escort local supply daily10 limit')
  prior=after['purchased'];after['purchased']+=count
  after['receipts'][receipt]=dict(count=count,at=now,day_utc8=today,purchased_before=prior,
    purchased_after=after['purchased'],silver_cost=PRICE_SILVER*count)
  costs={'silver':PRICE_SILVER*count};grants=[dict(template_id=TEMPLATE_ID,amount=count,flags=1)]
 validate_state(after,actor=actor)
 return dict(expected_state=copy.deepcopy(state),state_after=after,costs=costs,grants=grants,
  dayUTC8=today,remaining=DAILY_LIMIT-after['purchased'],next_refresh=_refresh(today),
  replayed=old is not None,purchase_receipt=copy.deepcopy(old if old is not None else after['receipts'][receipt]),
  policy_id=POLICY,source_sha256=SOURCE_SHA256,price_is_local=True,original_silver_price_recovered=False,
  production_enabled=False,ui_ready=False,packets=[])
