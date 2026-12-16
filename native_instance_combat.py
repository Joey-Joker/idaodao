"""Pure quotes for a bounded offline dungeon combat reconstruction.

No packets are sent and no live/saved state is changed. The explicit
``offline-original-coeff-linear-outer-inner-v1`` policy uses original per-skill
flat/factor/param data with current mean external/internal attack. This is NOT
the missing official damage/mitigation/crit/block engine or original boss AI.

Caller contract:
* Call player quotes only after the owning native skill handler accepts the
  cast and creates its real15F. Own actor/map, flow deduplication, MP/cooldown
  transactions, native status checks, timing, death and rewards stay upstream.
* profile adds ``actor_id`` to the fresh native_growth_profile result.
* visible_monsters is a bounded iterable or RID->dict of CURRENT visible enemy
  instances, not global NPC templates. Each dict has actor,template_id,enemy=True,
  hp=[current,maximum] (or hp=current,max_hp=maximum), position=(x,y,z,layer).
  position may also be an x/y/z/layer dict. All positions supplied here MUST be
  in the same physical world units, with resolved Z; no hidden Z factor exists.
  optional physical_position overrides position; visible/alive=False rejects.
* NPC dictionaries keep descriptor.original_definition.attributes for original
  attack values. Only the three captured basic skill choices are supported.
  next_attack_at is a monotonic deadline in seconds; quotes never update it.

Geometry is deliberately one explicitly selected enemy inside original scalar
reach and the same layer. Cone/area/line-of-sight, multi-phase lists, movement,
full AI numeric predicates and unnamed script operations are not reconstructed.
The returned expected_hp/expected_next_attack_at support an upstream atomic
compare-before-commit. A retried player flow MUST NOT apply this quote twice.
"""
from collections.abc import Mapping
from decimal import Decimal,InvalidOperation
from itertools import islice
import copy
from static.combat.damage_plans import (catalog,resolve_damage_source,local_raw_damage,
                                        UnsupportedCombatSource,LOCAL_POLICY)

BASIC_NPC_SKILLS={10105649:62105,10105653:61001,10105666:66601}
GEOMETRY_POLICY='single-selected-enemy-original-scalar-reach-v1'
INT32_MAX=2**31-1

class CombatRejected(ValueError):
    def __init__(self,code,message=None):
        self.code=code
        super().__init__(message or code)

def _int(value,label,minimum=0,maximum=INT32_MAX):
    if type(value) is not int or not minimum<=value<=maximum:
        raise CombatRejected('invalid_'+label)
    return value

def _actor(value,kind,label):
    if type(value) is not int or not 0<value<2**64 or ((value>>48)&15)!=kind:
        raise CombatRejected('invalid_'+label)
    return value

def _number(value,label):
    if type(value) not in (int,float,Decimal):raise CombatRejected('invalid_'+label)
    try:result=Decimal(str(value))
    except (InvalidOperation,ValueError):raise CombatRejected('invalid_'+label) from None
    if not result.is_finite():raise CombatRejected('invalid_'+label)
    return result

def _now(value):
    result=_number(value,'clock')
    if result<0 or result>Decimal('1e15'):raise CombatRejected('invalid_clock')
    return result

def _position(value):
    if isinstance(value,Mapping):value=tuple(value.get(k) for k in ('x','y','z','layer'))
    if not isinstance(value,(tuple,list)) or len(value)!=4:raise CombatRejected('position_unresolved')
    xyz=tuple(_number(v,'position') for v in value[:3]);layer=_int(value[3],'layer',0,255)
    if any(abs(v)>INT32_MAX for v in xyz):raise CombatRejected('invalid_position')
    return (*xyz,layer)

def _monster_position(monster):
    return _position(monster.get('physical_position',monster.get('position')))

def _hp(monster):
    value=monster.get('hp')
    if isinstance(value,(tuple,list)) and len(value)==2:current,maximum=value
    else:current,maximum=value,monster.get('max_hp')
    maximum=_int(maximum,'maximum_hp',1);current=_int(current,'current_hp',0,maximum)
    return current,maximum

def _enemy(monster):
    if not isinstance(monster,Mapping):raise CombatRejected('invalid_monster')
    _actor(monster.get('actor'),2,'monster_actor');_int(monster.get('template_id'),'template_id',1)
    if monster.get('enemy') is not True:raise CombatRejected('not_an_enemy')
    for key in ('visible','alive'):
        if key in monster and type(monster[key]) is not bool:raise CombatRejected('invalid_'+key)
        if monster.get(key) is False:raise CombatRejected('monster_'+('not_visible' if key=='visible' else 'dead'))

def _policy(policy):
    if policy!=LOCAL_POLICY:raise CombatRejected('unsupported_damage_policy')

