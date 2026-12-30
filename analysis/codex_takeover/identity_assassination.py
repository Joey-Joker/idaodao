"""Original NPC assassination sources with approved, bounded offline policies.

Roster/quota, duration unit, five-field composition and direct wallet delivery
are LOCAL reconstruction. Original source targets/costs/items are unchanged.
Only an owned combat HP0 receipt can authorize a reward.
"""
from copy import deepcopy
from decimal import Decimal,InvalidOperation
import hashlib,json,math
from cultivation_state import validate_json
from identity_assassination_catalog import catalog
from identity_member_benefits import MULTIPLES

POLICY='offline-original-npc-assassination-v1'
COMPOSITION='offline-assassin-actor-base-times-five-original-coefficients-v1'
DAILY_LIMIT=15
SCALED=('nMAX_HP','nWAIGONG_ATK_MIN','nWAIGONG_ATK_MAX','nNEIGONG_ATK_MIN','nNEIGONG_ATK_MAX')

def _n(v,name,lo=0,hi=2**63-1):
    if type(v)is not int or not lo<=v<=hi:raise ValueError('assassination invalid '+name)
    return v
def _text(v,name):
    if type(v)is not str or not 1<=len(v)<=128:raise ValueError('assassination invalid '+name)
    return v
def day(now):return (_n(now,'time')+28800)//86400
def initial_state():return dict(day=0,daily_used=0,revision=0,active={},completed={})

def validate_state(value):
    validate_json(value)
    if type(value)is not dict or set(value)!=set(initial_state()):raise ValueError('assassination state schema')
    for k in('day','revision'):_n(value[k],k)
    _n(value['daily_used'],'daily used',0,DAILY_LIMIT)
    if type(value['completed'])is not dict or len(value['completed'])>4096:raise ValueError('assassination receipt limit')
    for token,r in value['completed'].items():
        _text(token,'receipt');_n(r['at'],'receipt time')
        if set(r)!={'at','outcome','serial'}or r['outcome']not in('success','giveup','expired','context_lost','restart'):
            raise ValueError('assassination receipt schema')
        _n(r['serial'],'receipt serial',1,2**64-1)
    a=value['active']
    if a:
        fields={'token','serial','owner','scene','map_id','generation','task_id','target_index','target_rid','template_id',
            'level','started','expires','mode','hp','dingli','death_receipt','cast_receipts','policy_id','session'}
        if type(a)is not dict or set(a)not in(fields,fields|{'member_multiple'})or a['policy_id']!=POLICY:raise ValueError('assassination active schema')
        multiple=a.get('member_multiple',1)
        if type(multiple)is not int or multiple not in MULTIPLES:raise ValueError('assassination member multiple')
        for k in('token','scene','session'):_text(a[k],k)
        if a['token']in value['completed']:raise ValueError('assassination active receipt already settled')
        for k in('serial','owner','map_id','generation','task_id','target_rid','template_id','level','started','expires'):_n(a[k],k,1,2**64-1)
        if ((a['owner']>>48)&15)!=1 or ((a['target_rid']>>48)&15)!=2 or type(a['mode'])is not bool:
            raise ValueError('assassination unit/mode')
        if a['expires']<=a['started']or a['death_receipt']not in('',f"{a['scene']}:{a['target_rid']}:{a['generation']}"):
            raise ValueError('assassination duration/death identity')
        task=catalog().task(a['task_id']);_n(a['target_index'],'target index',0,len(task['targets'])-1);t=task['targets'][a['target_index']]
        if(t['map_id']!=a['map_id']or t['template_id']!=a['template_id']or a['expires']-a['started']!=int(task['original']['Last_time'])*3600):
            raise ValueError('assassination original target/duration mismatch')
        d=compose(a['template_id'],a['level'])
        for key,maximum in(('hp',d['hp']),('dingli',int(d['attributes'].get('nMAX_DINGLI',0)))):
            p=a[key]
            if type(p)is not list or len(p)!=2 or p[1]!=maximum:raise ValueError('assassination original pool')
            _n(p[0],key,0,maximum)
        if bool(a['death_receipt'])!=(a['hp'][0]==0):raise ValueError('assassination death proof/pool')
        if type(a['cast_receipts'])is not list or len(a['cast_receipts'])>512 or len(set(a['cast_receipts']))!=len(a['cast_receipts']):
            raise ValueError('assassination cast receipts')
        for r in a['cast_receipts']:_text(r,'cast receipt')
    elif type(a)is not dict:raise ValueError('assassination active map')
    return deepcopy(value)

def compose(npc_id,level):
    _n(level,'actor level',31,200);npc=catalog().original_npc(npc_id);original=npc['attributes']
    if original.get('nLevel')!='-1':raise ValueError('assassination original dynamic level required')
    tid=int(original['nTmplID']);base=catalog().base(tid,level);attrs=deepcopy(base['attributes'])
    for k in SCALED:
        try:coefficient=Decimal(original.get(k,'-1'))
        except InvalidOperation:raise ValueError('assassination original multiplier')from None
        if not coefficient.is_finite()or coefficient< -1:raise ValueError('assassination invalid multiplier')
        if coefficient>=0:attrs[k]=int(Decimal(str(attrs[k]))*coefficient)
        _n(attrs[k],k,0,2**31-1)
    if not attrs['nMAX_HP']:raise ValueError('assassination positive HP required')
    attrs.update(dwNpcID=npc_id,nTmplID=0,nLevel=level,nINIT_HP=attrs['nMAX_HP'])
    return dict(npc_id=npc_id,level=level,hp=attrs['nMAX_HP'],name=original.get('szName',''),camp=int(original['dwGang']),
        nature=int(original['dwAttitude']),attributes=attrs,resource_verified=True,
        original_definition=npc,source=dict(npc_property_sha256=npc['sha256'],template_row_sha256=base['raw_sha256']),
        composition_policy=COMPOSITION,official_formula_recovered=False)

