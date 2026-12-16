"""真实队友已送达镜像的独立目标；本体永远属于源方连接。

选择凭据携带源lease/scene/本体代次及HP防御快照。此目标不是本地NPC
别名，也不会向本地boss/world图添加同编号对象。
"""
from dataclasses import dataclass,replace
import copy,math
from native_career_image_team import ATTR,Delivery
from native_career_image_owner import _hash
from native_career_target_registry import point
from skill_protocol import decode_cast_request

POLICY='LOCAL actual delivered party mirror target;source-owned HP and defense;remote transaction required'
_SEAL=object()


@dataclass(frozen=True)
class Selection:
    seal:object
    owner:object
    controller:object
    delivery:object
    key:tuple
    offer:dict
    recipient_scope:tuple
    token:str
    def __deepcopy__(self,memo):return self
    @property
    def actor(self):return self.offer['actor']
    @property
    def scope(self):return self.recipient_scope
    @property
    def target(self):return self


@dataclass(frozen=True)
class Request:
    seal:object
    owner:object
    controller:object
    raw:bytes
    request:dict
    selection:object
    signature:str
    def __deepcopy__(self,memo):return self


@dataclass(frozen=True)
class RemoteTarget:
    registry:object
    actor:int
    node:object
    generation:int
    before:dict
    physical:tuple
    wire:tuple
    selection:object


def select(owner,e,actor):
    from native_career_image_transfer import projected
    active=projected(owner,e,actor)
    if active is not None:return active
    delivery=getattr(owner.c,ATTR,None)
    if type(delivery)is not Delivery or delivery.team.c is not owner.c:return None
    if owner.c.active[0].entry_skills is not e or owner.c.profile is not e.profile:raise ValueError('Remote mirror selected controller changed')
    for key,offer in delivery.wanted().items():
        if offer['actor']!=actor:continue
        delivered=delivery.delivered.get(key)
        if delivered is None or delivered['hp']is None:raise ValueError('Remote mirror spawn and HP must actually reach this socket first')
        binding=delivery.binding;scope=(e.actor,binding[5],binding[6],binding[7])
        token='remote-mirror:'+_hash((binding,key,offer['combat_revision']))
        return Selection(_SEAL,owner,e,delivery,key,copy.deepcopy(offer),scope,token)
    return None


def validate(selection,*,combat=True):
    if type(selection)is not Selection or selection.seal is not _SEAL:raise ValueError('Actual remote image target proof required')
    d=selection.delivery;c=d.team.c;e=c.active[0].entry_skills
    from native_career_image_transfer import projected
    if projected(selection.owner,selection.controller,selection.offer['actor'])is selection:return True
    # wanted()复验真实成员、场景、存活、快照年龄和位置；不跨线程访问源Store。
    if e is not selection.controller:raise ValueError('Remote mirror recipient controller retired')
    current=select(selection.owner,e,selection.offer['actor'])
    if(current is None or current.delivery is not d or current.key!=selection.key
        or current.recipient_scope!=selection.recipient_scope
        or combat and current.offer['combat_revision']!=selection.offer['combat_revision']):
        raise ValueError('Remote mirror membership/lifetime/HP/defense changed')
    return True


def target(registry,actor):
    selection=select(registry.owner,registry.controller,actor)
    if selection is None:return None
    if selection.recipient_scope!=registry.scope:raise ValueError('Remote mirror recipient scope changed')
    row=selection.offer;combat=row['combat']
    before=dict(copy.deepcopy(row['subject_facts']),actor=actor,hp=tuple(combat['hp']),dingli=tuple(combat['dingli']),
        remote_mirror=True,subject_actor=row['subject'],subject_scope=row['source_scope'],
        subject_generation=row['subject_generation'],subject_identity=row['subject_identity'])
    return RemoteTarget(registry,actor,selection, row['subject_generation'],before,
                        point(row['physical']),point(row['wire']),selection)


def geometry_target(registry):
    e=registry.controller;phase=getattr(e,'_remote_image_geometry_phase',None)
    if phase is None:raise ValueError('Original issued remote image geometry phase required')
    if not any(value is phase for value in e.issued.values())or phase.get('done'):raise ValueError('Remote image geometry phase retired')
    p=cast_selection(registry.owner,e,phase['root'],phase['flow'])
    if p is None:raise ValueError('Actual remote mirror cast selection required')
    return target(registry,p.actor)


def lock_candidates(owner,e,cast):
    if e is None or e.profile.get('_description_semantics_enabled')is not True:return
    from native_career_image_self_area import lock_candidates as lock_own
    lock_own(owner,e,cast)
    delivery=getattr(owner.c,ATTR,None)
    if type(delivery)is not Delivery or delivery.team.c is not owner.c:return
    locks={}
    for key,offer in delivery.wanted().items():
        delivered=delivery.delivered.get(key)
        if delivered is not None and delivered['hp']is not None:
            locks[str(offer['actor'])]=(key,offer['subject_generation'],tuple(offer['source_scope']))
            if 'generation_map'in cast:cast['generation_map'][offer['actor']]=offer['subject_generation']
    if locks:cast['remote_image_locks']=locks


