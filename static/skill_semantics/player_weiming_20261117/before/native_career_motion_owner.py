"""Original-owner grounded caster motion,with one shared Store boundary.

Only terrain read queries happen before settlement. No movement prediction,
spawn,position save,actor write or output packet send occurs in preparation.
Original15F identity/behavior is retained;event31 is issued after Store,never
claimed as physical arrival. Unknown original configs/NPC motion are rejected
or explicitly unexecuted rather than inventing a new skill/model/protocol.
"""
from dataclasses import dataclass,replace
from collections import OrderedDict
from pathlib import Path
from functools import lru_cache
import copy,hashlib,json,math,pickle,struct
from native_career_state_patch import make,apply,_freeze
from native_career_mechanic_state import profile_fingerprint
from native_career_target_registry import bind as bind_targets,selected,validate as validate_target,point
from native_player_combat_targets import PlayerTarget
from native_entry_motion import sample as native_sample,MAX_STEP,MAX_DRIFT,QUERY_SECONDS,COMMIT_SECONDS,IDS,FORWARD_BEHAVIOR
from native_skill_motion import PATH_DISTANCE
from skill_movement_protocol import MovePoint,build_move_event
from common_motion_protocol import append_events,_one
from skill_behavior_protocol import with_behavior

_SEAL=object();POLICY='offline-owned-career-ground-motion-v1'
KINDS=frozenset(('movement','retreat','self_rush','rush_target','delegate_motion','motion_distance_add_request',
 'pull_target','target_displacement_request','movement_speed_request','movement_speed_lease'))
DELEGATES={'guiqu.backstep':'retreat','cleanse.backstep':'retreat','taxue.forward':'rush_forward',
 'taxue.return7s':'return_anchor','taxue.pojun_auto':'return_anchor','qianji.teleport':'return_anchor',
 'shangshan.superarmor_backstep':'retreat','shangshan.pursuit':'rush_to_target','liyuan.backstep':'retreat','baoyu.recast':'retreat'}
class MotionRejected(ValueError):pass
class MotionOriginChanged(MotionRejected):pass


def _target_static(target):
    if target is None:return True
    # 真人没有NPC node；同一原切磋关系及封印快照负责等待期间的CAS。
    if type(target)is PlayerTarget:return validate_target(target)
    return target.node==target.before
def _hash(v):return hashlib.sha256(repr(_freeze(v)).encode('utf8')).hexdigest()
def _number(v,label,lo=-1e12,hi=1e12):
    if type(v)not in(int,float)or not math.isfinite(v)or not lo<=v<=hi:raise MotionRejected('Invalid motion '+label)
    return v
def _stamp(e):return _hash(dict(profile=profile_fingerprint(e.profile),fight=e.profile.get('fight'),branches=e.profile.get('branches')))
def _sample(owner,scope):
    s=native_sample(owner,scope)
    return dict(position=tuple(s['position']),physical_position=tuple(s['physical_position']),z_factor=s.get('z_factor'))
def _events(packet):
    if type(packet)is not bytes or len(packet)<46 or struct.unpack_from('>III',packet)!=(len(packet),0x15f,0x15f)or packet[32]!=0 or packet[-8:-4]!=bytes(4):
        raise MotionRejected('Exact owned caster-only15F before damage feedback required')
    block=packet[38:-8];offset=0;rows=[]
    for _ in range(packet[37]):
        end=_one(block,offset);rows.append(block[offset:end]);offset=end
    if offset!=len(block):raise MotionRejected('Original motion event layout changed')
    return rows
@lru_cache(maxsize=1)
def _catalog():
    p=Path(__file__).resolve().parent/'static/careers/all_motion_candidate_plan.json';raw=p.read_bytes();d=json.loads(raw)
    return dict(sha256=hashlib.sha256(raw).hexdigest(),rows={r['skill']:r for r in d['rows']})
def _row(e,root,skill,phase=None):
    if phase is not None and phase.get('career_sequence')is not None:
        from native_career_sequence import resolve_phase_row
        return resolve_phase_row(e,phase,dict(scope=e.scope))
    return e.stage_row(root,skill)

@dataclass(frozen=True)
class Authority:
    seal:object
    owner:object
    controller:object
    scope:tuple
    kind:str
    root:int
    skill:int
    flow:int
    generation:int
    ordinal:int
    packet:bytes
    direction:float
    behavior:int
    phase:object
    cast_plan:object
    original_context:dict
    before_generation:int
    row_hash:str
    profile_hash:str
    def __deepcopy__(self,memo):return self
def _packet_identity(packet,e,skill,flow):
    rows=_events(packet)
    if int.from_bytes(packet[16:24],'big')!=e.actor or int.from_bytes(packet[12:16],'big')!=skill or int.from_bytes(packet[33:35],'big')!=flow:
        raise MotionRejected('Original caster/skill/flow packet identity changed')
    if int.from_bytes(packet[35:37],'big')not in(0x100,0x101):raise MotionRejected('Ground motion requires original DEFAULT/normal phase')
    return rows
def authorize_phase(owner,e,packet,phase,context):
    if owner.c.active[0].entry_skills is not e or owner.c.profile is not e.profile or owner.mall.actor!=e.actor:raise MotionRejected('Actual motion role owner unavailable')
    if e.authorize(packet)is not phase or phase.get('valid')is not True or phase.get('done')or phase.get('kind')!='default':raise MotionRejected('Actual unconsumed issued DEFAULT phase required')
    learned=phase['root']in e.profile.get('skills',());literal=False
    if not learned and phase.get('literal_book_anchor'):
        meta=e.data['entries'][phase['root']];anchor=phase['literal_book_anchor']
        literal=(meta.get('literal_book')is True and anchor in e.profile.get('_literal_book_skills',())
            and(phase['root']==anchor or anchor in meta.get('literal_temporary_sources',{})))
    if e.scope!=context.get('scope')or e.generation!=phase.get('generation')or not(learned or literal):raise MotionRejected('Motion issued scope/root/generation changed')
    cast=owner.casts.get((phase['root'],phase['flow']))
    if not cast or cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=e.generation or not cast.get('charged'):raise MotionRejected('Original paid Entry cast binding required')
    rows=_packet_identity(packet,e,phase['skill'],phase['flow']);row=_row(e,phase['root'],phase['skill'],phase)
    behavior=next((int.from_bytes(v[1:5],'big')for v in rows if v[0]==59),row.get('behaviorID',0))
    direction=_number(cast['request'].get('caster_direction'),'original cast direction')
    plan=(e.pending or{}).get('plan')
    if not plan or(plan.get('spell'),plan.get('flow'),plan.get('generation'))!=(phase['root'],phase['flow'],e.generation):plan=None
    return Authority(_SEAL,owner,e,tuple(context['scope']),'phase',phase['root'],phase['skill'],phase['flow'],e.generation,phase['ordinal'],packet,direction,
        behavior,phase,plan,copy.deepcopy(context),e.generation,_hash(row),_stamp(e))
