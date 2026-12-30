"""Historical already-defended primary damage,owned by the original Store.

The scalar is NEVER a free amount override. A module-sealed capture becomes
usable only after the exact Phase/ActionOwner Store installation. Tick quotes
retain source scope/profile/root and actual target lifetime;no RNG,critical,
defense,Dingli or recursive hit event is evaluated a second time.
"""
from dataclasses import dataclass,replace
from collections import OrderedDict
import copy,hashlib,json,math
from native_career_mechanic_state import NAMESPACE,profile_fingerprint

KEY='career_periodic_sources';KIND='owned_after_defense';_SEAL=object()
LIMIT=128
DUE_EPSILON=1e-6
POLICY='LOCAL historical actual primary HP-loss periodic quote;not original server formula'

def _hash(v):
    from native_career_state_patch import _freeze
    return hashlib.sha256(repr(_freeze(v)).encode()).hexdigest()
def _rows(state):return state.setdefault('status',{}).setdefault(KEY,{})
def _enabled(e):return e.profile.get('_description_semantics_enabled')is True and e.profile['id']==2
def _bound(e):
    return getattr(e,'_career_cast_owner',None)or getattr(e,'_career_tick_owner',None)
def _bounded(table):
    while len(table)>LIMIT:table.popitem(last=False)
def _pending(e):
    if not hasattr(e,'_career_periodic_pending'):e._career_periodic_pending=OrderedDict()
    return e._career_periodic_pending
def committed(e):
    if not hasattr(e,'_career_periodic_committed'):e._career_periodic_committed=OrderedDict()
    return e._career_periodic_committed

@dataclass(frozen=True)
class Source:
    seal:object;key:str;owner:object;controller:object;phase:object;scope:tuple
    profile:str;root:int;target:int;target_generation:int;kind:str;amount:int
    until:float;interval:float;ticks:object;primary:dict;effect:dict;session:object;signature:str
    def __deepcopy__(self,memo):return self

def _signature(p):return _hash(dict(key=p.key,scope=p.scope,profile=p.profile,root=p.root,
    target=p.target,generation=p.target_generation,kind=p.kind,amount=p.amount,until=p.until,
    interval=p.interval,ticks=p.ticks,primary=p.primary,effect=p.effect,session=p.session,phase=id(p.phase)))

def capture(phase,primary):
    """After the real positive primary's pure 'hit' evaluation;still detached."""
    if phase is None or not primary or not primary.get('damage'):return
    p=phase;e=p.controller;f=p.facts;root=p.issued['root']
    if not _enabled(e)or primary.get('derived_event')or f.get('derived_event'):return
    if(primary.get('caster')!=e.actor or primary.get('target')!=f.get('target')
       or primary['expected_hp'][0]-primary['new_hp'][0]!=primary['damage']):
        raise ValueError('Historical periodic requires actual primary monotone HP loss')
    own=p.builder.state.get(NAMESPACE,{}).get('2',{})
    if not any(h.get('critical')is True for h in primary['hits']):return
    possible=[v for v in own.get('statuses',{}).values()if v.get('kind')=='bleed'
        and v.get('target')==f['target']and v.get('generation')==f['target_generation']
        and v.get('source')==root and abs(v.get('next_tick',0)-(f['now']+1))<1e-8]
    if len(possible)!=1:return
    effect=possible[0]
    if effect['amount']!=max(1,int(primary['damage']*.1))or not 1<=effect['stacks']<=5:
        raise ValueError('Original Shenwei bleed10percent/stack source changed')
    kind='shenwei_bleed';amount=effect['amount']*effect['stacks']
    interval=1;ticks=None
    if type(amount)is not int or not 0<amount<2**31:raise ValueError('Bounded historical periodic amount required')
    effect=copy.deepcopy(effect);until=effect['until']
    if not f['now']<until<=f['now']+10:raise ValueError('Bounded original periodic lease required')
    slot=f'{kind}:{f["target"]}:{f["target_generation"]}'
    identity=(id(e),p.scope,root,p.issued['flow'],p.generation,p.issued['ordinal'],f['target'],f['target_generation'],primary,effect)
    key='periodic-source:'+_hash(identity)
    cap=Source(_SEAL,key,p.owner,e,p,p.scope,profile_fingerprint(e.profile),root,f['target'],f['target_generation'],
        kind,amount,until,interval,ticks,copy.deepcopy(primary),effect,getattr(p.owner.c,'session_nonce',None),'')
    from dataclasses import replace
    cap=replace(cap,signature=_signature(cap));_pending(e)[key]=cap;_bounded(_pending(e))
    _rows(p.builder.state)[slot]=dict(cap=key,root=root,target=cap.target,target_generation=cap.target_generation,
        kind=kind,amount=amount,until=until,next=f['now']+interval,interval=interval,remaining=ticks)

