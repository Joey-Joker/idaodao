"""Pure, source-qualified conditional Shenbing battle proposals.

Explicit offline reconstruction, not missing official server arithmetic. No
packets, persistence, clock sampling, RNG, native calls or live mutation. Owner
must prepare quotes on accepted roots, commit HP/costs in its existing atomic
transaction, then CAS-install the scene ledger. Damage terms belong BEFORE
the shared hit calculator; they are not post-hoc fake damage numbers.
"""
from pathlib import Path
from functools import lru_cache
import copy,hashlib,json,math,re

ROOT=Path(__file__).resolve().parent
POLICY='offline-shenbing-conditional-passives-v1'
I32=2**31-1

class PassiveRejected(ValueError):pass

def _int(v,name,lo=0,hi=I32):
    if type(v)is not int or not lo<=v<=hi:raise PassiveRejected('invalid_'+name)
    return v

def _time(v):
    if type(v)not in(int,float)or not math.isfinite(v)or not 0<=v<1e15:raise PassiveRejected('invalid_clock')
    return float(v)

def _pool(v):
    if type(v)not in(tuple,list)or len(v)!=2:raise PassiveRejected('invalid_hp')
    maximum=_int(v[1],'maximum_hp',1);current=_int(v[0],'hp',0,maximum)
    return current,maximum

def _scope(scope):
    if type(scope)not in(tuple,list)or len(scope)!=4:raise PassiveRejected('invalid_scope')
    actor,map_id,scene,instance=scope
    _int(actor,'actor',1,2**64-1);_int(map_id,'map',1);_int(instance,'instance',0,2**64-1)
    if (actor>>48)&15!=1 or type(scene)is not str or re.fullmatch('[0-9a-f]{32}',scene)is None:
        raise PassiveRejected('invalid_scope')
    return actor,map_id,scene,instance

@lru_cache(maxsize=1)
def resources():
    p=ROOT/'static/shenbing/passive_catalog.json';data=json.loads(p.read_bytes())
    if data.get('schema')!=POLICY or data.get('policy')!=POLICY or data.get('original_server_rules_recovered')is not False:
        raise PassiveRejected('invalid_passive_catalog')
    for ref in data['sources']:
        source=(ROOT/ref['path']).resolve()
        if not source.is_relative_to((ROOT/'static').resolve())or hashlib.sha256(source.read_bytes()).hexdigest()!=ref['sha256']:
            raise PassiveRejected('passive_source_changed')
    return data

def supports_skill(skill):return str(skill)in resources()['passive_skill_ids']

def completed_chapters(progress,sid):
    from shenbing_state import validate_progress
    validate_progress(progress);data=resources();row=progress['rows'].get(sid)
    if row is None:return 0
    level=_int(row['level'],'shenbing_level',0,32)
    return sum(boundary<=level for boundary in data['chapter_unlock_levels'][str(sid)])

def effects(progress):
    data=resources();rose=completed_chapters(progress,11);black=completed_chapters(progress,12)
    black_level=progress['rows'].get(12,{}).get('level',0)
    native=data['black']['native_active_by_level'].get(str(black_level))
    marker=data['black']['native_marker_by_level'].get(str(black_level))
    bonuses=sum(data['black']['additive_damage_bonus_bp'][:black])
    return dict(policy=POLICY,rose_chapters=rose,black_chapters=black,
        heal=data['rose']['replacement_heals'][rose-1]if rose else 0,
        heal_cooldown=data['rose']['cooldown_seconds'],
        execute_bonus_bp=data['rose']['replacement_threshold_bonus_bp'][rose-1]if rose else 0,
        concentrate_damage_bp=bonuses if data['black']['execute_local_description_multiplier']else 0,
        description_only_damage_bp=bonuses,
        concentrate_attack_add=copy.deepcopy(native['attack_add'])if native else{},
        concentrate_marker_buff=marker['buff_id']if marker else None,
        concentrate_active_buff=native['buff_id']if native else None,
        concentrate_xp_reduction=sum(data['black']['additive_xp_reduction'][:black]))

