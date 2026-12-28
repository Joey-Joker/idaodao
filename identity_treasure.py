"""Detached original solo digging rules and explicit local transaction proposals.

The client has scanning/digging entry points and the original server reward row,
but twelve referenced drop groups are absent from the retained/current client.
No replacement loot, deleted encounter branch, or inferred experience is granted.
Resolvers must return a complete verified outcome before any cost can commit.
All state/bag/vitality/world changes remain the caller's one atomic transaction.
"""
from copy import deepcopy
import hashlib,json,math,os
from identity_treasure_catalog import TreasureRuleError,catalog
from identity_fishing_regions import RegionCatalog

POLICY_ID='offline-original-region-weighted-single-treasure-v1'
SKILL_ACTIONS={900403:'dig',**{i:'nearby_scan'for i in range(910006,910011)}}

def _int(v,name,lo=0,hi=2**31-1):
    if type(v)is not int or not lo<=v<=hi:raise TreasureRuleError('invalid_'+name)
    return v

def _position(p):
    if not isinstance(p,(list,tuple))or len(p)!=3 or any(type(v)not in(int,float)or not math.isfinite(v)for v in p):
        raise TreasureRuleError('invalid_treasure_position')
    return tuple(p)

def _digest(v):
    return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()

def validate_treasure(value):
    """Canonical saved progress, with no float values or integer map keys."""
    if not isinstance(value,dict)or set(value)-{'day','daily_count','revision','completed'}:
        raise TreasureRuleError('invalid_treasure_state')
    out={k:_int(value.get(k,0),k)for k in ('day','daily_count','revision')}
    completed=value.get('completed',{})
    if not isinstance(completed,dict)or len(completed)>4096:raise TreasureRuleError('invalid_treasure_receipts')
    out['completed']={}
    for key,val in completed.items():
        if type(key)is not str or not 1<=len(key)<=160 or type(val)is not int or val<0:
            raise TreasureRuleError('invalid_treasure_receipt')
        out['completed'][key]=val
    return out

def make_point(*,point_id,map_id,instance_id,scene_generation,region_id,position,
               created,expires,ticket,navigation_verified,region_catalog=None,catalog_data=None):
    """Validate a caller-placed point inside an actual original solo region.

    Placement/scheduling are explicitly local. Area geometry is not proof of
    navigable ground: the caller must separately verify navigation. A ticket is
    server-owned/frozen at creation, never selected by an incoming packet.
    """
    c=catalog_data or catalog();g=region_catalog or RegionCatalog()
    if type(point_id)is not str or not 1<=len(point_id)<=160:raise TreasureRuleError('invalid_point_id')
    for key,val in [('map',map_id),('instance',instance_id),('generation',scene_generation),('region',region_id),
                    ('created',created),('expires',expires),('ticket',ticket)]:_int(val,key,hi=2**63-1)
    if type(navigation_verified)is not bool or not navigation_verified:raise TreasureRuleError('unverified_treasure_ground')
    original=[r for r in c.regions(map_id)if int(r['iTreasureRegionID'])==region_id]
    if len(original)!=1 or not g.contains(map_id,region_id,_position(position)):
        raise TreasureRuleError('not_original_solo_treasure_region')
    if not created<expires or expires-created>int(c.spawn(map_id)['iMaxExistTime']):
        raise TreasureRuleError('invalid_treasure_lifetime')
    return dict(id=point_id,map_id=map_id,instance_id=instance_id,scene_generation=scene_generation,
        region_id=region_id,district_id=int(original[0]['iDistrictID']),position=list(position),
        created=created,expires=expires,ticket=ticket,navigation_verified=True)

def validate_context(context):
    for key in ('actor','map_id','instance_id','scene_generation','now','day','actor_level','skill_level'):
        _int(context.get(key),key,hi=2**63-1)
    if context.get('alive')is not True:raise TreasureRuleError('actor_not_alive')
    if context.get('identity_unlocked')is not True:raise TreasureRuleError('youxia_identity_required')
    _position(context.get('position'))