def installed(commit):
    """No save. Called after exact original ActionOwner.install_after_store."""
    if commit is None:return
    from native_career_phase_bridge import Commit,_SEAL as PHASE_SEAL
    from native_career_action_owner import _SEAL as ACTION_SEAL,_fingerprint
    if type(commit)is not Commit or commit.seal is not PHASE_SEAL:raise ValueError('Actual periodic Phase Commit required')
    a=commit.action;p=commit.phase;e=p.controller;o=p.owner
    if not _enabled(e):return
    if(a.seal is not ACTION_SEAL or a.payload_sha256!=_fingerprint(a)or o.store.state is not commit.store
       or a.token not in getattr(e,'_career_action_installed',{})):
        raise ValueError('Periodic source lacks exact installed original ActionOwner Store')
    for slot,record in a.state.get('status',{}).get(KEY,{}).items():
        cap=_pending(e).get(record['cap'])
        if cap is None or cap.phase.builder is not p.builder:continue
        if(cap.controller is not e or cap.owner is not o or cap.scope!=p.scope or cap.signature!=_signature(cap)
           or cap.profile!=profile_fingerprint(e.profile)or cap.root not in e.profile.get('skills',())):
            raise ValueError('Periodic installed source changed')
        from native_career_image_periodic import primary_installed as remote_primary_installed
        if remote_primary_installed(commit,cap):pass
        elif p.facts['private']:
            hp=a.store_patch_base.travel.get('instance',{}).get('hp',{}).get(str(cap.target))
            if tuple(hp or())!=tuple(cap.primary['new_hp']):raise ValueError('Exact primary HP not in periodic source Store')
        else:
            node=(a.after_world_state or{}).get('mobs',{}).get(cap.target)
            if not node or node['generation']!=cap.target_generation or node['hp'][0]>cap.primary['new_hp'][0]:
                raise ValueError('Exact primary HP not in periodic source World draft')
        committed(e)[cap.key]=(cap,a.token);_bounded(committed(e))

def _cap(e,record,facts):
    found=committed(e).get(record.get('cap'))
    if found is None:raise ValueError('Periodic original source hit never installed')
    cap,token=found
    if(cap.seal is not _SEAL or cap.signature!=_signature(cap)or cap.controller is not e
       or cap.owner is not _bound(e)or cap.profile!=profile_fingerprint(e.profile)
       or cap.owner.c.active[0].entry_skills is not e or cap.owner.c.profile is not e.profile
       or not cap.owner.c.scene_ready or not cap.owner.active()
       or getattr(cap.owner.c,'session_nonce',None)!=cap.session
       or cap.scope!=tuple(facts['scope'])or e.scope!=cap.scope or cap.root not in e.profile.get('skills',())
       or not facts['now']<cap.until or record['amount']!=cap.amount or record['target']!=cap.target
       or record['target_generation']!=cap.target_generation or record['root']!=cap.root):
        raise ValueError('Periodic original scope/profile/root/lifetime changed')
    return cap

def claim(e,action,facts):
    """Suppress only pure requests already represented by an owned source."""
    if not _enabled(e)or action.get('kind')not in('periodic_damage','periodic_damage_request'):return False
    for record in (e.state or{}).get('status',{}).get(KEY,{}).values():
        if record['root']!=action.get('source_root')or record['target']!=action.get('target'):continue
        if action.get('amount',action.get('tick_damage'))!=record['amount']:continue
        # Claim even a now-expired/dead original owner so it cannot fall back to
        # fresh generic coefficients. prepare_tick performs actual cleanup.
        found=committed(e).get(record.get('cap'))
        if found and found[0].controller is e:return True
    return False

def due(e,now):
    # 与原 Entry 阶段相同，只容忍到期时的浮点余数，不放宽来源过期时间。
    return _enabled(e)and any(now<r['until']and now+DUE_EPSILON>=r['next']
        and(r['remaining']is None or r['remaining']>0)
        for r in(e.state or{}).get('status',{}).get(KEY,{}).values())


def prepare_tick(e,state,facts,registry):
    """One current due event per source;no historical missed-tick backlog."""
    if e.profile.get('id')==7:
        from native_career_tianxiang_explosions import prepare_tick as tx_explosion_tick
        return tx_explosion_tick(e,state,facts,registry)
    if e.profile['id'] in (3,5) and KEY in state.get('status',{}):
        # 旧版丐帮怒扫灼烧、五毒黑雾七杀的周期记录均已停用。沿本次周期事务移除，不再结算。
        out=dict(state,status=dict(state['status']))
        del out['status'][KEY]
        return out,[]
    if not _enabled(e):return state,[]
    out=copy.deepcopy(state);records=_rows(out);actions=[]
    from native_career_target_registry import selected
    for slot,r in list(records.items()):
        try:
            cap=_cap(e,r,facts);target=selected(registry,cap.target)
            if target.generation!=cap.target_generation:raise ValueError('Periodic target respawned')
        except ValueError:records.pop(slot,None);continue
        if facts['now']+DUE_EPSILON<r['next']:continue
        if r['remaining']is not None and r['remaining']<=0:records.pop(slot,None);continue
        actions.append(dict(kind=KIND,source_root=cap.root,target=cap.target,target_generation=cap.target_generation,
            periodic_cap=cap.key,periodic_slot=slot,amount=cap.amount,already_defended=True,trigger_recursive=False,
            feature=cap.kind,source_receipt=cap.key,policy=POLICY))
        r['next']=facts['now']+r['interval']
        if r['remaining']is not None:r['remaining']-=1
    return out,actions

