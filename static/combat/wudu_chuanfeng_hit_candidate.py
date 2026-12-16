"""Review candidate only: human-confirmed eight attack roots, not deployed.

The eight-root allowlist follows the human's explicit correction, not a
recovered original melee category. Production activation is separately owned.
Caller passes a trusted, already range/hostility-validated authoritative quote,
never a network-supplied dictionary. Returned ledger is not installed here.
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
FEIQUE_SOURCE=Path(__file__).resolve().parents[1]/'advanced_skills/runtime_skills.json'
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
    # still the separately proposed offline allowlist above. Refresh, no stack.
    e.add_buff(proposed,e.actor,MARKER,MILLISECONDS,packets)
    status['chuanfeng_hit_receipts']=[*seen,receipt][-128:]
    status['chuanfeng_scope']=list(scope)
    meta.update(triggered=True,reason=None,marker=MARKER,milliseconds=MILLISECONDS,
        target=target,source_leaves=[h['skill_id']for h in successful],
        original_tooltip_duration=True,grant_policy='refresh_single_owned_marker',
        initialize_scope=scope if initial else None,expected_ledger_version=state['version'])
    return proposed,packets,meta
