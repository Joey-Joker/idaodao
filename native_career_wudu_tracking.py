"""Atomic original Tracking operations and description literal soul damage.

The existing WuduDungeonTracking._settle_target is the sole soul-recovery
arithmetic: LOCAL20% for ordinary targets and30% for verified heads or signed
players. It executes on a detached tracker/resource view; the original owner
installs that result after its shared Store. Native171405/group171401 and10s
retain the earlier approved LOCAL soul rule. No independent writer/timer or
child grant.
"""
from dataclasses import dataclass,replace,asdict
from types import SimpleNamespace
from collections import OrderedDict
import copy
import math
from native_wudu_dungeon import WuduDungeonTracking,SOUL_BUFF,SOUL_GROUP
from native_wudu_tracking import StatusRegistry
from native_buff_protocol import build_buff_add
from native_career_mechanic_state import NAMESPACE
from native_career_cast_bridge import _hash
from native_career_target_registry import bind,selected,validate as validate_target,within
from native_player_combat_targets import is_player
from native_longshou_party import SharedNpcTarget

_SEAL=object();ATTR='_career_wudu_tracking';POLICY='offline-tracking-original-settle-same-store-v1'

def enabled(e):return bool(e.profile.get('_description_semantics_enabled')is True and e.profile['id']==5)
def _effect(owner):return owner.c.active[1].bag.effect_handler
def _tracker(owner):return getattr(owner,'wudu_tracking',None)or getattr(owner,ATTR,None)
def _token(context):
    actor,mid,scene,instance=context['scope'];return f'{actor}:{instance}:{scene}'
def _view(t):
    if t is None:return None
    return dict(scene=t.scene,marks=copy.deepcopy(t.marks),serial=t.serial,
        statuses=None if t.statuses is None else dict(scene=t.statuses.scene_token,
            rows=[asdict(v)for _,v in sorted(t.statuses._rows.items())],groups=t.statuses.buff_groups))

def mirror_entry(e,scope,state):
    """Read current actual marks into each detached fresh_state, before rules."""
    if not enabled(e):return state
    owner=getattr(e,'_career_cast_owner',None)
    actual=getattr(e,'_career_mirror_source',e)
    if owner is None or owner.c.active[0].entry_skills is not actual:return state
    if e is not actual and(e.actor!=actual.actor or e.profile is not actual.profile
        or e.generation!=actual.generation or e.serial!=actual.serial):return state
    t=_tracker(owner)
    if t is None or t.scene!=_token(dict(scope=scope)):return state
    result=copy.deepcopy(state)
    own=result.setdefault(NAMESPACE,{}).setdefault('5',dict(statuses={},once=[],counters={}))
    souls={};registry=bind(owner,actual,dict(scope=scope))
    for target,(serial,until)in t.marks.items():
        try:actual=selected(registry,target)
        except ValueError:continue
        row=t.statuses._rows.get((SOUL_BUFF,e.actor,target))if t.statuses else None
        if row is None or row.scene_token!=t.scene or row.expires_at!=until:continue
        souls[str(target)]=dict(until=until,target_generation=actual.generation,source=e.actor)
    own['counters']['souls']=souls
    return result

def public_pursuit(owner,e,context,target,flow,direction):
    """Actual owned same-scene mark + sampled wire endpoints; no teleport."""
    if context.get('private')is not False:return None
    t=_tracker(owner)
    if t is None or t.scene!=_token(context)or t.statuses is None:return None
    from native_wudu_tracking import TargetView,select_feique_target
    from wudu_pursuit_protocol import PursuitPlan,build_pursuit_visual
    registry=bind(owner,e,context);candidates=[];snapshots={}
    for actor in owner.state.get('mobs',{}):
        try:row=selected(registry,actor)
        except ValueError:continue
        candidates.append(TargetView(actor,row.before['hp'][0],True,row.physical,t.scene));snapshots[actor]=row
    selected_target=select_feique_target(caster_id=e.actor,caster_position=context['position'],
        scene_token=t.scene,candidates=candidates,statuses=copy.deepcopy(t.statuses),
        required_group_id=SOUL_GROUP,selected_target_id=target,enhanced_radius=enabled(e)and 17104001 in e.profile['skills'])
    if selected_target is None:return None
    sample=owner._sample()
    if not sample or tuple(sample['physical_position'])+(sample['position'][3],)!=tuple(context['position']):
        raise ValueError('Fresh public Feique pursuit pose changed')
    row=snapshots[selected_target.target.actor_id]
    start=tuple(round(v)for v in sample['position']);end=tuple(round(v)for v in row.wire)
    packet=build_pursuit_visual(e.actor,row.actor,flow,start,end)
    return PursuitPlan(packet,e.actor,row.actor,flow,t.scene,start,end,
        math.sqrt(selected_target.distance_squared),'current described own soul38m pursuit;public actual registry')

