"""Pure vitality state using the recovered native getter's recovery algorithm.

No save access, clock reads, packet sends or default recovery grants. Caller
supplies server epoch seconds and explicit continuous parameters. Schedule is
an ordered sequence of (seconds_of_day, literal_native_amount) pairs; its rate
is NEVER converted to a percentage here. All modern game dates use explicit
Asia/Shanghai UTC+08:00, independent of the host's timezone/tzdata installation.

Daily projection intentionally retains the native getter's limited day slicing,
including its signed division toward zero. It is client-consistent local
recovery, not a claim to have reconstructed the missing official server's
arbitrary offline catch-up. Service transaction protection additionally rejects
clock rollback rather than rewinding the persisted anchor and granting twice.
"""
from datetime import datetime,timedelta,timezone
from functools import lru_cache
import json
from pathlib import Path

UINT32_MAX=2**32-1
INT32_MAX=2**31-1
SHANGHAI=timezone(timedelta(hours=8),name='Asia/Shanghai')
FIELDS=frozenset(('current','maximum','next_restore','last_update','restore_sec','restore_count'))
HERE=Path(__file__).resolve().parent

class VitalityStateError(ValueError):pass
class VitalityInsufficient(VitalityStateError):pass

def _integer(value,name,maximum=INT32_MAX):
    if type(value) is not int or not 0<=value<=maximum:raise VitalityStateError('invalid vitality '+name)
    return value

def validate(state,*,expected_maximum=None):
    """Return a private exact six-field snapshot; do not silently repair saves."""
    if type(state) is not dict or set(state)!=FIELDS:raise VitalityStateError('invalid vitality state fields')
    out=dict(state)
    for key,value in out.items():_integer(value,key,UINT32_MAX if key in ('next_restore','last_update') else INT32_MAX)
    if out['current']>out['maximum']:raise VitalityStateError('vitality exceeds original maximum')
    if expected_maximum is not None:
        _integer(expected_maximum,'expected maximum')
        if out['maximum']!=expected_maximum:raise VitalityStateError('vitality maximum differs from resource')
    return out

@lru_cache(maxsize=1)
def _maxima():
    rows=json.loads((HERE/'static/attr_level_rows.json').read_text(encoding='utf-8'))
    careers=json.loads((HERE/'static/careers/career_skill_profiles.json').read_text(encoding='utf-8'))['careers']
    enums={row['career_id']:row['enum'] for row in careers}
    values={}
    for row in rows:
        raw=row['vitality_max'];value=int(raw)
        if str(value)!=raw or value<0 or value>INT32_MAX:raise VitalityStateError('noninteger original vitality maximum')
        key=(row['career'],int(row['level']))
        if key in values:raise VitalityStateError('duplicate original vitality maximum')
        values[key]=value
    return enums,values

def base_maximum(career,level):
    """Select the original per-career/level base cap without unowned bonuses."""
    _integer(career,'career');_integer(level,'level')
    enums,values=_maxima()
    if career not in enums or (enums[career],level) not in values:raise VitalityStateError('missing original vitality maximum')
    return values[(enums[career],level)]

def _future(now,seconds):
    value=now+seconds
    if value>UINT32_MAX:raise VitalityStateError('vitality clock exceeds original32-bit epoch')
    return value

def initialize(career,level,now,*,current,restore_sec,restore_count):
    """Explicit caller chooses initial current; no automatic login refill.

    Continuous defaults are deliberately mandatory until original source is
    recovered. Passing zeros explicitly disables that branch of native recovery.
    """
    _integer(now,'now',UINT32_MAX)
    state=validate(dict(current=current,maximum=base_maximum(career,level),
                        next_restore=UINT32_MAX,last_update=now,
                        restore_sec=restore_sec,restore_count=restore_count))
    if state['restore_sec']>0 and state['current']<state['maximum']:
        state['next_restore']=_future(now,state['restore_sec'])
    return state

def validate_schedule(schedule):
    if type(schedule) not in (tuple,list):raise VitalityStateError('invalid vitality schedule')
    out=[]
    for pair in schedule:
        if type(pair) not in (tuple,list) or len(pair)!=2:raise VitalityStateError('invalid vitality schedule row')
        point,amount=pair
        _integer(point,'restore point',86399);_integer(amount,'scheduled amount')
        # Native1D9FD20 sums every matching row, including equal time points.
        out.append((point,amount))
    return tuple(out)

def _day_seconds(epoch):
    value=datetime.fromtimestamp(epoch,timezone.utc).astimezone(SHANGHAI)
    return value.hour*3600+value.minute*60+value.second

def _trunc_day_division(value):
    return (abs(value)//86400)*(-1 if value<0 else 1)

def _scheduled_native_amount(last_update,now,schedule):
    """Literal1E38850/1D9FD20/1D9FC54..CEF projection, including boundaries."""
    start=_day_seconds(last_update);end=_day_seconds(now)
    relation=_trunc_day_division(end-now+last_update)
    def interval(low,high):return sum(amount for point,amount in schedule if low<=point<high)
    if relation==0:return interval(start,end)
    return interval(start,86400)+interval(0,end)

def advance(state,now,schedule,*,expected_maximum=None):
    """Return new state; original arguments remain unchanged, rollback rejects.

    Epoch and schedule amounts are explicit. Native daily event interval is
    [start,end):a12:00:00 event is counted when end becomes12:00:01.
    """
    out=validate(state,expected_maximum=expected_maximum)
    _integer(now,'now',UINT32_MAX);schedule=validate_schedule(schedule)
    if now<out['last_update']:raise VitalityStateError('vitality clock rollback')
    if out['restore_sec']>0:
        point=out['next_restore'];period=out['restore_sec']
        if point==UINT32_MAX:
            if out['current']<out['maximum']:out['next_restore']=_future(now,period)
        elif point<=now:
            elapsed=now-point
            count=elapsed//period+1
            out['current']=min(out['maximum'],out['current']+count*out['restore_count'])
            out['next_restore']=(UINT32_MAX if out['current']>=out['maximum']
                                 else _future(now,period-elapsed%period))
    if now!=out['last_update']:
        if out['current']<out['maximum']:
            out['current']=min(out['maximum'],out['current']+_scheduled_native_amount(out['last_update'],now,schedule))
            if out['current']>=out['maximum']:out['next_restore']=UINT32_MAX
        out['last_update']=now
    return validate(out,expected_maximum=expected_maximum)

def consume(state,amount,now,schedule,*,expected_maximum=None):
    """Pure debit after due recovery; insufficient funds produce no new state.

    Caller commits this returned state with the SAME identity operation's
    inventory/currency/reward plan, never as a separate partial save.
    """
    _integer(amount,'cost')
    out=advance(state,now,schedule,expected_maximum=expected_maximum)
    if amount>out['current']:raise VitalityInsufficient('vitality not enough')
    out['current']-=amount
    if out['restore_sec']>0 and out['current']<out['maximum'] and out['next_restore']==UINT32_MAX:
        out['next_restore']=_future(now,out['restore_sec'])
    return validate(out,expected_maximum=expected_maximum)