def authorize_cast(owner,e,plan,context,*,ordinal=1):
    from native_career_cast_bridge import validate_plan
    cast=validate_plan(e,plan,context)
    if cast is None or cast.owner is not owner:raise MotionRejected('Sealed detached original Cast plan required')
    if type(ordinal)is not int or not 1<=ordinal<=len(plan['stages']):raise MotionRejected('Original detached stage ordinal required')
    stage=plan['stages'][ordinal-1];packet=stage.get('default');rows=_packet_identity(packet,e,stage['skill'],plan['flow'])
    behavior=next((int.from_bytes(v[1:5],'big')for v in rows if v[0]==59),stage.get('override')or stage.get('behavior',0))
    return Authority(_SEAL,owner,e,tuple(context['scope']),'cast',plan['spell'],stage['skill'],plan['flow'],plan['generation'],ordinal,packet,
        _number(plan['direction'],'original direction'),behavior,None,plan,copy.deepcopy(context),e.generation,_hash(stage['row']),_stamp(e))
def _authority(a,after_store=False):
    from native_tianxiang_follow_motion import Authority as FollowAuthority,validate_authority as validate_follow
    if type(a)is FollowAuthority:return validate_follow(a,after_store=after_store)
    from native_yihua_return_owner import Authority as YihuaReturnAuthority,validate_authority as validate_yihua_return_authority
    if type(a)is YihuaReturnAuthority:return validate_yihua_return_authority(a,after_store=after_store)
    from native_taibai_return_owner import Authority as ReturnAuthority,validate_authority as validate_return_authority
    if type(a)is ReturnAuthority:return validate_return_authority(a,after_store=after_store)
    if type(a)is not Authority or a.seal is not _SEAL:raise MotionRejected('Sealed actual motion authority required')
    e=a.controller;owner=a.owner
    if owner.c.active[0].entry_skills is not e or owner.c.profile is not e.profile or owner.mall.actor!=e.actor or _stamp(e)!=a.profile_hash:raise MotionRejected('Motion owner/profile changed')
    if a.kind=='phase':
        if e.authorize(a.packet)is not a.phase or e.scope!=a.scope or e.generation!=a.generation:raise MotionRejected('Motion original issued phase revoked')
        if not after_store and a.phase.get('done'):raise MotionRejected('Original phase already consumed')
        if _hash(_row(e,a.root,a.skill,a.phase))!=a.row_hash:raise MotionRejected('Motion actual original row changed')
    else:
        if not after_store:
            from native_career_cast_bridge import validate_plan
            if validate_plan(e,a.cast_plan,a.original_context)is None:raise MotionRejected('Detached original Cast lost source')
        elif e.generation not in(a.before_generation,a.generation)or e.scope not in(a.scope,None):raise MotionRejected('Motion detached cast was replaced')
    _packet_identity(a.packet,e,a.skill,a.flow)
    return e

def _motion_actions(actions):
    out=[];deferred=[];extra=0
    for action in actions:
        if type(action)is not dict:raise MotionRejected('Typed motion action required')
        kind=action.get('kind');f=action.get('feature')
        if kind=='retreat':action=dict(action,kind='movement',mode='retreat');kind='movement'
        if kind=='motion_distance_add_request':extra+=_number(action.get('centimeters'),'distance extension',0,1000);continue
        if kind=='delegate_mechanic'and f in DELEGATES:
            action=dict(action,kind='movement',mode=DELEGATES[f]);kind='movement'
        if kind not in KINDS:continue
        if kind in('movement_speed_request','movement_speed_lease'):
            deferred.append(dict(action,executed=False,reason='native movement speed lease/source owner required;never CombatStats or second NativeBuff multiplier'));continue
        if kind in('pull_target','target_displacement_request')or action.get('mode')in('pull_targets',):
            deferred.append(dict(action,executed=False,reason='actual registered NPC movement lifecycle owner required;no caster event31 masquerading as NPC pull'));continue
        out.append(action)
    if len(out)>1:raise MotionRejected('One exact caster displacement per phase;no stacked second movement')
    if extra and not out:raise MotionRejected('Motion extension without original base path')
    return(out[0]if out else None),extra,deferred
def _owned_anchor(a,action,position):
    from native_tianxiang_follow_motion import owned_anchor as follow_anchor
    if follow_anchor(a,action,position):return
    from native_shenwei_fusion import owned_anchor as longgang_anchor
    if longgang_anchor(a,action,position):return
    from native_yihua_return_owner import owned_anchor as yihua_return_anchor
    if yihua_return_anchor(a,action,position):return
    from native_changsheng_shadow_owner import owned_anchor as cs_shadow_anchor
    if cs_shadow_anchor(a,action,position):return
    from native_taibai_return_owner import owned_anchor as taibai_return_anchor
    if taibai_return_anchor(a,action,position):return
    from native_career_cast_bridge import Cast,_SEAL as CAST_SEAL,_payload as cast_payload
    source=a.controller.state;at=a.owner.clock();cast=(a.cast_plan or{}).get('_career_cast')
    if cast is not None:
        if type(cast)is not Cast or cast.seal is not CAST_SEAL or cast.owner is not a.owner or cast.controller is not a.controller or cast.scope!=a.scope or cast.payload_sha256!=cast_payload(cast):raise MotionRejected('Owned anchor Cast source changed')
        source=cast.before_state
        if a.kind=='phase':at=cast.mechanic_context['now'] # permission admitted before its deadline
    rows=(source or{}).get('career_semantics',{}).get(str(a.controller.profile['id']),{})
    permitted={20004001:('taxue','origin'),12111001:('umbrella_return','position')}
    if a.root in permitted:
        tag,field=permitted[a.root];lease=rows.get('statuses',{}).get(tag)
        if tuple(rows.get('scope',()))!=a.scope or not lease or at>=lease['until']or point(lease[field])!=position:
            raise MotionRejected('Original own prior-pose anchor/source lease unavailable')
        return
    if a.root==14122001:
        from native_career_puppet_bridge import PuppetBridge
        owner=getattr(a.owner.c,'puppet_bridge',None)
        if type(owner)is not PuppetBridge or owner.controller is not a.controller or owner.scope!=a.scope or owner.lifecycle.shadow is not getattr(a.owner.c,'shadow',None):raise MotionRejected('Actual bound PuppetBridge required for exchange destination')
        p=owner.augment(dict(scope=a.scope)).get('puppet')
        if not p or p['mode']!='placed'or p['pose_fresh']is not True or p['arrived']is not True or point(p['position'])!=position:raise MotionRejected('Actual owned puppet exchange anchor changed')
        return
    from native_career_umbrella_source import return_anchor as spin_anchor
    if spin_anchor(a,action,position):return
    raise MotionRejected('Original owned entity/anchor configuration not proved;no arbitrary teleport')