def cleanup(owner,target=None,*,scene_released=False):
    """Source-owned death/despawn/scene cleanup; original methods never pay.

    Call with one registered target from _install_hit/_leave BEFORE discarding
    its source world entry. Scene teardown calls without target, before reset.
    A scene already destroyed may discard old native removal packets while
    still clearing the actual transient registry via scene_released=True.
    """
    t=_tracker(owner)
    if t is None:return []
    packets=t.clear()if target is None else t.remove_target(target)
    return []if scene_released else packets

@dataclass(frozen=True)
class Tracking:
    seal:object;owner:object;entry:object;source:object;before:object;after:object
    context:dict;power_before:object;changes:dict;before_store:object;store:object;actions:tuple
    packets:tuple;events:tuple;soul_receipts:tuple;handled:tuple;targets:tuple;payload:str
    def __deepcopy__(self,memo):return self

def fingerprint(p):
    context={k:v for k,v in p.context.items()if k not in('store_draft','_jiuchi_combat')}
    combat=p.context.get('_jiuchi_combat')
    if combat is not None:
        from native_dungeon_combat import COMBAT_TYPES
        if type(combat)not in COMBAT_TYPES:raise ValueError('Tracking requires exact staged Jiuchi combat')
        context['_jiuchi_combat']=dict(mechanic=id(combat.m),store=id(combat.store_before),payload=combat.fingerprint())
    return _hash(dict(before=p.before,after=_view(p.after),context=context,
        powers=p.power_before,changes=p.changes,packets=[x.hex()for x in p.packets],
        events=list(p.events),soul_receipts=list(p.soul_receipts),handled=list(p.handled),
        actions=list(p.actions),before_store=id(p.before_store),store=dict(powers=p.store.powers,travel=p.store.travel),
        targets=[dict(actor=t.actor,identity=(dict(relation=id(t.relation),snapshot=t.snapshot.signature)
            if is_player(t)else dict(member=id(t.member))if type(t)is SharedNpcTarget else dict(node=id(t.node))),generation=t.generation,physical=t.physical,hp=t.before['hp'])
            for t in p.targets]))

