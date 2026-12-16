"""已确认队友镜像主击的原来源追加；沿原ActionOwner和本体Store交付。

追加使用原数值叶、同一阶段RNG和防御计算器；接收方仅应用固定伤害。
原命中收益不再触发，唐门暴雨合击的5机巧只在追加正伤害ACK后结算。
"""
from dataclasses import dataclass
import copy
from native_dungeon_damage import damage_events
from native_career_image_owner import _hash
from native_career_mechanic_state import profile_fingerprint

KIND='followup';POLICY='LOCAL committed primary ACK plus original additional/puppet Source;single RNG quote and receiver HP Store'
_SEAL=object()


def _source(e,action,context):
    from native_career_additional_owner import KEY,coefficient,_rows
    from native_tangmen_followups import CAP,_attack
    if KEY in action:
        coefficient(e,action,context,action['source_root']);return _rows(e)[action[KEY]]
    if CAP in action:return _attack(e,action,context)
    return None


def _authorized(e,action,context):
    if action.get('kind')!='followup_damage':return None
    from native_career_image_transfer import Pending,_SEAL as TRANSFER_SEAL,_valid,_ack
    p=getattr(e,'_remote_image_projection',None)
    if type(p)is not Pending or p.seal is not TRANSFER_SEAL:return None
    if action.get('target')!=p.offer['image']:return None
    source=_source(e,action,context)
    if source is None:return None
    _valid(p);ack=_ack(p);phase=source.phase
    if(phase is None or phase.issued is not p.phase or phase.owner is not p.owner
        or action.get('target')!=p.offer['image']or source.target.actor!=p.offer['image']
        or source.target.generation!=p.offer['subject_generation']or phase.before_state!=e.state
        or ack is None or ack['accepted']is not True):
        raise ValueError('Remote followup requires its original positive primary receiver ACK and same target')
    from native_career_additional_owner import Source
    if type(source)is Source:
        if ack['plan']['damage']<=0:raise ValueError('Remote additional Source requires its positive primary')
        if any(source.primary[k]!=ack['plan'][k]for k in('caster','target','expected_hp','new_hp','damage','killed')):
            raise ValueError('Remote followup original primary result changed')
    return source,p,ack


def claims(e,action,context):return _authorized(e,action,context)is not None


def expired_primary(phase):
    """过期前已写本体的回执仍结算原收益，但不得新建追加或消费追加RNG。"""
    from native_career_image_transfer import Pending,_SEAL as TRANSFER_SEAL,_valid,_ack
    p=getattr(phase.controller,'_remote_image_projection',None)
    if type(p)is not Pending or p.seal is not TRANSFER_SEAL:return False
    _valid(p);ack=_ack(p)
    if phase.issued is not p.phase or ack is None or ack['accepted']is not True:
        raise ValueError('Expired primary settlement requires actual committed receiver ACK')
    return phase.controller.clock()>=min(p.offer['until'],phase.issued['expires'])


def prepare(owner,e,action,context,target):
    from native_career_image_remote import RemoteTarget
    if action.get('kind')!='followup_damage'or type(target)is not RemoteTarget:return None
    auth=_authorized(e,action,context)
    if auth is None:raise ValueError('Remote followup target requires a current original Source')
    source,p,ack=auth
    if p.owner is not owner or target.selection is not p.selection:raise ValueError('Remote followup selection changed')
    return auth


def combatant(auth):
    from native_dungeon_damage import Combatant,CombatStats
    source,p,ack=auth;row=p.selection.offer;combat=row['combat']
    return Combatant(row['subject'],'npc',*ack['plan']['new_hp'],dingli=combat['dingli'][0],max_dingli=combat['dingli'][1],
        level=combat['level'],position=tuple(row['physical']),stats=CombatStats(**combat['stats']),hp_floor=combat['hp_floor'],
        broken_dingli_multiplier=combat['broken_dingli_multiplier'])


@dataclass(frozen=True)
class Proposal:
    seal:object;owner:object;entry:object;source:object;pending:object;action:dict;context:dict;row:dict;signature:str