def quote_cost(command,inventory,*,vitality_current,catalog_data=None):
    """4807 exact selected shovel slot; original300 vitality per batch unit.

    This validates costs only and cannot authorize a reward or a completed dig.
    Inventory rows: container,slot,uid,template_id,count. Normal bag is2.
    """
    c=catalog_data or catalog();count=_int(command.get('count'),'dig_count',1,255)
    slot=_int(command.get('bag_slot'),'bag_slot',0,463)
    rows=[r for r in inventory if r.get('container')==2 and r.get('slot')==slot]
    if len(rows)!=1:raise TreasureRuleError('missing_or_ambiguous_shovel_slot')
    row=rows[0]
    allowed=[int(n)for n in c.config['wabao_item_ids'].split(';')if n]
    if os.environ.get('TD_FAST_MOVEMENT')=='1' and 2100125 not in allowed:
        allowed.append(2100125)
    if row.get('template_id')not in allowed:raise TreasureRuleError('not_original_digging_tool')
    _int(row.get('count'),'inventory_count',1);_int(row.get('uid'),'inventory_uid',1,2**64-1)
    candidates=[row]+sorted([r for r in inventory if r.get('container')==2 and r.get('template_id')==row['template_id']and r.get('slot')!=slot],key=lambda r:r['slot'])
    slots=set();uids=set();remaining=count;consumes=[]
    for r in candidates:
        _int(r.get('slot'),'bag_slot',0,463);_int(r.get('count'),'inventory_count',1);_int(r.get('uid'),'inventory_uid',1,2**64-1)
        if r['slot']in slots or r['uid']in uids:raise TreasureRuleError('duplicate_shovel_instance')
        slots.add(r['slot']);uids.add(r['uid'])
        take=min(remaining,r['count']);remaining-=take
        if take:consumes.append(dict(container=2,slot=r['slot'],uid=r['uid'],template_id=r['template_id'],amount=take,expected_count=r['count']))
    if remaining:raise TreasureRuleError('insufficient_shovels')
    cost=int(c.practice()['nHuoliCost'])*count
    if _int(vitality_current,'vitality')<cost:raise TreasureRuleError('insufficient_vitality')
    return dict(vitality_cost=cost,consumes=consumes,practice_gain=int(c.practice()['nPracticeInc'])*count)

def original_reward(context,ticket,*,catalog_data=None):
    c=catalog_data or catalog()
    row=c.reward(context['map_id'],context['actor_level'],context['skill_level'],team_count=1)
    return dict(row_id=int(row['iUniqueId']),branches=c.branches(row),
                selected=c.select_branch(row,ticket),reward_yuanqi=int(row['iRewardYuanqi']))