def _current(state,now):
    out=validate_state(state);d=day(now)
    if d<out['day']:raise ValueError('assassination clock rollback')
    if d!=out['day']:out.update(day=d,daily_used=0)
    return out

def offer_serial(state,actor,task_id,now):
    s=_current(state,now)
    raw=f'{POLICY}:{actor}:{s["day"]}:{s["daily_used"]}:{task_id}'.encode()
    return int.from_bytes(hashlib.sha256(raw).digest()[:8],'big')or 1

def offers(state,actor,level,map_id,now):
    s=_current(state,now)
    if s['daily_used']>=DAILY_LIMIT:return []
    return [dict(serial=offer_serial(s,actor,r['task']['task_id'],now),task=r['task'],level=r['level_segment'])
        for r in catalog().eligible(level,map_id=map_id)]

def find_offer(state,actor,level,map_id,serial,now):
    matches=[r for r in offers(state,actor,level,map_id,now)if r['serial']==serial]
    if len(matches)!=1:raise ValueError('assassination offer stale or unavailable')
    return matches[0]

def terms(task_id,level,member_multiple=1):
    if type(member_multiple)is not int or member_multiple not in MULTIPLES:raise ValueError('assassination member multiple')
    row=catalog().level_row(task_id,level);materials=[];grants=[]
    tid=int(row.get('Need_item_id','0'));count=int(row.get('Need_item_num','0'))
    if bool(tid)!=bool(count):raise ValueError('assassination original material mismatch')
    if tid:materials.append(dict(template_id=tid,count=count*member_multiple))
    tid=int(row.get('Reward_item_id','0'));count=int(row.get('Reward_item_num','0'))
    if bool(tid)!=bool(count):raise ValueError('assassination original item award mismatch')
    if tid:
        if row.get('Bound')not in('true','false'):raise ValueError('assassination original award binding')
        grants.append(dict(template_id=tid,amount=count*member_multiple,flags=int(row['Bound']=='true')))
    fee=int(row['Fee'])
    if fee:raise ValueError('nonzero original assassination fee domain unrecovered')
    return dict(template_costs=materials,grants=grants,
        wallet_grants=dict(silver=int(row.get('Reward','0'))*member_multiple,bound_silver=int(row.get('BindReward','0'))*member_multiple),
        metadata=dict(wallet_delivery='offline-direct-original-reward-fields-not-mail',fee=fee,member_multiple=member_multiple))

def quote_accept(state,*,owner,level,map_id,scene,serial,now,token,target_index,target_rid,session,member_multiple=1):
    s=_current(state,now)
    if s['active']:raise ValueError('one owned assassination at a time')
    if len(s['completed'])>=4096:raise ValueError('assassination durable history full')
    _text(token,'token');_text(scene,'scene');_text(session,'session')
    offer=find_offer(s,owner,level,map_id,serial,now);task=offer['task'];_n(target_index,'target index',0,len(task['targets'])-1)
    t=task['targets'][target_index];d=compose(t['template_id'],level)
    s['active']=dict(token=token,serial=serial,owner=owner,scene=scene,map_id=map_id,generation=1,task_id=task['task_id'],
        target_index=target_index,target_rid=target_rid,template_id=t['template_id'],level=level,started=now,
        expires=now+int(task['original']['Last_time'])*3600,mode=False,hp=[d['hp']]*2,
        dingli=[int(d['attributes'].get('nMAX_DINGLI',0))]*2,death_receipt='',cast_receipts=[],policy_id=POLICY,session=session,member_multiple=member_multiple)
    s['daily_used']+=1;s['revision']+=1;validate_state(s)
    return dict(state_after=s,template_costs=terms(task['task_id'],level,member_multiple)['template_costs'],metadata=dict(policy=POLICY))

def finish(state,now,outcome):
    s=validate_state(state);a=s['active']
    if not a:raise ValueError('assassination not accepted')
    _n(now,'finish time')
    if outcome=='success':
        if not a['mode']or not a['death_receipt']or a['hp'][0]!=0 or now>=a['expires']:
            raise ValueError('authoritative owned assassination death required')
    elif outcome not in('giveup','expired','context_lost','restart'):raise ValueError('assassination finish outcome')
    if a['token']in s['completed']:raise ValueError('assassination duplicate settlement')
    s['completed'][a['token']]=dict(at=now,outcome=outcome,serial=a['serial']);s['active']={};s['revision']+=1
    result=dict(state_after=s,grants=[],wallet_grants={},serial=a['serial'],target=a['target_rid'])
    if outcome=='success':result.update({k:v for k,v in terms(a['task_id'],a['level'],a.get('member_multiple',1)).items()if k in('grants','wallet_grants','metadata')})
    validate_state(s);return result