def _profile(profile):
    if not isinstance(profile,Mapping):raise CombatRejected('invalid_profile')
    actor=_actor(profile.get('actor_id'),1,'player_actor')
    values=profile.get('fight')
    if not isinstance(values,(list,tuple)) or len(values)!=169:raise CombatRejected('invalid_fight_shape')
    for index in (0,2,3,7,8,91):_int(values[index],'fight_attribute')
    if values[0]<1 or values[2]>values[3] or values[7]>values[8]:raise CombatRejected('invalid_attack_range')
    return actor,values

def _reach(selection):
    if not isinstance(selection,Mapping):raise CombatRejected('selection_unavailable')
    minimum=_number(selection.get('distanceMin',0),'minimum_reach')
    maximum=_number(selection.get('distanceMax',0),'maximum_reach')
    radius=_number(selection.get('range',0),'selection_range')
    if min(minimum,maximum,radius)<0:raise CombatRejected('invalid_reach')
    # Targeted casts use their original cast distance; area radius is not a
    # substitute for target distance when an explicit maximum is present.
    upper=maximum if maximum>0 else radius
    if upper<=0 or minimum>upper:raise CombatRejected('selection_reach_unresolved')
    return minimum,upper

def _within(a,b,selection):
    minimum,maximum=_reach(selection)
    if a[3]!=b[3]:return False,None,minimum,maximum
    distance2=sum((x-y)**2 for x,y in zip(a[:3],b[:3]))
    return minimum**2<=distance2<=maximum**2,distance2,minimum,maximum

def _source(request,profile):
    spell=_int(request.get('spell_id'),'spell_id',1)
    skills=profile.get('skills')
    if not isinstance(skills,(tuple,list)) or spell not in skills:raise CombatRejected('skill_not_learned')
    try:plan=resolve_damage_source(spell)
    except UnsupportedCombatSource as error:
        # Existing offline entrance visual chooses one explicit declared child;
        # do not silently sum the whole original combo vector.
        child=profile.get('branches',{}).get(spell)
        node=catalog()['nodes'].get(str(spell),{})
        if type(child) is not int or child not in node.get('declared_subskills',[]):
            raise CombatRejected('unsupported_skill_source',str(error)) from error
        try:plan=resolve_damage_source(child)
        except UnsupportedCombatSource as nested:raise CombatRejected('unsupported_skill_source',str(nested)) from nested
        plan.update(request_skill=spell,branch_policy='existing-offline-explicit-declared-child',path=[spell,*plan['path']])
    return plan

def _visible_target(visible_monsters,target):
    if isinstance(visible_monsters,Mapping):
        if len(visible_monsters)>256:raise CombatRejected('monster_count_limit')
        rows=list(visible_monsters.values())
        if any(not isinstance(r,Mapping) or key!=r.get('actor') for key,r in visible_monsters.items()):
            raise CombatRejected('monster_identity_mismatch')
    else:
        try:rows=list(islice(iter(visible_monsters),257))
        except TypeError:raise CombatRejected('invalid_visible_monsters') from None
        if len(rows)>256:raise CombatRejected('monster_count_limit')
    actors=[]
    for row in rows:
        if not isinstance(row,Mapping):raise CombatRejected('invalid_monster')
        actors.append(_actor(row.get('actor'),2,'monster_actor'))
    if len(set(actors))!=len(actors):raise CombatRejected('duplicate_monster_identity')
    found=next((row for row in rows if row['actor']==target),None)
    if found is None:raise CombatRejected('target_not_visible')
    _enemy(found)
    return found

def _feedback(target,damage,current,maximum):
    return dict(event37=(target,damage,current,0),power_sync=dict(actor=target,powers={0:(current,maximum)}),
                unit_dead_actor=target if current==0 else None)

def _quote(kind,actor,target,plan,raw,current,maximum,now,minimum,maximum_reach,distance2,mp_cost):
    if raw<=0:raise CombatRejected('zero_damage')
    applied=min(raw,current);after=current-applied
    return dict(kind=kind,policy=LOCAL_POLICY,geometry_policy=GEOMETRY_POLICY,caster=actor,target=target,
      request_skill=plan['request_skill'],damage_skill=plan['damage_skill'],source=copy.deepcopy(plan),
      raw_damage=raw,damage=applied,expected_hp=(current,maximum),new_hp=(after,maximum),killed=after==0,
      mp_cost=mp_cost,quoted_at=float(now),minimum_reach=str(minimum),maximum_reach=str(maximum_reach),
      distance_squared=str(distance2),feedback=_feedback(target,applied,after,maximum))