def _geometry(a,action,extra,context,registry):
    e=a.controller;root=a.root;mode=action.get('mode')
    if action.get('source_root',root)!=root:raise MotionRejected('Motion action source root differs from original packet')
    if action.get('kind')=='self_rush':mode='rush_forward'
    elif action.get('kind')=='rush_target':mode='rush_to_target'
    elif action.get('kind')=='delegate_motion':mode='retreat'if action.get('direction')in('backward','backward_rebound')else'rush_forward'
    if mode not in('retreat','rush_forward','rush_to_target','to_target_front','behind_trusted_target','return_anchor','teleport_to_owned_umbrella','zhenwu_orbit_target'):raise MotionRejected('Unknown actual movement mode')
    s=_sample(a.owner,a.scope);origin=point((*s['physical_position'],s['position'][3]));wire=s['position'];direction=a.direction
    from native_changsheng_shadow_owner import motion_behavior as cs_shadow_behavior
    cs_behavior=cs_shadow_behavior(a)
    from native_career_described_motion import ground_spec
    spec=ground_spec(a,action)
    if a.behavior<=0 and root not in IDS and cs_behavior is None and not(spec and spec.get('allow_zero_behavior')is True):raise MotionRejected('No original phase behavior configuration;no invented action')
    target=None;native=_catalog()['rows'].get(a.skill,_catalog()['rows'].get(root));original=None
    if native and native.get('status')=='candidate_requires_runtime_QA'and native.get('behavior')==a.behavior:original=native['distance']
    if root in PATH_DISTANCE and a.skill in(root,17100101,18101101):original=PATH_DISTANCE[root]
    if spec is not None:original=spec['signed_distance_cm']
    local=spec['policy']if spec is not None else None;anchor=None
    if mode=='zhenwu_orbit_target':
        if e.profile['id']!=0 or root!=18103001 or a.skill not in range(18103101,18103502,100):raise MotionRejected('微明原始五段动作来源不匹配')
        if registry is None:registry=bind_targets(a.owner,e,context)
        target=selected(registry,action['target']);dest=target.physical
        from native_zhenwu_target_visuals import orbit_points
        reach=min(300,_row(e,root,a.skill,a.phase)['selection']['distanceMax'])
        if dest[3]!=origin[3]or math.dist(origin[:3],dest[:3])>reach:raise MotionRejected('微明目标超出原技能范围或楼层')
        # 整数XY各有半厘米取整误差，落点留1cm，避免下一段越过同一原射程。
        xy=orbit_points(origin,dest,turn=action['input_segment']>1,reach=reach-1)
        points=tuple(dict(key=f'career-motion:{root}:{a.flow}:{a.generation}:{a.ordinal}:{i}',x=round(p[0]),y=round(p[1]),layer=wire[3])for i,p in enumerate(xy))
        direction=math.atan2(dest[1]-xy[-1][1],dest[0]-xy[-1][0])
        return s,points,direction,target,None,'LOCAL 微明逐段围绕实际目标，间距不超过原阶段攻击范围；转角为本地绕身路径'
    if mode in('return_anchor','teleport_to_owned_umbrella'):
        anchor=point(action.get('destination',action.get('position')))
        _owned_anchor(a,action,anchor)
        if anchor[3]!=origin[3]or math.dist(origin[:3],anchor[:3])>3000:raise MotionRejected('Owned anchor original same-layer/30m bound')
        local='LOCAL ground-validated return path,not invented instant-teleport protocol';endxy=anchor[:2]
        direction=math.atan2(endxy[1]-origin[1],endxy[0]-origin[0])
    elif mode in('rush_to_target','to_target_front','behind_trusted_target'):
        if registry is None:registry=bind_targets(a.owner,e,context)
        target=selected(registry,action.get('target',context.get('target')));dest=target.physical
        maxrange=action.get('maximum_range_cm',3000);_number(maxrange,'target approach bound',1,3000)
        if dest[3]!=origin[3]or math.dist(origin[:3],dest[:3])>maxrange:raise MotionRejected('Actual target outside movement range/layer')
        stop=_number(action.get('stop_distance_cm',150),'target stop distance',0,1000)
        if mode in('to_target_front','behind_trusted_target'):
            facing=target.before.get('owned_facing_radians')
            if type(facing)not in(int,float)or target.before.get('owned_facing_verified')is not True:raise MotionRejected('Actual target facing proof required;no guessed front/behind')
            sign=-1 if mode=='behind_trusted_target'else 1
            endxy=(dest[0]+math.cos(facing)*stop*sign,dest[1]+math.sin(facing)*stop*sign)
        else:
            delta=math.dist(origin[:2],dest[:2]);ratio=max(0,delta-stop)/delta if delta else 0
            endxy=(origin[0]+(dest[0]-origin[0])*ratio,origin[1]+(dest[1]-origin[1])*ratio)
        direction=math.atan2(endxy[1]-origin[1],endxy[0]-origin[0]);local='LOCAL source-described actual-target approach/stop150'
    else:
        distance=abs(original)if original is not None else action.get('distance_cm',action.get('centimeters'))
        if distance is None and(mode=='retreat'or root in IDS):distance=300;local='LOCAL existing missing-career dodge300 rule'
        if distance is None:raise MotionRejected('Missing original motion distance and no explicit existing local rule')
        _number(distance,'ground path distance',.001,3000)
        if original is None:local=local or'LOCAL explicit described distance with actual original behavior'
        from native_career_tangmen_channels import finisher_retreat_source
        current_finisher=finisher_retreat_source(a,action)
        from native_wanxiang_missing_source import described_ground_path
        described_wanxiang=described_ground_path(a,action)
        from native_wanxiang_original_attack_knacks import described_ground_path as original_wanxiang_path
        described_wanxiang=described_wanxiang or original_wanxiang_path(a,action)
        if described_wanxiang:local='LOCAL source-bound Wanxiang15m/17m ground reconstruction;original authored multi/vertical curve unresolved'
        if native and native.get('status')=='excluded'and native.get('events')and original is None and not(current_finisher or described_wanxiang or spec is not None):
            raise MotionRejected('Original movement has unverified rotation/multiple/vertical groups;no unsafe replacement')
        distance+=extra;_number(distance,'extended distance',.001,3000)
        backwards=original<0 if original is not None else mode=='retreat'
        travel=direction+(math.pi if backwards else 0)
        endxy=(origin[0]+math.cos(travel)*distance,origin[1]+math.sin(travel)*distance)
    points=tuple(dict(key=f'career-motion:{a.root}:{a.flow}:{a.generation}:{a.ordinal}:{i}',
        x=round(wire[0]+(endxy[0]-wire[0])*i/3),y=round(wire[1]+(endxy[1]-wire[1])*i/3),layer=wire[3])for i in range(4))
    return s,points,direction,target,anchor,local or'original single signed movement group;collision/clock remains existing offline terrain policy'

