"""User-confirmed offline Chuanfeng on eight original attack roots.

Original171084/three seconds/cost consumer/four quick behaviors are retained.
The missing melee classification follows the human correction; it is not a
recovered official server classifier. Only trusted committed-hit owners may
install proposed scene ledgers. No Store writer, resource grant, timer, input
or packet sender is introduced. Entry serial allocation remains monotonic.
"""
import copy,math,json,hashlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from native_dungeon_damage import POLICY as DAMAGE_POLICY,catalog_from_profile,_cast_children

PASSIVE=17130801;MARKER=171084;MILLISECONDS=3000
ROOTS=frozenset((17100001,17101001,17102001,17105001,17106001,17121901,17104001,17120001))
POLICY='user-confirmed-offline-wudu-eight-root-chuanfeng3000-v1'
FEIQUE=17104001;LANDING=17104301
FEIQUE_SOURCE=Path(__file__).resolve().parent/'static/advanced_skills/runtime_skills.json'
FEIQUE_SOURCE_SHA='aef925b927ae2b338ffb32e0a1aca028f14b8be2bfc9827dd25ac10217b62e49'

@lru_cache(maxsize=1)
def _feique_material():
    raw=FEIQUE_SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=FEIQUE_SOURCE_SHA:raise ValueError('feique_bridge_original_source_changed')
    source=json.loads(raw);rows={r['id']:r for r in source['rows']}
    if rows[LANDING]['behaviorID']!=171043 or rows[LANDING]['selection']['range']!=600:
        raise ValueError('feique_bridge_original_landing_changed')
    return rows

def _feique_bridge(e,damageplan):
    """Only exact preexisting authored landing, never all script permissions.

    Original parent has no CastSkill edge. This is the user's existing offline
    Feique landing dispatch, qualified by its retained rows and issued quote.
    Caller still owns the actual accepted landing/marker authorization.
    """
    source=_feique_material();profile={r['id']:r for r in e.profile['resources']['rows']}
    if LANDING not in e.profile.get('script_casts',()):return False
    for sid in(FEIQUE,LANDING):
        row=profile.get(sid)
        if row is None:return False
        # Stable executable data only: captured definition pointers in words
        # are not an invented semantic relationship or profile permission.
        for key in('id','behaviorID','selection','costMP'):
            if row.get(key)!=source[sid].get(key):return False
        if row['words'][24:29]!=source[sid]['words'][24:29]:return False
    return (damageplan.get('skill_id')==LANDING
        and damageplan.get('maximum_reach')==600
        and damageplan.get('resolved_spell')in(None,LANDING)
        and all(h.get('skill_id')==LANDING for h in damageplan.get('hits',())))

@dataclass(frozen=True)
class FreshScopeProof:
    """Internal owner object, never a JSON/network permission flag."""
    runtime:object
    entry:object
    scope:tuple
    issued_at:float

def _runtime_scope(runtime,e):
    if (not runtime.active() or not runtime.c.scene_ready or runtime.mall.actor!=e.actor
        or runtime.c.profile['id']!=e.profile['id']
        or getattr(runtime.c.active[0],'entry_skills',None)is not e):
        raise ValueError('fresh_scope_owner_inactive')
    ctx=runtime.store.state.travel.get('instance')
    if ctx:
        if getattr(runtime,'instance',None)!=ctx['id']:raise ValueError('fresh_scope_instance_mismatch')
        return e.actor,ctx['map_id'],runtime.c.npcs.scene,ctx['id']
    return e.actor,runtime.map_id,runtime.c.npcs.scene,0

def attest_initial_scope(runtime,e,context):
    """Owner-only proof after its existing fresh snapshot; no reads or writes.

    This derives identity/scene from the runtime object rather than accepting
    a boolean in a client request. Caller places result in its local context
    as ``_chuanfeng_initial_scope_proof``. Does not install Entry state/scope.
    """
    if e.scope is not None or e.state is not None:raise ValueError('initial_scope_already_initialized')
    scope=_runtime_scope(runtime,e)
    if context.get('scope')!=scope:raise ValueError('fresh_scope_context_mismatch')
    return FreshScopeProof(runtime,e,scope,e.clock())

def _initial_proof(e,context,state):
    proof=context.get('_chuanfeng_initial_scope_proof')
    if type(proof)is not FreshScopeProof or proof.entry is not e or proof.scope!=context.get('scope'):
        return False
    if e.state is not None or state!=e.fresh_state(proof.scope):return False
    age=e.clock()-proof.issued_at
    if not _finite(age)or not 0<=age<=1:return False
    try:return _runtime_scope(proof.runtime,e)==proof.scope
    except (ValueError,AttributeError,KeyError):return False