def new_ledger(scope,*,previous=None):
    scope=_scope(scope);ready=0.
    if previous is not None:
        _ledger(previous,previous['scope'])
        # Scene receipts reset on travel; the same actor's still-running
        # internal heal cooldown need not reset with them.
        if _scope(previous['scope'])[0]==scope[0]:ready=previous['rose_ready_at']
    return dict(scope=scope,version=0,last_cast_serial=0,rose_ready_at=ready)

def _ledger(value,scope):
    if type(value)is not dict or set(value)!={'scope','version','last_cast_serial','rose_ready_at'}:
        raise PassiveRejected('invalid_passive_ledger')
    if _scope(value['scope'])!=_scope(scope):raise PassiveRejected('stale_passive_scope')
    _int(value['version'],'ledger_version',0,2**63-1);_int(value['last_cast_serial'],'cast_serial',0,2**63-1)
    _time(value['rose_ready_at'])

def quote_after_cast(progress,ledger,*,scope,cast_serial,root_skill,learned_skills,hp,now,received_heal=None):
    """Accepted root only, once per owner-issued monotonic scene cast serial.

    Never call on each animation/default/child or a raw unaccepted172 packet.
    Full HP still consumes the internal cooldown; a corpse cannot self-resurrect.
    A failed owning Store commit must discard this complete proposal.
    """
    _ledger(ledger,scope);now=_time(now);serial=_int(cast_serial,'cast_serial',1,2**63-1)
    root=_int(root_skill,'root_skill',1,2**32-1);current,maximum=_pool(hp)
    if not current:raise PassiveRejected('caster_dead')
    if serial<=ledger['last_cast_serial']:raise PassiveRejected('duplicate_or_stale_accepted_cast')
    if type(learned_skills)not in(tuple,list,set,frozenset)or root not in learned_skills:raise PassiveRejected('root_not_learned')
    spec=effects(progress);out=copy.deepcopy(ledger);out['scope']=_scope(scope)
    out['version']+=1;out['last_cast_serial']=serial
    is_drink=root in {r['skill_id']for r in resources()['drinking_roots']}
    triggered=bool(is_drink and spec['heal'] and now>=ledger['rose_ready_at'])
    amount=spec['heal']if triggered else 0
    if amount and received_heal is not None:amount=_int(received_heal(amount),'received_heal')
    amount=min(maximum-current,amount)
    if triggered:out['rose_ready_at']=now+spec['heal_cooldown']
    return dict(policy=POLICY,scope=_scope(scope),expected_ledger=copy.deepcopy(ledger),ledger=out,
        expected_hp=(current,maximum),new_hp=(current+amount,maximum),heal=amount,triggered=triggered,
        root_skill=root,cast_serial=serial,source_shenbing=11)

def install_ledger(current,proposal):
    """Pure post-commit CAS. Caller assigns the returned ledger on its owner."""
    _ledger(current,proposal['scope'])
    if proposal.get('policy')!=POLICY or current!=proposal.get('expected_ledger'):
        raise PassiveRejected('stale_passive_proposal')
    _ledger(proposal['ledger'],proposal['scope'])
    return copy.deepcopy(proposal['ledger'])

def concentrate_active(target,kind,now,concentrate):
    _int(target,'target',1,2**64-1);now=_time(now)
    # Original EnterConcentrate is a PvP contract. A boolean alone never grants
    # a PvE damage boost or turns a service NPC into a valid player target.
    if kind!='player'or (target>>48)&15!=1:return False
    if type(concentrate)is not dict:return False
    return bool(concentrate.get('target')==target and concentrate.get('target_is_player')is True
        and concentrate.get('target_is_boss')is False and type(concentrate.get('until'))in(int,float)
        and math.isfinite(concentrate['until'])and now<concentrate['until'])