@dataclass(frozen=True)
class GroundJob:
    seal:object
    authority:Authority
    action:object
    extra:float
    state:dict
    before_state:object
    before_scope:object
    before_store:object
    store_base:object
    begin:dict
    points:tuple
    direction:float
    target:object
    anchor:object
    policy:str
    deferred:tuple
    ticket:object
    terrain:object
    started:float
    deadline:float
    commit_deadline:float
    before_powers:dict
    signature:str
    requeries:int=0
    def __deepcopy__(self,memo):return self
@dataclass(frozen=True)
class MotionProposal:
    seal:object
    token:object
    job:GroundJob
    state:dict
    after_store_state:object
    packet:bytes
    path:tuple
    receipt:str
    unexecuted_deferred:tuple
    payload_sha256:str
    def __deepcopy__(self,memo):return self
def _job_hash(j):
    stores=hashlib.sha256(pickle.dumps((j.before_store,j.store_base),protocol=5)).hexdigest()
    return _hash(dict(scope=j.authority.scope,packet=j.authority.packet.hex(),action=j.action,extra=j.extra,state=j.state,
    before_state=j.before_state,before_scope=j.before_scope,stores=stores,begin=j.begin,points=j.points,direction=j.direction,anchor=j.anchor,policy=j.policy,ticket=j.ticket,powers=j.before_powers,
    requeries=j.requeries,deadline=j.deadline,commit_deadline=j.commit_deadline,
    target=None if j.target is None else dict(actor=j.target.actor,generation=j.target.generation,before=j.target.before),deferred=j.deferred))
def _payload(p):return _hash(dict(job=p.job.signature,state=p.state,store=dict(powers=p.after_store_state.powers,travel=p.after_store_state.travel),
    packet=p.packet.hex(),path=p.path,receipt=p.receipt,deferred=p.unexecuted_deferred))
@dataclass(frozen=True)
class IncomingStart:
    seal:object;token:object;service:object;scope:tuple;generation:int;profile:str
    before_store:object;store_object:object;before_state:object;before_powers:dict;npc:object
    expected_flow:int;signature:str
    def __deepcopy__(self,memo):return self
@dataclass(frozen=True)
class IncomingChange:
    start:object;after_store:object;after_state:object;after_powers:dict;after_npc:dict
    event_id:str;signature:str

def _start_hash(c):return _hash(dict(scope=c.scope,generation=c.generation,profile=c.profile,
    before_store=hashlib.sha256(pickle.dumps(c.before_store,protocol=5)).hexdigest(),store_object=id(c.store_object),state=c.before_state,powers=c.before_powers,
    actor=c.npc.actor,node=id(c.npc.node),generation_npc=c.npc.generation,npc=c.npc.before,flow=c.expected_flow))
def _change_hash(c):return _hash(dict(start=c.start.signature,store=hashlib.sha256(pickle.dumps(c.after_store,protocol=5)).hexdigest(),state=c.after_state,
    powers=c.after_powers,npc=c.after_npc,event=c.event_id))

def _only_receipts_changed(before,after):
    if before==after:return True
    old=before.travel.get('instance');new=after.travel.get('instance')
    if not old or not new:return False
    rows=new.get('casts');previous=old['casts']
    if type(rows)is not list or len(rows)>256 or any(type(v)is not str or not 0<len(v)<=128 for v in rows):return False
    retained=next((k for k in range(len(previous),0,-1)if rows[:k]==previous[-k:]),0)
    if previous and(not retained or retained<len(previous)and len(rows)!=256):return False
    if len(rows)<=retained:return False
    unchanged=copy.deepcopy(after);unchanged.travel['instance']['casts']=copy.deepcopy(previous)
    return unchanged==before