def quote(e,owner,action,context,target,node,*,document_combat=None):
    """Typed historical scalar quote;original ActionOwner owns HP/death CAS."""
    if action.get('kind')!=KIND:return None
    if not _enabled(e)or owner is not _bound(e):raise ValueError('Actual periodic original owner required')
    record=(e.state or{}).get('status',{}).get(KEY,{}).get(action.get('periodic_slot'))
    if not record or record.get('cap')!=action.get('periodic_cap'):raise ValueError('Periodic request lacks actual owned source record')
    cap=_cap(e,record,context)
    if(target.actor!=cap.target or target.generation!=cap.target_generation or action.get('amount')!=cap.amount
       or action.get('target_generation')!=cap.target_generation or action.get('source_root')!=cap.root
       or context['now']+DUE_EPSILON<record['next']or action.get('trigger_recursive')is not False):
        raise ValueError('Periodic typed source/tick request changed')
    hp=tuple(node['hp']);dp=tuple(node.get('dingli',(0,0)))
    from native_career_image_remote import RemoteTarget
    from native_career_image_self_area import OwnedTarget
    if type(target)is RemoteTarget:floor=target.selection.offer['combat']['hp_floor']
    elif target.registry.private:
        subject=target.selection.target if type(target)is OwnedTarget else target
        npc=replace(owner._npc(subject.node),hp=hp[0],max_hp=hp[1])
        floor=(document_combat.project(npc)if document_combat is not None else npc).hp_floor
    else:floor=0
    damage=min(max(0,hp[0]-floor),cap.amount);newhp=(hp[0]-damage,hp[1])
    if not hp[0]:raise ValueError('Periodic current living target required')
    source=cap.primary;first=source['hits'][0]
    hit=dict(skill_id=source['resolved_spell'],source_path=['historical_installed_primary',cap.key],
        life_damage_type=first['life_damage_type'],original_fields=copy.deepcopy(first['original_fields']),
        original_skill_word4=first.get('original_skill_word4'),raw_damage=cap.amount,effective_defense=0,
        mitigation=1,hit_chance=1,block_chance=0,crit_chance=0,rolls=[],hit=True,blocked=False,critical=False,
        damage=damage,incoming_damage=cap.amount,dingli_damage=0,new_hp=newhp[0],new_dingli=dp[0],
        already_defended=True,historical_source=cap.key)
    return dict(policy=source['policy'],original_server_formula=False,caster=e.actor,target=target.actor,
        skill_id=cap.root,resolved_spell=source['resolved_spell'],expected_hp=hp,new_hp=newhp,
        expected_dingli=dp,new_dingli=dp,damage=damage,incoming_damage=cap.amount,incoming_complete=True,
        incoming_quote_mode=False,dingli_damage=0,killed=newhp[0]==0,dingli_broken=False,hits=[hit],non_damaging=False,
        minimum_reach=0,maximum_reach=0,distance=math.dist(tuple(context['position'])[:3],target.physical[:3]),
        quoted_at=context['now'],cooldown_ms=0,mp_cost=0,resources_consumed=False,
        feedback=dict(event37=[(target.actor,damage,newhp[0],0)],power_sync=dict(actor=target.actor,powers={0:newhp}),
            unit_dead_actor=target.actor if newhp[0]==0 else None),source_sha256=source.get('source_sha256'),
        notes=[POLICY,'No secondary critical/block/defense/Dingli/RNG or source hit callback'],differences=[],adapter_notes=[],
        historical_after_defense=True,periodic_cap=cap.key,source_career_root=cap.root,derived_event=True,trigger_recursive=False)

def validate_proposal(proposal):
    """Immediately before Store,recheck actual clock/source expiry once.

    Never run this after Store:a valid last-tick killing its target must still
    install its already-committed original death/HP transaction.
    """
    from native_wudu_blood_area import validate_proposal as validate_wudu_blood
    validate_wudu_blood(proposal)
    from native_career_tianxiang_explosions import validate_proposal as validate_tx_explosions
    validate_tx_explosions(proposal)
    from native_changsheng_shadow_chain import validate_proposal as validate_cs_shadow_chain
    validate_cs_shadow_chain(proposal)
    e=proposal.controller
    for q in proposal.quotes:
        plan=q['damage_plan']
        if plan.get('historical_after_defense')is not True:continue
        records=proposal.before_state.get('status',{}).get(KEY,{})
        found=[r for r in records.values()if r.get('cap')==plan.get('periodic_cap')]
        if len(found)!=1:raise ValueError('Historical proposal lost exact actual source record')
        cap=_cap(e,found[0],dict(scope=proposal.scope,now=e.clock()))
        if q['target']!=cap.target or q['generation']!=cap.target_generation:
            raise ValueError('Historical proposal target generation changed')