def prepare(owner,e,requests,state,context):
    if not enabled(e):return None
    pending=[a for a in requests if a.get('kind')=='delegate'and a.get('owner')=='native_wudu_dungeon'
        and a.get('operation')in('prepare_consume','implant_owned_mark')]
    if not pending:return None
    scope=tuple(context['scope']);registry=bind(owner,e,context);source=_tracker(owner)
    source_before=_view(source);effect=_effect(owner);power=copy.deepcopy(effect.powers.get(9))
    clone=copy.copy(source)if source is not None else WuduDungeonTracking(owner)
    if clone.scene!=_token(context):
        clone.reset();clone.scene=_token(context)
        clone.statuses=StatusRegistry(clone.scene,clock=owner.clock,buff_groups={SOUL_BUFF:SOUL_GROUP})
    else:
        clone.marks=copy.deepcopy(clone.marks);clone.statuses=copy.deepcopy(clone.statuses)
    staged_effect=copy.copy(effect);staged_effect.powers=copy.deepcopy(effect.powers)
    staged_effect.powers.update({i:tuple(v)for i,v in context['powers'].items()})
    events=[];clone.runtime=SimpleNamespace(effect=staged_effect,clock=owner.clock,
        emit=lambda event,**fields:events.append((event,copy.deepcopy(fields))))
    packets=[];soul_receipts=[];handled=[];routed=[];valid=set();targets={}
    draft=copy.deepcopy(context.get('store_draft',owner.store.state))
    action_queue=list(requests);original_marked=set(clone.marks)
    for a in action_queue:
        if a.get('kind')=='soul_area_and_spread':
            from native_knack_effects import expand_groups
            identity=(a['center_target'],a['consume_receipt'])
            if(identity not in valid or a.get('source_actor')!=e.actor or a.get('source_root')!=17131101
                or 19004300 not in e.profile.get('_knack_deco_groups',())
                or not set(expand_groups([19004300]))<=set(e.profile.get('deco_ids',()))
                or(a.get('radius_cm'),a.get('seconds'),a.get('damage_flat'),a.get('damage_factor'))!=(500,10,4,.216)):
                raise ValueError('Actual source-owned Pojun soul consumption required before area spread')
            origin=selected(registry,a['center_target']);receipt=next(r[2]for r in soul_receipts if r[:2]==identity)
            for other in within(registry,origin.physical,500):
                if other.actor==origin.actor:continue
                targets[other.actor]=other
                routed.append(dict(kind='soul_damage',source_root=17131101,target=other.actor,flat=4,attack_factor=.216,
                    attack_type='KNIFE',multiplier=1,source_actor=e.actor,consume_receipt=a['consume_receipt'],
                    tracking_receipt=receipt,area_origin=origin.actor,maximum_range_cm=10000,
                    coefficient_policy='current Pojun soul area original KNIFE4/.216;LOCAL500cm same-layer around actual consumed mark',
                    trigger_recursive=False))
                if other.actor not in original_marked and other.actor not in clone.marks:
                    action_queue.append(dict(kind='delegate',owner='native_wudu_dungeon',operation='implant_owned_mark',
                        source_root=17131101,target=other.actor,seconds=10,source_actor=e.actor,
                        scope=list(scope),receipt=a['consume_receipt']+':spread:'+str(other.actor)))
            handled.append(dict(kind='owned_soul_area_spread',origin=origin.actor,radius_cm=500,
                policy='LOCAL same-layer500cm;one explosion,owned marks at event start are not reimplanted'))
            continue
        if not(a.get('kind')=='delegate'and a.get('owner')=='native_wudu_dungeon'
            and a.get('operation')in('prepare_consume','implant_owned_mark')):
            if a.get('kind')=='soul_damage':
                identity=(a.get('target'),a.get('consume_receipt'))
                if identity in valid:
                    routed.append(dict(a,tracking_receipt=next(r[2]for r in soul_receipts if r[:2]==identity)))
                else:routed.append(dict(a,kind='tracking_rejected_damage',executed=False,reason='No same-event actual owned mark consumption'))
            else:routed.append(copy.deepcopy(a))
            continue
        target=a.get('target');actual=selected(registry,target)
        targets[target]=actual
        if actual.before['hp'][0]<=0:raise ValueError('Tracking cannot settle dead target')
        if a.get('source_actor',e.actor)!=e.actor:raise ValueError('Foreign Tracking source')
        if a['operation']=='prepare_consume':
            old=clone.marks.get(target);record=clone.statuses._rows.get((SOUL_BUFF,e.actor,target))if clone.statuses else None
            reason=a.get('reason')
            eligible=(old is not None and record is not None and record.scene_token==clone.scene
                and record.expires_at==old[1]and(reason=='expiry'and owner.clock()>=old[1]
                    or reason in('activate','reimplant')and owner.clock()<old[1]))
            if not eligible:
                routed.append(dict(a,kind='tracking_rejected_consume',executed=False,reason='Actual own mark absent/stale;no recovery'))
                continue
            receipt='tracking:'+_hash((scope,target,old,reason,a['receipt']))
            from native_career_owner_facts import _kind
            _,boss,_=_kind(actual)
            packets.extend(clone._settle_target(target,reason,
                recovery_percent=30 if boss is True or is_player(actual) else 20))
            valid.add((target,a['receipt']));soul_receipts.append((target,a['receipt'],receipt))
            if context['private']:
                ledger=draft.travel['instance']['casts']
                if receipt in ledger:raise ValueError('Tracking consume receipt duplicate')
                draft.travel['instance']['casts']=(ledger+[receipt])[-256:]
            handled.append(dict(kind='tracking_consume',target=target,reason=reason,receipt=receipt))
        else:
            if a.get('seconds')!=10:raise ValueError('Original approved soul10s lifetime required')
            # An existing native mark requires its explicit consume action in
            # this same event. Never silently settle it a second time here.
            if target in clone.marks:raise ValueError('Actual reimplant requires prior same-event consume')
            if clone.serial>=0xffffffff:raise ValueError('Soul original serial exhausted')
            clone.serial+=1;until=owner.clock()+10
            packets.append(build_buff_add(target,SOUL_BUFF,e.actor,clone.serial,10000))
            clone.statuses.apply(SOUL_BUFF,e.actor,target,expires_at=until,scene_token=clone.scene)
            clone.marks[target]=(clone.serial,until)
            handled.append(dict(kind='tracking_implant',target=target,until=until))
    changes={9:tuple(staged_effect.powers[9])}if tuple(staged_effect.powers.get(9,()))!=tuple(power or())else{}
    p=Tracking(_SEAL,owner,e,source,source_before,clone,copy.deepcopy(context),power,changes,owner.store.state,draft,
        tuple(routed),tuple(packets),tuple(events),tuple(soul_receipts),tuple(handled),tuple(targets.values()),'')
    return replace(p,payload=fingerprint(p))