def enqueue(owner,e,action,context,auth,plan,state):
    source,p,ack=auth;selection=p.selection;row=selection.offer;plan=copy.deepcopy(plan)
    if plan['caster']!=e.actor or plan['target']!=row['subject']or tuple(plan['expected_hp'])!=tuple(ack['plan']['new_hp']):
        raise ValueError('Remote followup must quote original receiver post-primary HP')
    key='remote-followup:'+_hash((e.actor,owner.c.session_nonce,p.offer['key'],source.key))
    plan.update(target=row['actor'],actual_remote_followup=True,remote_subject=row['subject'],followup_key=key,
        new_dingli=plan['expected_dingli'],dingli_damage=0,dingli_broken=False)
    plan['feedback'].update(event37=damage_events(row['actor'],plan['hits']),
        power_sync=dict(actor=row['actor'],powers={0:plan['new_hp']}),unit_dead_actor=row['actor']if plan['killed']else None)
    from native_tangmen_followups import Attack,COATTACK
    tangmen=type(source)is Attack
    if tangmen and source.source.root not in COATTACK:raise ValueError('Only actual Tangmen coattack phase has this remote primary owner')
    offer=dict(key=key,transfer_kind=KIND,attacker=e.actor,attacker_scope=tuple(context['scope']),attacker_generation=id(e),
        attacker_profile=profile_fingerprint(e.profile),source_lease=row['source_lease'],source_scope=row['source_scope'],
        source_generation=row['source_generation'],image=row['actor'],image_identity=row['identity'],subject=row['subject'],
        subject_generation=row['subject_generation'],subject_identity=row['subject_identity'],combat_revision=row['combat_revision'],
        source_root=row['source_root'],root=p.phase['root'],skill=plan['resolved_spell'],flow=p.phase['flow'],generation=p.phase['generation'],
        ordinal=p.phase['ordinal'],expected_hp=plan['expected_hp'],new_hp=plan['new_hp'],damage=plan['damage'],plan=plan,
        origin=tuple(context['position']),created=context['now'],until=min(row['until'],p.offer['until']),
        source_key=source.key,original_numeric_leaf=source.leaf if tangmen else source.coefficient_leaf,multiplier=source.multiplier,
        parent_committed_key=p.offer['key'],baoyu_restore=5 if tangmen and source.root==14103001 else 0,policy=POLICY)
    from native_career_image_periodic import KEY
    outbox=state.setdefault('status',{}).setdefault(KEY,{})
    if key in outbox:raise ValueError('Original remote followup already requested')
    if len(outbox)>=128:raise ValueError('Pending remote followup queue full')
    outbox[key]=offer
    proofs=e.__dict__.setdefault('_remote_followup_prepared',{})
    proofs[key]=Proposal(_SEAL,owner,e,source,p,copy.deepcopy(action),copy.deepcopy(context),copy.deepcopy(offer),_hash(offer))
    while len(proofs)>256:proofs.pop(next(iter(proofs)))
    return dict(kind='remote_image_followup_requested',key=key,source_root=offer['root'],target=row['actor'],policy=POLICY)


def validate_proposal(p,row):
    proof=getattr(p.controller,'_remote_followup_prepared',{}).get(row['key'])
    if(type(proof)is not Proposal or proof.seal is not _SEAL or proof.owner is not p.owner or proof.entry is not p.controller
        or proof.row!=row or proof.signature!=_hash(row)):
        raise ValueError('Actual original remote followup numeric proposal required')
    if p.controller.clock()>=row['until']:raise ValueError('Remote followup image expired before original Store')
    source,pending,_=_authorized(p.controller,proof.action,proof.context)
    if source is not proof.source or pending is not proof.pending:raise ValueError('Remote followup original Source changed before Store')


def receiver_plan(row,*,hp=None,hp_floor=0):
    plan=row['plan']
    if(row.get('transfer_kind')!=KIND or plan.get('actual_remote_followup')is not True or plan.get('followup_key')!=row['key']
        or plan['caster']!=row['attacker']or plan['target']!=row['image']or plan.get('trigger_recursive')is not False):
        raise ValueError('Original fixed remote followup result required')
    from native_career_image_area import rebase
    return rebase(plan,tuple(row['current_hp']if hp is None else hp),hp_floor=hp_floor)


def outgoing_actor(row):return row['attacker']


def acknowledge(e,row,ack,context,changed):
    if row.get('transfer_kind')!=KIND or not ack['accepted']:return
    committed=getattr(e,'_remote_periodic_committed',{}).get(row['key'])
    if committed is None or committed[1]!=row:raise ValueError('Remote followup ACK requires the installed original request')
    expected=receiver_plan(row,hp=ack['plan']['expected_hp'],hp_floor=ack['hp_floor'])
    if ack['plan']!=expected:raise ValueError('Remote followup ACK changed fixed damage or RNG result')
    if row['baoyu_restore']and ack['plan']['damage']>0 and row['attacker_profile']==profile_fingerprint(e.profile):
        current,maximum=changed.get(9,context['powers'][9]);changed[9]=(min(maximum,current+row['baoyu_restore']),maximum)