def geometry_targets(registry):
    e=registry.controller;phase=getattr(e,'_remote_image_geometry_phase',None)
    if phase is None or e.authorize(next((r for r,p in e.issued.items()if p is phase),b''))is not phase:
        raise ValueError('Actual issued source required for remote area enumeration')
    cast=registry.owner.casts.get((phase['root'],phase['flow']))
    if not cast or cast.get('entry_generation')!=phase['generation']or cast.get('charged')is not True:
        raise ValueError('Actual paid cast required for remote area enumeration')
    from native_career_image_self_area import geometry_targets as own_geometry
    rows=list(own_geometry(registry,cast))
    for actor,lock in cast.get('remote_image_locks',{}).items():
        p=select(registry.owner,e,int(actor))
        if p is not None and(p.key,p.offer['subject_generation'],tuple(p.offer['source_scope']))==lock:
            rows.append(target(registry,int(actor)))
    return tuple(rows)


def shared_subject(image,encounter):
    offer=image.selection.offer
    return (offer['source_lease']==encounter.owner_lease.token
            and offer['subject_identity']==encounter.npc_identity
            and encounter.npc is not None and offer['subject']==encounter.npc['actor'])


def shared_huifeng_targets(registry,phase):
    """共享阿筑的成员只结算已发给本人的团长幻象，沿用原回风圆形选区。"""
    from native_career_image_area import geometry
    encounter=registry.owner.shared_npc.encounter
    with geometry(registry.controller,phase):
        targets=geometry_targets(registry)
    return tuple(t for t in targets if type(t)is RemoteTarget and shared_subject(t,encounter))


def request(owner,e,raw,decoded):
    from world_mob_combat import request_target,WorldCombatRejected
    try:actor=request_target(decoded)
    except WorldCombatRejected:return None
    if actor>>48!=0x1f:return None
    own=getattr(owner.c,'career_image_owner',None)
    if own is not None and any(row['actor']==actor for row in (e.state or{}).get('career_image_owner',{}).get('entities',{}).values()):return None
    selection=select(owner,e,actor)
    if selection is None:return None
    if(type(raw)is not bytes or len(raw)<28 or int.from_bytes(raw[:4],'big')!=len(raw)
        or int.from_bytes(raw[4:8],'big')!=0x172 or int.from_bytes(raw[16:24],'big')!=e.actor
        or int.from_bytes(raw[24:28],'big')!=0x172 or decode_cast_request(raw)!=decoded):
        raise ValueError('Original remote mirror C2S172 identity required')
    if decoded['spell_id']not in e.profile['skills']or not e.handles(decoded['spell_id']):raise ValueError('Remote mirror cannot grant an unlearned skill')
    p=Request(_SEAL,owner,e,raw,copy.deepcopy(decoded),selection,'')
    return replace(p,signature=_hash((raw.hex(),decoded,selection.token)))


def validate_request(p):
    if(type(p)is not Request or p.seal is not _SEAL
        or p.signature!=_hash((p.raw.hex(),p.request,p.selection.token))
        or p.owner.c.active[0].entry_skills is not p.controller):raise ValueError('Original sealed remote mirror request changed')
    return validate(p.selection,combat=False)


def cast_selection(owner,e,root,flow):
    cast=owner.casts.get((root,flow))
    if not cast:return None
    proof=cast.get('image_alias')
    if type(proof)is not Request:return None
    validate_request(proof)
    if proof.owner is not owner or proof.controller is not e or proof.request!=cast['request']:raise ValueError('Remote mirror cast owner changed')
    current=select(owner,e,proof.selection.offer['actor'])
    if current is None or current.key!=proof.selection.key:raise ValueError('Remote mirror original selection retired')
    return current


def facts(selection,context):
    validate(selection);row=selection.offer;out=copy.deepcopy(context)
    if tuple(context['scope'])!=selection.recipient_scope:raise ValueError('Remote mirror context scope changed')
    position=point(row['physical']);distance=math.dist(point(out['position'])[:3],position[:3])
    out.update(target=row['actor'],target_position=position,target_generation=row['subject_generation'],
        target_powers={0:tuple(row['combat']['hp']),3:tuple(row['combat']['dingli'])},distance=distance,distance_cm=distance,
        target_is_owned_image=True,target_is_remote_image=True,remote_image_token=selection.token,
        target_is_player=False,target_is_enemy=True,remote_image_policy=POLICY)
    return out


def from_context(owner,e,context):
    token=context.get('remote_image_token')
    if token is None:return None
    p=select(owner,e,context['target'])
    if p is None or p.token!=token or p.recipient_scope!=tuple(context['scope']):raise ValueError('Remote image facts no longer match actual peer snapshot')
    return p


def filter_actions(owner,e,context,actions):
    p=from_context(owner,e,context)
    if p is None:return None
    routed=[];deferred=[]
    target_kinds={'control','control_request','clear_control','target_stat','target_stat_modifier','target_status',
        'target_status_request','target_status_change','target_debuff','debuff','status','stat_lease',
        'pull_target','target_displacement_request','add_buff_request','clear_buff_request','internal_injury',
        'dingli_damage_request','remove_parasite_status','followup_damage','counter_attack','owned_periodic_damage',
        'owned_reflected_damage','owned_after_defense','soul_damage','heal_target','delegate_mechanic'}
    for original in actions:
        a=copy.deepcopy(original);target=a.get('target','self')
        from native_career_image_periodic import claims as periodic_claim
        if periodic_claim(e,a,context):routed.append(a);continue
        from native_career_image_followup import claims as followup_claim
        if followup_claim(e,a,context):routed.append(a);continue
        if a['kind']in target_kinds and target in(p.offer['actor'],'EventTarget','hit','selected','area','nearby',None):
            deferred.append(dict(a,executed=False,reason='Remote mirror shares HP only;target control/status/derived effects need their own image receiver'))
        else:routed.append(a)
    return routed,tuple(deferred)