def _closure(e,root):
    nodes=catalog_from_profile(e.profile)['nodes'];seen=set();todo=[root]
    while todo:
        sid=todo.pop()
        if sid in seen:continue
        if len(seen)>=64:raise ValueError('source_closure_capacity')
        node=nodes.get(str(sid))
        if node is None:raise ValueError('original_source_leaf_missing')
        seen.add(sid)
        todo.extend([*node.get('declared_subskills',()),*_cast_children(node)])
    return seen

def _finite(value):return type(value)in(int,float)and math.isfinite(value)

def propose_hit(e,root,damageplan,context,state,receipt):
    """Detached state/packets/metadata; no Store, resource, HP or install action.

    A phase shared by multiple target quotes supplies one common receipt.
    Failed proposal installation may allocate a serial, which is never rewound.
    """
    proposed=copy.deepcopy(state);packets=[]
    meta=dict(policy=POLICY,triggered=False,installed=False,original_melee_classification=False,
        receipt=receipt,root=root)
    def reject(reason):
        meta['reason']=reason
        return proposed,packets,meta
    if e.profile.get('id')!=5:return reject('not_wudu')
    learned=e.profile.get('skills',())
    if PASSIVE not in learned:return reject('passive_not_learned')
    if root not in ROOTS:return reject('not_user_confirmed_attack_root')
    if root not in learned:return reject('root_not_learned')
    scope=context.get('scope')
    if (not isinstance(scope,tuple)or len(scope)!=4 or scope[0]!=e.actor
        or type(scope[1])is not int or scope[1]<=0
        or not isinstance(scope[2],str)or not scope[2]):return reject('stale_or_foreign_scope')
    initial=e.scope is None
    if initial:
        if not _initial_proof(e,context,state):return reject('initial_scope_owner_proof_missing')
    elif e.scope!=scope:return reject('stale_or_foreign_scope')
    hp=context.get('powers',{}).get(0)
    if (not isinstance(hp,(tuple,list))or len(hp)!=2 or any(type(v)is not int for v in hp)
        or not 0<hp[0]<=hp[1]):
        return reject('caster_not_alive')
    if not isinstance(receipt,str)or not 0<len(receipt)<=256:return reject('invalid_phase_receipt')
    status=proposed.setdefault('status',{});seen=status.get('chuanfeng_hit_receipts',[])
    if status.get('chuanfeng_scope')not in(None,list(scope)):return reject('stale_ledger_scope')
    if receipt in seen:return reject('duplicate_phase')
    if (damageplan.get('policy')!=DAMAGE_POLICY or damageplan.get('caster')!=e.actor
        or damageplan.get('non_damaging')is not False):return reject('not_owned_damage_quote')
    target=damageplan.get('target')
    if type(target)is not int or (target>>48)&15!=2 or context.get('target_is_player')is not False:
        return reject('not_authoritative_hostile_npc_quote')
    if type(damageplan.get('damage'))is not int or damageplan['damage']<=0:return reject('not_positive_hit')
    before=damageplan.get('expected_hp');after=damageplan.get('new_hp')
    if (not isinstance(before,(tuple,list))or not isinstance(after,(tuple,list))or len(before)!=2 or len(after)!=2
        or any(type(v)is not int for v in(*before,*after))or before[1]!=after[1]
        or not 0<=after[0]<before[0]<=before[1]or before[0]-after[0]!=damageplan['damage']):
        return reject('not_successful_hp_transition')
    lo=damageplan.get('minimum_reach');hi=damageplan.get('maximum_reach');distance=damageplan.get('distance')
    if not all(_finite(v)for v in(lo,hi,distance))or not 0<=lo<=distance<=hi or hi<=0:
        return reject('original_range_quote_missing')
    try:
        if root==FEIQUE:
            if not _feique_bridge(e,damageplan):return reject('feique_original_landing_bridge_missing')
            closure={FEIQUE,LANDING}
        else:closure=_closure(e,root)
    except ValueError as error:return reject(str(error))
    hits=damageplan.get('hits')
    if damageplan.get('skill_id')not in closure or not isinstance(hits,list)or not hits:
        return reject('not_original_root_closure')
    if any(h.get('skill_id')not in closure for h in hits):return reject('foreign_damage_leaf')
    successful=[h for h in hits if h.get('hit')is True and type(h.get('damage'))is int and h['damage']>0]
    if not successful or sum(h['damage']for h in successful)!=damageplan['damage']:
        return reject('successful_hit_detail_missing')
    # Exact original marker and description duration; source classification is
    # follows the human-confirmed offline allowlist above. Refresh, no stack.
    e.add_buff(proposed,e.actor,MARKER,MILLISECONDS,packets)
    status['chuanfeng_hit_receipts']=[*seen,receipt][-128:]
    status['chuanfeng_scope']=list(scope)
    meta.update(triggered=True,reason=None,marker=MARKER,milliseconds=MILLISECONDS,
        target=target,source_leaves=[h['skill_id']for h in successful],
        original_tooltip_duration=True,grant_policy='refresh_single_owned_marker',
        initialize_scope=scope if initial else None,expected_ledger_version=state['version'])
    return proposed,packets,meta