def damage_terms(progress,*,root_skill,learned_skills,target,target_kind,target_hp,now,
                 concentrate=None,base_execute_threshold_bp=2000,caster_actor=None):
    """Pre-hit terms; caller retains RNG, target CAS, feedback and death/rewards.

    Threshold here is informational, not authoritative target qualification:
    use original_drinking_quote with actual Buff/decorator/Rage facts for
    exact root/descendant gates and original PreCast/Logic operations.
    """
    root=_int(root_skill,'root_skill',1,2**32-1);target=_int(target,'target',1,2**64-1)
    pool=_pool(target_hp);_time(now)
    if target_kind not in('player','npc')or (target>>48)&15!={'player':1,'npc':2}[target_kind]:
        raise PassiveRejected('invalid_target_kind')
    if not pool[0]:raise PassiveRejected('target_dead')
    if root not in learned_skills:raise PassiveRejected('root_not_learned')
    if caster_actor is not None:
        _int(caster_actor,'caster',1,2**64-1)
        if(caster_actor>>48)&15!=1 or caster_actor==target:raise PassiveRejected('invalid_caster')
    threshold=_int(base_execute_threshold_bp,'execute_threshold_bp',0,10000);spec=effects(progress)
    drinking=root in {r['skill_id']for r in resources()['drinking_roots']}
    threshold=min(10000,threshold+(spec['execute_bonus_bp']if drinking else 0))
    active=concentrate_active(target,target_kind,now,concentrate)
    bonus=spec['concentrate_damage_bp']if active else 0
    return dict(policy=POLICY,damage_numerator=10000+bonus,damage_denominator=10000,
        caster=caster_actor,target=target,target_kind=target_kind,expected_hp=pool,root_skill=root,
        concentrate_active=active,concentrate_bonus_bp=bonus,drinking=drinking,
        conditional_attack_add=spec['concentrate_attack_add']if active else{},
        conditional_attack_buff=spec['concentrate_active_buff']if active else None,
        blood_threshold_bp=threshold,blood_threshold_qualified=bool(drinking and target_hp[0]*10000<=target_hp[1]*threshold),
        blood_threshold_authoritative=False,
        threshold_extension_bp=spec['execute_bonus_bp']if drinking else 0,
        original_server_rule=False)

def apply_attack_terms(caster,target,terms):
    """Fresh pre-hit Combatant projection of original Black Persist literals.

    Requires bound terms and a real player pair. Parent still owns authorizing
    the original concentrate lease and committing its target hit. This does
    not expand the existing NPC-only calculator into an invented PvP engine.
    """
    from dataclasses import replace
    from native_dungeon_damage import Combatant
    if not isinstance(caster,Combatant)or not isinstance(target,Combatant):raise PassiveRejected('invalid_combatants')
    if(terms.get('policy')!=POLICY or terms.get('caster')!=caster.actor_id or terms.get('target')!=target.actor_id
       or terms.get('target_kind')!=target.kind or tuple(terms.get('expected_hp',()))!=(target.hp,target.max_hp)):
        raise PassiveRejected('stale_or_foreign_damage_terms')
    attack=terms.get('conditional_attack_add')
    if not attack:return caster
    if caster.kind!='player'or target.kind!='player'or not terms.get('concentrate_active'):
        raise PassiveRejected('concentrate_player_gate_required')
    names=('WaigongAtkMin','WaigongAtkMax','NeigongAtkMin','NeigongAtkMax')
    if type(attack)is not dict or set(attack)!=set(names):raise PassiveRejected('invalid_conditional_attack_terms')
    for name in names:_int(attack[name],'native_attack_add')
    marker=POLICY+':black-attack'
    if marker in caster.adapter_notes:raise PassiveRejected('conditional_attack_already_applied')
    s=caster.stats
    def added(base,extra):
        value=base+extra
        if type(value)not in(int,float)or not math.isfinite(value)or not 0<=value<=I32:
            raise PassiveRejected('invalid_composed_attack')
        return value
    outer=tuple(added(s.external_attack[i],attack[names[i]])for i in range(2))
    inner=tuple(added(s.internal_attack[i],attack[names[i+2]])for i in range(2))
    return replace(caster,stats=replace(s,external_attack=outer,internal_attack=inner),adapter_notes=(*caster.adapter_notes,marker))