def _same_store_death(p,target,action):
    """Only an installed final sealed ActionOwner can authorize its own death."""
    if is_player(target):raise ValueError('Player target death requires its receiver-owned commit')
    import native_career_action_owner as owner_actions
    if(type(action)is not owner_actions.ActionsProposal or action.seal is not owner_actions._SEAL
       or action.owner is not p.owner or action.controller is not p.entry
       or not any(t is p for t in getattr(action,'external_wudu',()))
       or action.payload_sha256!=owner_actions._fingerprint(action)
       or action.token not in getattr(p.entry,'_career_action_installed',{})):
        raise ValueError('Exact installed final ActionOwner required for Tracking same-Store death')
    death=next((d for d in action.death_requests if d['target']==target.actor
        and d['generation']==target.generation and d['quote']['damage_plan']['killed']is True),None)
    if death is None:raise ValueError('Final ActionOwner has no exact Tracking target death')
    expected=tuple(death['quote']['damage_plan']['new_hp'])
    if p.context['private']:
        from native_dungeon_units import rows
        node=dict(rows(p.owner)).get(target.actor);instance=p.owner.store.state.travel['instance']
        stored=tuple(instance['hp'].get(str(target.actor),()))
        if action.jiuchi is not None and target.actor in action.jiuchi.payload['retired']:
            from native_dungeon_combat import validate as validate_jiuchi
            validate_jiuchi(action.jiuchi,p.owner.store.state,after_store=True)
            if str(target.actor)in instance['hp']:raise ValueError('Retired Tracking target remains in Store')
            stored=tuple(action.jiuchi.payload['hp'][str(target.actor)])
        if(node is not target.node or id(node)!=target.generation or node.get('actor')!=target.actor
           or tuple(node.get('hp',()))!=expected or stored!=expected
           or target.actor not in instance['dead']or death['receipt']not in instance['casts']):
            raise ValueError('Actual same-Store private Tracking death identity/journal changed')
    else:
        node=p.owner.state['mobs'].get(target.actor)
        if(not node or node.get('generation')!=target.generation or tuple(node.get('hp',()))!=expected
           or node.get('alive')is not False):raise ValueError('Actual same-Store public Tracking death changed')
    return True