from native_shared_buff_resources import definition

BEHAVIORS={1107002:171191,1107005:171191,1107001:171192,1107006:171192,
    1107003:171193,1107007:171193,1107004:171194,1107008:171194}

def original_mapping():
    row=definition(MARKER)
    if row is None:raise ValueError('Original Chuanfeng marker not captured')
    mapping={}
    frames=row['functions']['SkillOutFunc'].get('frames',[])
    for frame in frames:
        conditions=frame['conditions'];ops=frame['operations']
        if len(conditions)!=3 or len(ops)!=1:raise ValueError('Original Chuanfeng SkillOut shape changed')
        if [x['operation_name']for x in conditions]!=['IsEventSkillAttrib','IsEventSkillAttrib','Or']:
            raise ValueError('Original Chuanfeng predicate changed')
        ids=[]
        for cell in conditions[:2]:
            args=[a['value']for a in cell['arguments']]
            if len(args)!=2 or args[0]!='ID':raise ValueError('Original Chuanfeng event ID changed')
            ids.append(int(args[1]))
        op=ops[0];args=[a['value']for a in op['arguments']]
        if op['operation_name']!='ChangeSkillBehavior' or len(args)!=2 or args[1]!='ST_DEFAULT':
            raise ValueError('Original Chuanfeng behavior operation changed')
        for sid in ids:
            if sid in mapping:raise ValueError('Duplicate Chuanfeng roll producer')
            mapping[sid]=int(args[0])
    if mapping!=BEHAVIORS:raise ValueError('Original Chuanfeng mapping changed')
    return mapping

def prepare_fast_roll(e,plan,prior_state):
    """Return detached plan with exact original override, or unchanged copy.

    Does not add171083/171084, charge/refundMana, alter duration/distance,
    change skill permissions or modify caller's plan/state.
    """
    proposed=copy.deepcopy(plan);root=plan['spell']
    if e.profile['id']!=5 or PASSIVE not in e.profile.get('skills',())or root not in BEHAVIORS:
        return proposed
    marker=prior_state.get('buffs',{}).get(str(e.actor),{}).get(str(MARKER))
    if not marker or marker['until']<=e.clock():return proposed
    if marker['id']!=MARKER or marker['group']!=MARKER:raise ValueError('Foreign Chuanfeng marker')
    mapping=original_mapping()
    for stage in proposed['stages']:
        if stage['skill']==root:stage.update(override=mapping[root],strike_type=0)
    return proposed

def eligible(e,root):
    return bool(e is not None and e.profile.get('id')==5 and PASSIVE in e.profile.get('skills',()) and root in ROOTS)

def entry_effect(e,root,state,context,plan,packets):
    if not eligible(e,root):return
    receipt=context.get('_chuanfeng_phase_receipt')
    if not plan or not receipt:return
    proposed,extra,meta=propose_hit(e,root,plan,context,state,receipt)
    if meta['triggered']:
        proposed['version']=state['version']+1;state.clear();state.update(proposed);packets.extend(extra)

def quote_owner(runtime,root,plans,receipt):
    e=getattr(runtime.c.active[0],'entry_skills',None)
    if not eligible(e,root):return None
    scope=_runtime_scope(runtime,e);state=e.fresh_state(scope)
    powers=copy.deepcopy(runtime.c.active[1].bag.effect_handler.powers);powers.update(runtime.store.state.powers)
    context=dict(scope=scope,powers=powers,target_is_player=False)
    if e.scope is None and e.state is None:context['_chuanfeng_initial_scope_proof']=attest_initial_scope(runtime,e,context)
    packets=[];triggered=False;expected=state['version']
    for plan in plans:
        proposed,extra,meta=propose_hit(e,root,plan,context,state,receipt)
        if meta['triggered']:state=proposed;packets.extend(extra);triggered=True
    if not triggered:return None
    state['version']=expected+1
    return dict(owner=e,scope=scope,expected=expected,state=state,packets=packets)

def install_owner(runtime,proposal):
    if not proposal:return []
    e=proposal['owner'];scope=proposal['scope']
    if _runtime_scope(runtime,e)!=scope or e.fresh_state(scope)['version']!=proposal['expected']:
        raise ValueError('Chuanfeng owner ledger changed before installation')
    e.scope=scope;e.state=proposal['state'];return proposal['packets']