def quote_player_attack(request,profile,visible_monsters,position,*,policy,now):
    """Quote one accepted player cast against its explicit selected NPC.

    No nearest-enemy fallback or guessed target_raw union interpretation. The
    caller validates original15F acceptance/actor/flow/status/MP and atomically
    applies only if expected_hp still matches. Native timing remains upstream.
    """
    _policy(policy);clock=_now(now);actor,stats=_profile(profile)
    if not isinstance(request,Mapping):raise CombatRejected('invalid_cast_request')
    target=_actor(request.get('selected_target_id'),2,'selected_target')
    plan=_source(request,profile);monster=_visible_target(visible_monsters,target)
    current,maximum=_hp(monster)
    if current==0:raise CombatRejected('monster_dead')
    player_position=_position(position);npc_position=_monster_position(monster)
    within,distance2,minimum,upper=_within(player_position,npc_position,plan['entrance_selection'])
    if not within:raise CombatRejected('target_out_of_range')
    outer=Decimal(stats[7]+stats[8])/2;inner=Decimal(stats[2]+stats[3])/2
    try:raw=local_raw_damage(plan,external_attack=outer,internal_attack=inner,gongli=stats[91],policy=policy)
    except (ValueError,InvalidOperation) as error:raise CombatRejected('damage_source_error',str(error)) from error
    entrance=catalog()['nodes'][str(plan['request_skill'])]
    mp_cost=_int(entrance.get('cost_mp',0),'mp_cost')
    result=_quote('player_attack',actor,target,plan,raw,current,maximum,clock,minimum,upper,distance2,mp_cost)
    result['request_flow']=_int(request.get('request_flow'),'request_flow',0,65535)
    result['cooldown_ms']=entrance['cooldown']['length_ms']
    return result

def _npc_attack_stats(monster):
    attrs=monster.get('original_definition',{}).get('attributes')
    if not isinstance(attrs,Mapping):raise CombatRejected('original_npc_attack_attributes_required')
    result=[]
    for lo,hi in (('nWAIGONG_ATK_MIN','nWAIGONG_ATK_MAX'),('nNEIGONG_ATK_MIN','nNEIGONG_ATK_MAX')):
        values=[]
        for key in (lo,hi):
            raw=attrs.get(key)
            if not isinstance(raw,str) or not raw.isdecimal():raise CombatRejected('original_npc_attack_attributes_required')
            values.append(_int(int(raw),'npc_attack'))
        if values[0]>values[1]:raise CombatRejected('invalid_npc_attack_range')
        result.append(Decimal(sum(values))/2)
    return result

def quote_npc_attack(monster,profile,player_position,player_hp,now,*,policy):
    """Quote one of three source-backed basic NPC attacks, or None if not due.

    BASIC_NPC_SKILLS is an explicit minimal local selection from actualAI skill
    literals, not a reconstructed AI priority/phase engine. It does not chase or
    retreat, run special actions, or reinterpret numericAI conditions.
    """
    _policy(policy);clock=_now(now);target,stats=_profile(profile)
    _enemy(monster);current_monster,_=_hp(monster)
    if current_monster==0:return None
    if not isinstance(player_hp,(tuple,list)) or len(player_hp)!=2:raise CombatRejected('invalid_player_hp')
    current,maximum=player_hp;maximum=_int(maximum,'player_maximum_hp',1);current=_int(current,'player_current_hp',0,maximum)
    if maximum!=stats[0]:raise CombatRejected('stale_player_maximum_hp')
    if current==0:return None
    spell=BASIC_NPC_SKILLS.get(monster['template_id'])
    if spell is None:raise CombatRejected('unsupported_npc_ai')
    expected_ready=_now(monster.get('next_attack_at',0))
    if clock<expected_ready:return None
    try:plan=resolve_damage_source(spell)
    except UnsupportedCombatSource as error:raise CombatRejected('unsupported_npc_source',str(error)) from error
    within,distance2,minimum,upper=_within(_monster_position(monster),_position(player_position),plan['entrance_selection'])
    if not within:return None
    outer,inner=_npc_attack_stats(monster)
    try:raw=local_raw_damage(plan,external_attack=outer,internal_attack=inner,policy=policy)
    except (ValueError,InvalidOperation) as error:raise CombatRejected('damage_source_error',str(error)) from error
    cooldown=_number(catalog()['nodes'][str(spell)]['cooldown']['length_ms'],'npc_cooldown')
    if cooldown<=0 or cooldown>86400000:raise CombatRejected('npc_cooldown_unresolved')
    result=_quote('npc_basic_attack',monster['actor'],target,plan,raw,current,maximum,clock,minimum,upper,distance2,0)
    result.update(cooldown_ms=float(cooldown),expected_next_attack_at=float(expected_ready),
                  next_attack_at=float(clock+cooldown/1000),ai_policy='local-captured-basic-only-v1')
    return result