class CareerMotionOwner:
    def __init__(self,owner,controller):self.owner=owner;self.controller=controller;self.jobs={};self.answers={};self.installed=OrderedDict();self.incoming_starts={};self.incoming_changes=[];self.rebased=OrderedDict();self.revoked=OrderedDict()
    def _actual_powers(self):
        powers=copy.deepcopy(self.owner.c.active[1].bag.effect_handler.powers);powers.update(self.owner.store.state.powers)
        return powers
    def capture_incoming(self):
        """Before a REAL private NPC attack;no active phase job -> no capture."""
        if not any(j.authority.kind=='phase'for j in self.jobs.values()):return None
        from native_dungeon_runtime import DungeonRuntime
        if type(self.owner)is not DungeonRuntime:raise MotionRejected('Original private NPC attack owner required for motion rebase proof')
        e=self.controller;o=self.owner;scope=e.scope
        if(not scope or not o.active()or not o.boss or o.boss['hp'][0]<=0 or o.c.active[0].entry_skills is not e
            or o.c.profile is not e.profile):raise MotionRejected('Actual incoming role/instance unavailable')
        _sample(o,scope);registry=bind_targets(o,e,dict(scope=scope));npc=selected(registry,o.boss['actor'])
        c=IncomingStart(_SEAL,object(),self,scope,e.generation,_stamp(e),copy.deepcopy(o.store.state),o.store.state,
            copy.deepcopy(e.state),self._actual_powers(),npc,(o.flow+1)&65535,'')
        c=replace(c,signature=_start_hash(c));self.incoming_starts[c.token]=c
        while len(self.incoming_starts)>16:self.incoming_starts.pop(next(iter(self.incoming_starts)))
        return c
    def discard_incoming(self,c):
        if type(c)is IncomingStart and c.service is self and self.incoming_starts.get(c.token)is c:
            self.incoming_starts.pop(c.token,None);return True
        return False
    def committed_incoming(self,c,plan,raw_quote):
        """After original Store,HP/FX,NPC heading+AI fields have installed.

        This records only the original private attack invocation captured
        above. It does not authorize damage,write a Store or replay a quote.
        """
        from native_combat_effect_pipeline import Incoming,POLICY as incoming_policy
        from native_dungeon_damage import POLICY as damage_policy
        e=self.controller;o=self.owner
        if(c is None):return None
        if(type(c)is not IncomingStart or c.seal is not _SEAL or c.service is not self or self.incoming_starts.get(c.token)is not c
            or _start_hash(c)!=c.signature):raise MotionRejected('Sealed original incoming capture required')
        if(type(plan)is not Incoming or plan.policy!=incoming_policy or plan.scope!=c.scope
            or e.generation!=c.generation or _stamp(e)!=c.profile or e.scope!=c.scope
            or o.c.active[0].entry_skills is not e or o.c.profile is not e.profile):raise MotionRejected('Committed incoming role/lifecycle changed')
        if(o.store.state is c.store_object or not o.active()or o.boss is not c.npc.node or o.flow!=c.expected_flow):raise MotionRejected('Original incoming Store/NPC/flow not committed')
        if(type(raw_quote)is not dict or raw_quote.get('policy')!=damage_policy or raw_quote.get('caster')!=c.npc.actor
            or raw_quote.get('target')!=e.actor or tuple(raw_quote.get('expected_hp',()))!=tuple(c.before_powers[0])
            or raw_quote.get('non_damaging')is not False):raise MotionRejected('Original actual NPC damage quote required')
        sid=raw_quote.get('skill_id');expected=f'npc:{c.scope[2]}:{o.instance}:{c.npc.actor}:{sid}:{c.expected_flow}'
        if plan.event_id!=expected or tuple(plan.before)!=tuple((i,*p)for i,p in sorted(c.before_powers.items())):raise MotionRejected('Incoming original event/resources differ')
        damage=raw_quote.get('incoming_damage')if raw_quote.get('incoming_quote_mode')is True else raw_quote.get('damage')
        if plan.original_damage!=damage or tuple(o.store.state.powers[0])!=tuple(plan.hp_after):raise MotionRejected('Incoming actual committed HP differs')
        expected_powers={i:(current,maximum)for i,current,maximum in plan.after}
        if 3 in expected_powers:
            before=raw_quote.get('expected_dingli');after=raw_quote.get('new_dingli')
            if tuple(before or())!=tuple(c.before_powers[3])or type(after)not in(list,tuple):raise MotionRejected('Original incoming Dingli proof differs')
            current,maximum=expected_powers[3];expected_powers[3]=(max(0,current-(before[0]-after[0])),maximum)
        if self._actual_powers()!=expected_powers:raise MotionRejected('Incoming final live resources not installed')
        for stage in plan.stages:
            ctrl=stage.controller
            if getattr(ctrl,'entry',None)is e:
                import native_career_incoming as incoming
                t=stage.transition
                row=getattr(e,'_career_incoming_receipts',{}).get(t.receipt)
                if(type(t)is not incoming.Transition or t.seal is not incoming._SEAL or incoming._fingerprint(t)!=t.payload_sha256
                    or getattr(ctrl,'owner',None)is not o or not row or row['token']is not t.token or row.get('installed')is not True):
                    raise MotionRejected('Real career incoming effect receipt not installed')
            elif ctrl not in(getattr(e,'bianfu_controller',None),getattr(o.c,'shenbing_combat',None)):
                raise MotionRejected('Unrecognized original incoming stage')
        change=IncomingChange(c,copy.deepcopy(o.store.state),copy.deepcopy(e.state),self._actual_powers(),copy.deepcopy(o.boss),plan.event_id,'')
        change=replace(change,signature=_change_hash(change));self.incoming_changes.append(change);self.incoming_changes=self.incoming_changes[-16:]
        self.incoming_starts.pop(c.token,None);return change
    def refresh(self,j):
        """Requery geometry over appended receipts or an exact incoming chain.

        Detached Cast proposals or staged damage/cost/state changes require
        their original owner to requote;they cannot be rebased as motion.
        """
        prior=self.rebased.get(id(j))
        if prior is not None and prior[0]is j:return self.refresh(prior[1])
        try:self._validate_job(j);return j
        except (ValueError,OSError)as original:
            if(type(j)is not GroundJob or j.seal is not _SEAL or _job_hash(j)!=j.signature or self.revoked.get(id(j))is j
                or j.authority.kind!='phase' or j.state!=j.before_state or j.store_base!=j.before_store):raise MotionRejected('Only pure actual issued-phase geometry may rebase')from original
            _authority(j.authority)
            if self.owner.terrain is not j.terrain or self.owner.clock()>=j.commit_deadline:raise MotionRejected('Original motion rebase deadline/terrain changed')
            pose=_sample(self.owner,j.authority.scope)
            drift=math.dist(pose['physical_position'][:2],j.begin['physical_position'][:2])
            receipts_only=_only_receipts_changed(j.before_store,self.owner.store.state)
            moving=(isinstance(original,MotionOriginChanged) and (self.controller.profile['id']==5 or self.controller.profile.get('_description_semantics_enabled')is True)
                and j.requeries<2 and MAX_DRIFT<drift<=600 and pose['position'][3]==j.begin['position'][3]
                and abs(pose['physical_position'][2]-j.begin['physical_position'][2])<=MAX_STEP)
            if (moving and receipts_only and self.controller.state==j.before_state
                and self.controller.scope==j.before_scope and self._actual_powers()==j.before_powers
                and _target_static(j.target)):
                if j.target is not None:validate_target(j.target)
                context=dict(j.authority.original_context,position=(*pose['physical_position'],pose['position'][3]))
                begin,points,direction,target,anchor,policy=_geometry(j.authority,j.action,j.extra,context,
                    j.target.registry if j.target is not None else None)
                now=self.owner.clock()
                ticket=j.terrain.request(j.authority.scope[2],j.authority.scope[0],j.authority.scope[1],list(points),begin['position'][2])
                if not ticket:raise MotionRejected('Moving career terrain query unavailable')
                new=replace(j,begin=begin,points=points,direction=direction,target=target,anchor=anchor,policy=policy,
                    before_store=copy.deepcopy(self.owner.store.state),store_base=copy.deepcopy(self.owner.store.state),
                    ticket=ticket,deadline=min(j.commit_deadline,now+QUERY_SECONDS),requeries=j.requeries+1,signature='')
                self.answers.pop(j.ticket,None)
                return self._replace_job(j,new)
            if pose['position'][3]!=j.begin['position'][3]or drift>MAX_DRIFT and not moving:raise MotionRejected('Motion rebase actual pose changed')
            if j.anchor is not None:_owned_anchor(j.authority,j.action,j.anchor)
            if(not moving and receipts_only and self.controller.state==j.before_state and self.controller.scope==j.before_scope
                and self._actual_powers()==j.before_powers and _target_static(j.target)):
                return self._replace_job(j,replace(j,before_store=copy.deepcopy(self.owner.store.state),
                    store_base=copy.deepcopy(self.owner.store.state),signature=''))
            store=j.before_store;state=j.before_state;powers=j.before_powers;target_before=j.target.before if j.target else None;used=[]
            for change in self.incoming_changes:
                c=change.start
                if _start_hash(c)!=c.signature or _change_hash(change)!=change.signature:raise MotionRejected('Committed incoming rebase proof mutated')
                if(c.scope!=j.authority.scope or c.generation!=self.controller.generation or c.profile!=_stamp(self.controller)
                    or not _only_receipts_changed(store,c.before_store)or c.before_state!=state or c.before_powers!=powers):continue
                if j.target is not None and type(j.target)is not PlayerTarget and c.npc.actor==j.target.actor:
                    if c.npc.node is not j.target.node or c.npc.generation!=j.target.generation or c.npc.before!=target_before:continue
                    target_before=change.after_npc
                store=change.after_store;state=change.after_state;powers=change.after_powers;used.append(change.event_id)
            if(not used or not _only_receipts_changed(store,self.owner.store.state)or state!=self.controller.state or powers!=self._actual_powers()
                or self.controller.scope!=j.before_scope):raise MotionRejected('Motion changes are not an exact real incoming transaction chain')from original
            store=self.owner.store.state
            target=j.target;points=j.points;direction=j.direction;begin=j.begin;ticket=j.ticket;anchor=j.anchor;policy=j.policy;needs_ground=moving
            if target is not None:
                if type(target)is PlayerTarget:validate_target(target)
                current=selected(target.registry,target.actor)
                if type(target)is not PlayerTarget and(current.node is not target.node or current.generation!=target.generation or current.before!=target_before):raise MotionRejected('Incoming motion target lifetime/graph changed')
                geometry_keys=('owned_facing_radians','owned_facing_verified','owned_facing_origin')
                needs_ground=needs_ground or(current.physical!=target.physical or current.wire!=target.wire
                    or j.action.get('mode')in('behind_trusted_target','to_target_front')and any(current.before.get(k)!=target.before.get(k)for k in geometry_keys))
                target=current
            if needs_ground:
                context=copy.deepcopy(j.authority.original_context);context.update(position=(*pose['physical_position'],pose['position'][3]),powers=powers)
                begin,points,direction,target,anchor,policy=_geometry(j.authority,j.action,j.extra,context,target.registry if target is not None else None)
                ticket=self.owner.terrain.request(j.authority.scope[2],j.authority.scope[0],j.authority.scope[1],list(points),begin['position'][2])
                if not ticket:raise MotionRejected('Rebased target motion ground query unavailable')
                self.answers.pop(j.ticket,None)
            new=replace(j,state=copy.deepcopy(state),before_state=copy.deepcopy(state),before_store=copy.deepcopy(store),
                store_base=copy.deepcopy(store),before_powers=copy.deepcopy(powers),target=target,points=points,direction=direction,begin=begin,
                ticket=ticket,anchor=anchor,policy=policy,requeries=j.requeries+int(moving),
                deadline=min(j.commit_deadline,self.owner.clock()+QUERY_SECONDS)if ticket!=j.ticket else j.deadline,signature='')
            return self._replace_job(j,new)
    def _replace_job(self,old,new):
        new=replace(new,signature=_job_hash(new))
        self._validate_job(new)
        for key,value in list(self.jobs.items()):
            if value is old:self.jobs[key]=new
        # Keep the identities alive: Python may reuse an abandoned job's id.
        self.rebased[id(old)]=(old,new);self.revoked[id(old)]=old
        while len(self.rebased)>256:self.rebased.popitem(last=False)
        while len(self.revoked)>256:self.revoked.popitem(last=False)
        return new
    def begin(self,authority,actions,state,context,*,registry=None):
        _authority(authority)
        if authority.owner is not self.owner or authority.controller is not self.controller:raise MotionRejected('Motion service actual owner mismatch')
        action,extra,deferred=_motion_actions(actions)
        if action is None:raise MotionRejected('No supported caster displacement;requests remain unexecuted: '+str(deferred))
        s,points,direction,target,anchor,policy=_geometry(authority,action,extra,context,registry)
        key=(authority.scope,authority.root,authority.flow,authority.generation,authority.ordinal,_hash([action,extra]))
        if key in self.jobs:return self.refresh(self.jobs[key])
        for old in list(self.jobs.values()):
            try:self._validate_job(old)
            except (ValueError,OSError):self.discard(old)
        if len(self.jobs)>=8:raise MotionRejected('Bounded motion terrain job queue full')
        now=self.owner.clock();terrain=self.owner.terrain
        ticket=terrain.request(authority.scope[2],authority.scope[0],authority.scope[1],list(points),s['position'][2])
        if not ticket:raise MotionRejected('Original owned terrain query unavailable')
        j=GroundJob(_SEAL,authority,copy.deepcopy(action),extra,copy.deepcopy(state),copy.deepcopy(self.controller.state),self.controller.scope,
            copy.deepcopy(self.owner.store.state),copy.deepcopy(context.get('store_draft',self.owner.store.state)),s,points,direction,target,anchor,
            policy,tuple(deferred),ticket,terrain,now,now+QUERY_SECONDS,now+COMMIT_SECONDS,self._actual_powers(),'')
        j=replace(j,signature=_job_hash(j));self.jobs[key]=j;return j
    def discard(self,job):
        """Cancel only this service's read job;no gameplay state rollback."""
        self.revoked[id(job)]=job
        while len(self.revoked)>256:self.revoked.popitem(last=False)
        for key,current in list(self.jobs.items()):
            if current is job:self.jobs.pop(key,None);self.answers.pop(current.ticket,None)
    def poll_prepare(self,job):
        self._validate_job(job)
        if job.ticket not in self.answers:
            answer=job.terrain.take(job.ticket)
            if answer is None:
                if self.owner.clock()>=job.deadline:raise MotionRejected('Original ground query timeout')
                return None
            self.answers[job.ticket]=copy.deepcopy(answer)
        answer=self.answers[job.ticket];a=job.authority;s=_sample(self.owner,a.scope)
        if s['position'][3]!=job.begin['position'][3]or math.dist(s['physical_position'][:2],job.begin['physical_position'][:2])>MAX_DRIFT:raise MotionRejected('Motion origin changed while waiting for ground')
        if type(answer)is not dict or type(answer.get('points'))not in(list,tuple)or answer.get('scene')!=a.scope[2]or len(answer['points'])!=4:raise MotionRejected('Original ground reply scene/count mismatch')
        if any(type(r)is not dict or type(r.get('key'))is not str for r in answer['points']):raise MotionRejected('Malformed original ground point')
        rows={r.get('key'):r for r in answer['points']};path=[];physical_path=[];previous=None
        if len(rows)!=4:raise MotionRejected('Original ground key collision')
        for i,q in enumerate(job.points):
            r=rows.get(q['key'])
            if not r or r.get('ok')is not True or any(r.get(k)!=q[k]for k in('x','y'))or r.get('layer',q['layer'])!=q['layer']:raise MotionRejected('Original ground reply point binding mismatch')
            z=_number(r.get('physical_z'),'queried physical Z');wz=_number(r.get('wire_z'),'queried wire Z')
            if i==0 and abs(z-s['physical_position'][2])>MAX_STEP or previous is not None and abs(z-previous)>MAX_STEP:raise MotionRejected('Original sampled ground step/grounded limit')
            if i==3 and job.anchor is not None and abs(z-job.anchor[2])>MAX_STEP:raise MotionRejected('Owned anchor no longer on queried ground')
            previous=z;path.append((q['x'],q['y'],round(wz),q['layer']))
            physical_path.append((q['x'],q['y'],z,q['layer']))
        path[0]=tuple(round(v)for v in s['position'])
        physical_path[0]=tuple(s['physical_position'])+(s['position'][3],)
        from native_dungeon_tangxuanling_motion import constrain
        physical_path,path=constrain(self.owner,physical_path,path)
        from native_dungeon_jiuchi_motion import constrain as jiuchi_constrain
        _,path=jiuchi_constrain(self.owner,physical_path,path)
        path=[tuple(round(v)for v in point)for point in path]
        # Remove at most one owned caster path before replacement. Never
        # stack a second path over legacy/basic/roll owner movement.
        events=_events(a.packet);oldmoves=[r for r in events if r[0]==31]
        if len(oldmoves)>1 or oldmoves and oldmoves[0][1]!=0:raise MotionRejected('Ambiguous existing movement owner')
        base=a.packet
        if oldmoves:
            old=b''.join(r for r in events if r[0]!=31);out=bytearray(a.packet[:38]+old+a.packet[-8:]);out[37]-=1;struct.pack_into('>I',out,0,len(out));base=bytes(out)
        if a.behavior<=0 and a.root in IDS:base=with_behavior(base,FORWARD_BEHAVIOR)
        from native_changsheng_shadow_owner import motion_behavior as cs_shadow_behavior
        cs_behavior=cs_shadow_behavior(a)
        if cs_behavior is not None:base=with_behavior(base,cs_behavior)
        packet=append_events(base,[build_move_event([MovePoint(*p)for p in path],job.direction)])if len(path)>1 else base
        receipt='motion:'+_hash((a.scope,a.root,a.flow,a.generation,a.ordinal,job.action))
        state=copy.deepcopy(job.state);ledger=state.setdefault('status',{}).setdefault('career_motion_receipts',[])
        if receipt in ledger:raise MotionRejected('Original caster displacement receipt already consumed')
        state['status']['career_motion_receipts']=(ledger+[receipt])[-256:]
        state['status']['career_motion_issued']=dict(scope=a.scope,root=a.root,flow=a.flow,generation=a.generation,ordinal=a.ordinal,
            endpoint=path[-1],policy=job.policy,arrival_verified=False,motion_issued=len(path)>1,encoded_into_original_cast=a.kind=='cast'and len(path)>1)
        owned=state['status'].setdefault('career_motion_owned',{})
        owned[_hash((a.scope,a.root,a.flow,a.generation,a.ordinal))]=dict(scope=a.scope,root=a.root,flow=a.flow,generation=a.generation,ordinal=a.ordinal,
            packet_sha256=hashlib.sha256(packet).hexdigest(),arrival_verified=False)
        while len(owned)>256:owned.pop(next(iter(owned)))
        store=copy.deepcopy(job.store_base)
        if a.scope[3]:
            ctx=store.travel.get('instance')
            if not ctx or(ctx['id'],ctx['map_id'])!=(a.scope[3],a.scope[1]):raise MotionRejected('Original motion Store instance changed')
            if receipt in ctx['casts']:raise MotionRejected('Original motion durable receipt already consumed')
            ctx['casts']=(ctx['casts']+[receipt])[-256:]
        p=MotionProposal(_SEAL,object(),job,state,store,packet,tuple(path),receipt,job.deferred,'');return replace(p,payload_sha256=_payload(p))
    def _validate_job(self,j,after_store=False):
        if type(j)is not GroundJob or j.seal is not _SEAL or _job_hash(j)!=j.signature or j.authority.owner is not self.owner or self.revoked.get(id(j))is j:raise MotionRejected('Sealed actual terrain motion job required')
        _authority(j.authority,after_store=after_store)
        if self.owner.terrain is not j.terrain or self.owner.clock()>=j.commit_deadline:raise MotionRejected('Original terrain owner/deadline revoked')
        s=_sample(self.owner,j.authority.scope)
        if s['position'][3]!=j.begin['position'][3]or math.dist(s['physical_position'][:2],j.begin['physical_position'][:2])>MAX_DRIFT:raise MotionOriginChanged('Actual source position drifted before motion commit')
        if not after_store:
            if self.controller.state!=j.before_state or self.controller.scope!=j.before_scope or self.owner.store.state!=j.before_store or self._actual_powers()!=j.before_powers:raise MotionRejected('Original motion controller/Store changed')
            if j.target is not None:validate_target(j.target)
        elif type(j.target)is PlayerTarget:
            # 真人位移在源Store后、伤害Request签发前安装；仍要求同一原关系/快照。
            validate_target(j.target)
        elif j.target is not None:
            # Geometry was full HP/lifetime-CAS before Store. This owner never
            # copies/writes NPC nodes,so the same write's HP/control changes
            # need not be restored or ignored as actor motion. Only the exact
            # registered actor/lifetime/physical anchor may remain the target.
            t=j.target;r=t.registry
            if r.private:
                from native_dungeon_units import target,position
                node=target(self.owner,t.actor)
                pos=position(node,self.owner.clock())[0]if node else None
            else:
                node=self.owner.state['mobs'].get(t.actor)
                pos=node.get('physical_position')if node else None
            if node is not t.node or point(pos)!=t.physical or not r.private and node.get('generation')!=t.generation:raise MotionRejected('Original target geometry/lifetime changed after Store')
        if j.anchor is not None:_owned_anchor(j.authority,j.action,j.anchor)
    def validate(self,p):
        if type(p)is not MotionProposal or p.seal is not _SEAL or _payload(p)!=p.payload_sha256:raise MotionRejected('Sealed prepared motion required')
        if p.token in self.installed:raise MotionRejected('Motion already installed')
        self._validate_job(p.job);return True
    def merge_state(self,p,current):return apply(current,make(p.job.before_state,p.state))
    def _receipt_source(self,p):
        # This coalescing authority is deliberately only this sealed proposal's
        # own receipt. It cannot approve another producer's HP/death/fee quote.
        base=copy.deepcopy(p.job.store_base);after=copy.deepcopy(base);a=p.job.authority
        if a.scope[3]:
            ins=after.travel.get('instance')
            if not ins or(ins['id'],ins['map_id'])!=(a.scope[3],a.scope[1]):raise MotionRejected('Original motion receipt source scope changed')
            if p.receipt in ins['casts']:raise MotionRejected('Motion source receipt already present')
            ins['casts']=(ins['casts']+[p.receipt])[-256:]
        if after!=p.after_store_state:raise MotionRejected('Motion seal contains non-receipt Store changes')
        return base
    def _receipt_view(self,p,store,*,required):
        base=self._receipt_source(p);scope=p.job.authority.scope
        if not scope[3]:return None
        old=base.travel.get('instance');new=store.travel.get('instance')
        keys=('id','map_id','plane_id','session','created','origin')
        if not new or any(old.get(k)!=new.get(k)for k in keys):raise MotionRejected('Same original motion instance identity required')
        before=old['casts'];rows=new.get('casts')
        if type(rows)is not list or len(rows)>256 or any(type(v)is not str or not 0<len(v)<=128 for v in rows):raise MotionRejected('Bounded original append-only instance receipts required')
        # Other sealed main owners may append their primary/death receipts.
        # This helper preserves those bytes/order and never copies their HP.
        if before:
            k=next((k for k in range(len(before),0,-1)if rows[:k]==before[-k:]),0)
            if not k or k<len(before)and len(rows)!=256:raise MotionRejected('Original instance receipts were removed/reordered')
        if rows.count(p.receipt)>1 or required and rows.count(p.receipt)!=1:raise MotionRejected('Exact unique sealed motion receipt missing/duplicated')
        return rows
    def merge_store_draft(self,p,store):
        self.validate(p);rows=self._receipt_view(p,store,required=False);out=copy.deepcopy(store)
        if rows is not None and p.receipt not in rows:out.travel['instance']['casts']=(rows+[p.receipt])[-256:]
        self._receipt_view(p,out,required=True);return out
    def validate_store_draft(self,p,store):
        self.validate(p);self._receipt_view(p,store,required=True);return True
    def install_after_store(self,p,*,merge=True,committed_store=None):
        if type(p)is not MotionProposal or p.seal is not _SEAL or _payload(p)!=p.payload_sha256 or p.token in self.installed:raise MotionRejected('Sealed unconsumed motion required')
        self._validate_job(p.job,after_store=True)
        if committed_store is not None and committed_store is not self.owner.store.state:raise MotionRejected('Actual original committed Store required')
        store=self.owner.store.state;a=p.job.authority
        self._receipt_view(p,store,required=True)
        self.controller.state=self.merge_state(p,self.controller.state)if merge else copy.deepcopy(p.state);self.controller.scope=a.scope
        self.installed[p.token]=True
        while len(self.installed)>256:self.installed.popitem(last=False)
        for key,j in list(self.jobs.items()):
            if j is p.job:self.jobs.pop(key,None)
        self.answers.pop(p.job.ticket,None)
        return dict(packet=p.packet,packets=(p.packet,)if a.kind=='phase'else(),state=copy.deepcopy(self.controller.state),issued_motion=a.kind=='phase'and len(p.path)>1,encoded_into_original_cast=a.kind=='cast'and len(p.path)>1,arrival_verified=False,
            endpoint=p.path[-1],path=p.path,policy=p.job.policy,unexecuted_deferred=p.unexecuted_deferred)
def adapted_plan(proposal,plan):
    """Before Store,replace only original encoded bytes;no new phase/permission."""
    if type(proposal)is not MotionProposal or proposal.seal is not _SEAL or proposal.job.authority.kind!='cast' or _payload(proposal)!=proposal.payload_sha256:raise MotionRejected('Sealed detached caster motion required')
    a=proposal.job.authority
    if plan is not a.cast_plan:raise MotionRejected('Actual original detached plan identity changed')
    out=copy.deepcopy(plan);stage=out['stages'][a.ordinal-1]
    if stage['default']!=a.packet:raise MotionRejected('Original stage packet already changed')
    stage['default']=proposal.packet
    if not stage['delay']:stage['open']=proposal.packet
    return out
def owns_phase(controller,phase,scope):
    key=_hash((tuple(scope),phase.get('root'),phase.get('flow'),phase.get('generation'),phase.get('ordinal')))
    row=(controller.state or{}).get('status',{}).get('career_motion_owned',{}).get(key)
    return bool(row and tuple(row['scope'])==tuple(scope))