def quote_point_dig(state,command,context,inventory,points,*,vitality_current,
                    resolve_branch=None,region_catalog=None,catalog_data=None):
    """Local point-based reconstruction, not an assertion4807 needs a map point.

    Pass one frozen point for each requested shovel. The legacy900403 skill can
    call this with count1; its cost must not also be charged by the skill layer.
    resolve_branch receives exact selected original branch/context and returns
    {verified:True, source_id:nonemptystr, grants:[], encounters:[]} or None.
    Unknown branch outcomes reject the entire batch before charging anything.
    Never reroll the point ticket after a missing resolver result.
    """
    c=catalog_data or catalog();g=region_catalog or RegionCatalog();validate_context(context)
    before=validate_treasure(state);after=deepcopy(before)
    if context['day']<before['day']:raise TreasureRuleError('treasure_clock_reversed')
    if any(stamp>context['now']for stamp in before['completed'].values()):raise TreasureRuleError('treasure_clock_reversed')
    if context['day']!=before['day']:after.update(day=context['day'],daily_count=0)
    # Retain receipts across midnight while any original point could still live.
    # A point cannot outlive iMaxExistTime; older receipts may then be discarded.
    max_life=int(c.spawn(context['map_id'])['iMaxExistTime'])
    after['completed']={key:stamp for key,stamp in after['completed'].items()if context['now']-stamp<=max_life}
    cost=quote_cost(command,inventory,vitality_current=vitality_current,catalog_data=c)
    tool=c.data['tools'][str(cost['consumes'][0]['template_id'])]
    if context['actor_level']<int(tool['level_min']):raise TreasureRuleError('shovel_level_requirement')
    count=command['count']
    if len(points)!=count or len({r['id']for r in points})!=count:raise TreasureRuleError('treasure_batch_point_count')
    if after['daily_count']+count>int(c.config['iNormalDailyCount']):raise TreasureRuleError('treasure_daily_limit')
    outcomes=[];source_points=[];grants=[];encounters=[];gaps=[]
    for raw in points:
        # Revalidate original membership, including caller's ground proof.
        point=make_point(point_id=raw['id'],map_id=raw['map_id'],instance_id=raw['instance_id'],
            scene_generation=raw['scene_generation'],region_id=raw['region_id'],position=raw['position'],
            created=raw['created'],expires=raw['expires'],ticket=raw['ticket'],navigation_verified=raw['navigation_verified'],
            region_catalog=g,catalog_data=c)
        if any(point[k]!=context[k]for k in ('map_id','instance_id','scene_generation')):
            raise TreasureRuleError('treasure_scene_mismatch')
        if not point['created']<=context['now']<point['expires']:raise TreasureRuleError('treasure_point_expired')
        if point['id']in after['completed']:raise TreasureRuleError('treasure_already_completed')
        a,b=_position(context['position']),_position(point['position'])
        if math.hypot(a[0]-b[0],a[1]-b[1])>int(c.config['iDigDistance']):raise TreasureRuleError('treasure_out_of_range')
        reward=original_reward(context,point['ticket'],catalog_data=c)
        resolved=resolve_branch(deepcopy(reward['selected']),deepcopy(context))if resolve_branch else None
        if not isinstance(resolved,dict)or resolved.get('verified')is not True or not isinstance(resolved.get('source_id'),str)or not resolved['source_id']:
            gaps.append(dict(point_id=point['id'],branch=reward['selected'],reason='missing_verified_original_reward_resolver'))
        else:
            for grant in resolved.get('grants',[]):
                _int(grant.get('template_id'),'grant_template',1);_int(grant.get('amount'),'grant_amount',1)
                if type(grant.get('bound'))is not bool:raise TreasureRuleError('unverified_reward_binding')
                grants.append(deepcopy(grant))
            encounters.extend(deepcopy(resolved.get('encounters',[])))
        outcomes.append(dict(point_id=point['id'],original=reward,resolved=deepcopy(resolved)))
        source_points.append(point)
        after['completed'][point['id']]=context['now']
    after['daily_count']+=count;after['revision']+=1
    return dict(policy_id=POLICY_ID,committable=not gaps,gaps=gaps,state_before=before,state_after=after,
        state_sha256=_digest(before),points_sha256=_digest(source_points),points=source_points,
        context={k:context[k]for k in ('actor','map_id','instance_id','scene_generation','day','actor_level','skill_level')},
        **cost,grants=grants if not gaps else [],encounters=encounters if not gaps else [],
        outcomes=outcomes,identity_exp=None,money_award=None,
        missing_semantics=['Original server identity experience/money conversion requires separate verified policy.'])

def apply_quote(state,quote,context,points):
    """Pure CAS; caller must atomically check bag/vitality/world plus this state."""
    validate_context(context)
    if quote.get('policy_id')!=POLICY_ID or quote.get('committable')is not True:
        raise TreasureRuleError('unresolved_treasure_quote')
    if _digest(validate_treasure(state))!=quote['state_sha256']:raise TreasureRuleError('stale_treasure_state')
    if any(context.get(k)!=v for k,v in quote['context'].items()):raise TreasureRuleError('stale_treasure_context')
    if _digest(points)!=quote['points_sha256']:raise TreasureRuleError('stale_treasure_points')
    if any(not p['created']<=context['now']<p['expires']for p in points):raise TreasureRuleError('treasure_point_expired')
    a=_position(context['position']);distance=int(catalog().config['iDigDistance'])
    if any(math.hypot(a[0]-p['position'][0],a[1]-p['position'][1])>distance for p in points):raise TreasureRuleError('treasure_out_of_range')
    return validate_treasure(quote['state_after'])

def nearby_points(context,points,*,catalog_data=None):
    """910006..10 original8,000-unit ScanTreasureNearby selection; no costs.

    Returns all original point candidates. No fabricated direction enum is sent.
    Map/point packet timing and the buff3125 animation remain runtime concerns.
    """
    validate_context(context);_ = catalog_data or catalog();a=_position(context['position'])
    return tuple(deepcopy(p)for p in points if all(p[k]==context[k]for k in ('map_id','instance_id','scene_generation'))
        and p['created']<=context['now']<p['expires']and math.hypot(a[0]-p['position'][0],a[1]-p['position'][1])<=8000)