def adjusted_xp_cost(progress,base_cost,*,root_skill,target_is_player,target_is_boss):
    """Reduce a caller-established real cost; never create cost/refund from0."""
    base=_int(base_cost,'xp_cost');root=_int(root_skill,'root_skill',1,2**32-1)
    permitted=root==2110001 and target_is_player is True and target_is_boss is False
    reduction=effects(progress)['concentrate_xp_reduction']if permitted else 0
    result=max(0,base-reduction)
    return dict(policy=POLICY,before=base,after=result,reduction=base-result,
                available_reduction=reduction,base_cost_provided=True,original_server_rule=False)

def original_concentrate_cost(buff_ids):
    """Evaluate ONLY the retained2110001 original XP cost selector once.

    This is an alternative to, not an extra reduction after, EntrySkills'
    original CostExtra evaluator. Buffs are trusted owner-ledger facts. Mixed
    mutually-exclusive rank bands fail closed rather than adding two costs.
    """
    if type(buff_ids)not in(set,frozenset,list,tuple):raise PassiveRejected('invalid_buff_set')
    buffs={_int(sid,'buff_id',1,2**31-1)for sid in buff_ids};matches=[]
    for frame in resources()['concentrate']['original_cost_frames']:
        stack=[]
        for cell in frame['conditions']:
            name,args=cell['function'],cell['arguments']
            if name=='IsHaveBuff':
                if len(args)!=10 or args[:2]!=['EventSource','ID']or args[3:]!=['Stack','1','Source','All','>=','0','True']:
                    raise PassiveRejected('unhandled_original_cost_predicate')
                stack.append(int(args[2])in buffs)
            elif name=='Not'and len(stack)>=1:stack.append(not stack.pop())
            elif name in('Or','And')and len(stack)>=2:
                right,left=stack.pop(),stack.pop();stack.append(left or right if name=='Or'else left and right)
            else:raise PassiveRejected('invalid_original_cost_predicate_stack')
        if len(stack)!=1:raise PassiveRejected('invalid_original_cost_predicate_result')
        if not stack[0]:continue
        operations=frame['operations']
        if len(operations)!=1 or operations[0]['function']!='cost'or operations[0]['arguments'][:3]!=['EventSource','Add','XP']:
            raise PassiveRejected('unhandled_original_concentrate_cost')
        matches.append(int(operations[0]['arguments'][3]))
    if len(matches)!=1:raise PassiveRejected('conflicting_original_concentrate_bands')
    return dict(skill_id=2110001,cost=matches[0],power_index=4,original_cost_literal=True,
                source='static/learning/common_conditions.json:2110001.CostExtraFunc')

