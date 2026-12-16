"""Pure exact original vitality-medicine quote, for the parent's atomic transaction.

No script eval, item creation, resource patch, save or process access. The caller
supplies already advanced vitality and authoritative calendar period keys. The
raw resource CD length is in the native CD manager's millisecond domain; this
adapter explicitly receives that unit decision from the coordinator.
"""
from pathlib import Path
from copy import deepcopy
import json,math,re

PATH=Path(__file__).resolve().parent/'static/identity/identity_vitality_items_catalog.json'
class VitalityItemError(ValueError):pass

def integer(v,lo,hi,name):
 if type(v)is not int or not lo<=v<=hi:raise VitalityItemError(name)
 return v

def initial_state():return dict(version=1,last_ms=0,counts={},cooldowns={})

def validate_state(state):
 if state=={}:return initial_state()
 if type(state)is not dict or set(state)!={'version','last_ms','counts','cooldowns'} or state['version']!=1:raise VitalityItemError('vitality_item_state')
 integer(state['last_ms'],0,2**63-1,'vitality_item_clock')
 if type(state['counts'])is not dict or type(state['cooldowns'])is not dict:raise VitalityItemError('vitality_item_counters')
 if len(state['counts'])>100 or len(state['cooldowns'])>100:raise VitalityItemError('vitality_item_state_bounds')
 for k,v in state['cooldowns'].items():
  if not isinstance(k,str)or not k.isdecimal():raise VitalityItemError('vitality_item_cooldown_key')
  integer(v,0,2**63-1,'vitality_item_cooldown')
 for k,v in state['counts'].items():
  if not isinstance(k,str)or not k.isdecimal()or type(v)is not dict or set(v)!={'day_key','week_key','day_count','week_count'}:raise VitalityItemError('vitality_item_count_entry')
  for field in ('day_key','week_key'):
   if not isinstance(v[field],str)or len(v[field])>100:raise VitalityItemError('vitality_item_period')
  for field in ('day_count','week_count'):integer(v[field],0,2**31-1,'vitality_item_count')
 return deepcopy(state)

class Catalog:
 def __init__(self,path=PATH):
  self.data=json.loads(Path(path).read_text(encoding='utf-8'))
  if self.data.get('schema')!='original-vitality-medicine-catalog-v1':raise VitalityItemError('vitality_item_catalog')
 def row(self,tid):
  try:return deepcopy(self.data['items'][str(tid)])
  except KeyError:raise VitalityItemError('not_original_vitality_medicine')from None