def validate(p,*,after_store=False,action=None):
    if type(p)is not Tracking or p.seal is not _SEAL or fingerprint(p)!=p.payload:raise ValueError('Sealed Tracking proposal required')
    if _tracker(p.owner)is not p.source or _view(p.source)!=p.before:raise ValueError('Actual Tracking mark owner changed')
    if _effect(p.owner).powers.get(9)!=p.power_before:raise ValueError('Actual Tracking pool changed')
    if not after_store and p.owner.store.state is not p.before_store:raise ValueError('Original Tracking Store changed before commit')
    if p.owner.c.active[0].entry_skills is not p.entry or not p.owner.c.scene_ready:raise ValueError('Tracking Entry owner changed')
    registry=bind(p.owner,p.entry,p.context)
    for target in p.targets:
        try:
            if type(target)is SharedNpcTarget:
                current=selected(registry,target.actor)
                if(current.member is not target.member or current.generation!=target.generation
                   or current.before!=target.before):
                    raise ValueError('Tracking shared target encounter identity changed')
            elif after_store and not is_player(target):
                current=selected(registry,target.actor)
                if current.node is not target.node or current.generation!=target.generation:
                    raise ValueError('Tracking target spawn identity changed')
            else:validate_target(target)
        except ValueError:
            if not after_store:raise
            _same_store_death(p,target,action);continue
    return True

def installed(p,*,committed_store,action=None):
    validate(p,after_store=True,action=action)
    if committed_store is not p.owner.store.state:raise ValueError('Actual Tracking Store commit required')
    if committed_store is p.before_store:raise ValueError('Tracking requires successful original Store replacement')
    if p.context['private']:
        for _,_,receipt in p.soul_receipts:
            if receipt not in committed_store.travel['instance']['casts']:raise ValueError('Tracking same Store receipt missing')
    t=p.source
    if t is None:
        t=WuduDungeonTracking(p.owner);setattr(p.owner,ATTR,t)
    t.scene=p.after.scene;t.marks=copy.deepcopy(p.after.marks);t.statuses=copy.deepcopy(p.after.statuses);t.serial=p.after.serial
    cleanup_packets=[]
    if action is not None:
        for death in action.death_requests:
            if death['target']in t.marks:cleanup_packets.extend(t.remove_target(death['target']))
    _effect(p.owner).powers.update(p.changes)
    for event,fields in p.events:p.owner.emit(event,**fields)
    from native_wudu_soul_shared import publish_tracker
    publish_tracker(t)
    p.owner.emit('career_tracking_installed',handled=list(p.handled),policy=POLICY)
    return [*p.packets,*cleanup_packets]

def coefficient(e,action,context,source):
    """ActionOwner's narrow soul_damage coefficient hook; no guessed root."""
    p=context.get('_career_wudu_tracking')
    if type(p)is not Tracking or p.seal is not _SEAL:raise ValueError('Soul damage requires actual same-event Tracking consume')
    validate(p)
    origin=action.get('area_origin',action.get('target'))
    if(source!=17131101 or source not in e.profile.get('skills',())or action.get('source_actor')!=e.actor
       or (origin,action.get('consume_receipt'),action.get('tracking_receipt'))not in p.soul_receipts
       or(action.get('flat'),action.get('attack_factor'),action.get('attack_type'))!=(4,.216,'KNIFE')):
        raise ValueError('Original soul description/consumption coefficient changed')
    reach=3800
    if action.get('area_origin')is not None:
        registry=bind(p.owner,e,context);center=selected(registry,origin);target=selected(registry,action['target'])
        if(19004300 not in e.profile.get('_knack_deco_groups',())or target.actor==center.actor
            or target.physical[3]!=center.physical[3]or math.dist(target.physical[:3],center.physical[:3])>500):
            raise ValueError('Current original Pojun source-centered area target required')
        reach=10000
    from native_dungeon_damage import catalog_from_profile
    catalog=catalog_from_profile(e.profile);node=catalog['nodes'][str(source)]
    node.update(has_logic=False,functions={},declared_subskills=[],
        fields=dict(m_eLifeDamageType=1,m_nLifeDamageValue=4,m_fLifeDamageFactor=.216,m_fLifeDamageParam=0.,m_fGongLiDamageFactor=0.),
        selection=dict(distanceMin=0,distanceMax=reach,range=0),
        source='current original description KNIFE4/.216;LOCAL same-scene3800cm bounded soul mark envelope')
    return source,None,source,False,catalog