def original_drinking_quote(progress,*,root_skill,resolved_skill=None,learned_skills,
                            target,target_hp,target_rage=None,target_buff_ids=(),target_buff_groups=(),
                            owned_decorators=()):
    """Select exact original blood-threshold callbacks for ONE accepted definition.

    This returns original operations, not an invented instant kill or universal
    damage multiplier. The owning pre-hit engine executes PreCast modifiers and
    conditional Logic DoDamage once, preserving their different locations.
    Buff/decorator sets are current authoritative owner facts, not UI claims.
    A resolved descendant is selected by the owner; siblings are never summed.
    """
    root=_int(root_skill,'root_skill',1);skill=root if resolved_skill is None else _int(resolved_skill,'resolved_skill',1)
    _int(target,'target',1,2**64-1);hp=_pool(target_hp)
    if not hp[0]:raise PassiveRejected('target_dead')
    if type(learned_skills)not in(tuple,list,set,frozenset)or root not in learned_skills:raise PassiveRejected('root_not_learned')
    data=resources();native=data['drinking_native']
    if root not in{r['skill_id']for r in data['drinking_roots']}:raise PassiveRejected('not_original_drinking_root')
    reachable={root}
    for _ in range(8):
        expanded=reachable|{e['child']for e in native['edges']if e['parent']in reachable}
        if expanded==reachable:break
        reachable=expanded
    def ids(values):
        if type(values)not in(tuple,list,set,frozenset):raise PassiveRejected('invalid_original_fact_set')
        return{_int(v,'original_fact_id',1)for v in values}
    buffs=ids(target_buff_ids);groups=ids(target_buff_groups);decos=ids(owned_decorators)
    if root==11118001 and skill==11118501 and 11111023 in decos:
        from native_conglong_description_source import xuan_stab_drinking_frames
        functions=xuan_stab_drinking_frames()
    elif skill in reachable:
        functions=native['definitions'][str(skill)]['functions']
    else:raise PassiveRejected('foreign_drinking_descendant')
    # Original God11 rows REPLACE017 with018 at32. Do not accumulate all past
    # decorations: that would execute both mutually exclusive threshold rows.
    effects(progress) # validates the complete saved progression
    level=progress['rows'].get(11,{}).get('level',0)
    decos|=set(native['rose_decorators_by_level'][str(level)])
    if {251023017,251023018}<=decos:raise PassiveRejected('conflicting_original_drinking_decorators')
    rage=None if target_rage is None else _pool(target_rage)
    def test(frame):
        stack=[]
        for cell in frame['conditions']:
            name,args=cell['function'],cell['arguments']
            if name=='IsHaveBuff':
                if len(args)!=10 or args[0]!='EventTarget'or args[1]not in('ID','Group')or args[3:]!=['Stack','1','Source','All','>=','0','True']:
                    raise PassiveRejected('unhandled_original_drinking_buff_predicate')
                stack.append(int(args[2])in(buffs if args[1]=='ID'else groups))
            elif name=='IsHaveSkillDeco':
                if len(args)!=3 or args[:2]!=['EventSource','0']:raise PassiveRejected('unhandled_original_drinking_deco_predicate')
                stack.append(int(args[2])in decos)
            elif name=='MatchRes':
                if len(args)!=5 or args[0]!='EventTarget'or args[1]not in('Life','Rage')or args[2]!='<='or args[4]!='Percent':
                    raise PassiveRejected('unhandled_original_drinking_resource_predicate')
                pool=hp if args[1]=='Life'else rage
                # Unknown Rage never silently becomes zero and qualifies.
                stack.append(False if pool is None else pool[0]*100<=pool[1]*int(args[3]))
            elif name=='Not'and stack:stack.append(not stack.pop())
            elif name in('And','Or')and len(stack)>=2:
                right,left=stack.pop(),stack.pop();stack.append(left and right if name=='And'else left or right)
            else:raise PassiveRejected('unhandled_original_drinking_predicate')
        if len(stack)!=1:raise PassiveRejected('invalid_original_drinking_predicate_stack')
        return stack[0]
    selected={}
    for callback,frames in functions.items():
        selected[callback]=[copy.deepcopy(f)for f in frames if test(f)]
    return dict(policy=POLICY,root_skill=root,resolved_skill=skill,target=target,expected_hp=hp,
                expected_rage=rage,expected_target_buff_ids=sorted(buffs),expected_target_buff_groups=sorted(groups),
                owned_decorators=sorted(decos),selected_frames=selected,
                precast_operations=[op for f in selected.get('PreCastFunc',[])for op in f['operations']],
                logic_operations=[op for f in selected.get('LogicFunc',[])for op in f['operations']],
                original_operations=True,original_server_arithmetic_recovered=False,
                duplicate_application_forbidden=True)