def quote_use(activity,role,item,request,*,now_ms,vitality_current,vitality_max,limits,periods,cd_unit_ms,catalog=None):
 """Return consumes/vitality_restore plus after for activities['vitality_items'].

 limits keyed by original count-limit ID must come from native current table.
 periods keyed by the same ID provide exact authoritative day/week window keys;
 timezone/reset interpretation belongs to the caller, never the host timezone.
 """
 old=validate_state(activity);now_ms=integer(now_ms,0,2**63-1,'vitality_item_time')
 if now_ms<old['last_ms']:raise VitalityItemError('vitality_item_clock_rollback')
 current=integer(vitality_current,0,2**31-1,'vitality_item_current');maximum=integer(vitality_max,0,2**31-1,'vitality_item_maximum')
 if current>=maximum:raise VitalityItemError('vitality_full')
 if type(request)is not dict or set(request)-{'amount','target_type','reward'}:raise VitalityItemError('vitality_item_request')
 if request.get('amount')!=1 or type(request.get('amount'))is not int or request.get('target_type')!=0 or request.get('reward')not in(0,False):raise VitalityItemError('vitality_item_single_self_use')
 if type(item)is not dict:raise VitalityItemError('vitality_item_record')
 tid=integer(item.get('template_id'),1,2**32-1,'vitality_item_template');row=(catalog or Catalog()).row(tid)
 if not row.get('qualifications_verified'):raise VitalityItemError('vitality_item_qualifications_unverified')
 level=integer(role.get('level'),1,200,'vitality_item_level')
 if level<row['level_min']or row['level_max']and level>row['level_max']:raise VitalityItemError('vitality_item_level_lacking')
 # These exact nine rows are available only after native proof of unrestricted
 # career and sex vectors. Restricted future rows need their own native gate.
 if row['martial_art_demand']!=[-1]or row['job_demand']or sorted(row['sex_demand'])!=[1,2,3]:raise VitalityItemError('unsupported_vitality_item_qualification')
 if integer(item.get('container'),0,255,'vitality_item_container')!=2:raise VitalityItemError('vitality_item_not_in_bag')
 slot=integer(item.get('slot'),0,65535,'vitality_item_slot');stock=integer(item.get('count'),1,65535,'vitality_item_stock');uid=integer(item.get('uid'),1,2**64-1,'vitality_item_uid')
 if cd_unit_ms!=1 or type(cd_unit_ms)is not int:raise VitalityItemError('explicit_native_cd_milliseconds_required')
 cd=row['fCDLength']
 if type(cd)not in(int,float)or not math.isfinite(cd)or not 0<=cd<=3600000:raise VitalityItemError('vitality_item_cd_resource')
 if now_ms<old['cooldowns'].get(str(tid),0):raise VitalityItemError('vitality_item_cooldown')
 after=deepcopy(old);limit_id=row['count_limit_id']
 if limit_id:
  limit=limits.get(str(limit_id));period=periods.get(str(limit_id))
  if type(limit)is not dict or not limit.get('native_verified')or type(period)is not dict:raise VitalityItemError('vitality_item_original_limit_required')
  entry=after['counts'].get(str(limit_id),dict(day_key='',week_key='',day_count=0,week_count=0))
  for label in ('day','week'):
   cap=integer(limit.get(label+'_limit'),-1,2**31-1,'vitality_item_limit');key=period.get(label)
   if not isinstance(key,str)or not 1<=len(key)<=100:raise VitalityItemError('vitality_item_limit_period_required')
   if entry[label+'_key']!=key:entry[label+'_key']=key;entry[label+'_count']=0
   if cap>=0 and entry[label+'_count']>=cap:raise VitalityItemError('vitality_item_'+label+'_limit')
   entry[label+'_count']+=1
  after['counts'][str(limit_id)]=entry
 after['last_ms']=now_ms;after['cooldowns'][str(tid)]=now_ms+math.ceil(cd)
 consume=dict(container=2,slot=slot,template_id=tid,amount=1,expected_amount=stock,uid=uid)
 if 'flags'in item:consume['expected_flags']=integer(item['flags'],0,255,'vitality_item_flags')
 return dict(activity='vitality_items',expected_activity=deepcopy(activity),after=after,consumes=[consume],grants=[],
   vitality_restore=row['restore_amount'],vitality_cost=0,before_vitality=current,after_vitality=min(maximum,current+row['restore_amount']),
   count_limit_id=limit_id,cooldown_ms=math.ceil(cd),source=row['source'])


def period_keys(now,limit):
 """Original item-count reset windows, epoch seconds and fixed UTC+8.

 Native2478200 adds28800, treats resource week_day0 as1(Monday), normalizes
 C tm_wday Sunday0 to7, and picks the configured weekday/hour/minute. The last
 I32 week_minute at+1C is independently read at247823F. Keys identify the latest
 inclusive reset boundary, equivalent to native next-reset comparisons.
 """
 from datetime import datetime,timedelta,timezone
 now=integer(now,0,2**32-1,'vitality_item_period_time')
 if type(limit)is not dict or not limit.get('native_verified'):raise VitalityItemError('vitality_item_original_limit_required')
 hour=integer(limit.get('day_hour'),0,23,'vitality_item_day_hour');minute=integer(limit.get('day_minute'),0,59,'vitality_item_day_minute')
 week_day=integer(limit.get('week_day'),0,7,'vitality_item_week_day')or 1
 week_hour=integer(limit.get('week_hour'),0,23,'vitality_item_week_hour');week_minute=integer(limit.get('week_minute'),0,59,'vitality_item_week_minute')
 zone=timezone(timedelta(hours=8));local=datetime.fromtimestamp(now,zone)
 day=local.replace(hour=hour,minute=minute,second=0,microsecond=0)
 if day>local:day-=timedelta(days=1)
 week=local.replace(hour=week_hour,minute=week_minute,second=0,microsecond=0)-timedelta(days=(local.isoweekday()-week_day)%7)
 if week>local:week-=timedelta(days=7)
 return {'day':str(int(day.timestamp())),'week':str(int(week.timestamp()))}
