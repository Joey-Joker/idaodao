"""Transient, server-owned status records and pure Feique eligibility.

No client request can create marks here. The combat owner must register an
actually applied status, passing its proven buff ID and explicit lifetime.
The original tooltip proves30m (+8m for the relevant original enhancement),
but not a multiple-target tie rule. Selected-eligible then nearest/RID is an
explicit offline policy. Selection alone never grants eligibility. No movement,
damage, persistence, packets, target fabrication or skill-to-buff guesses.
"""
from dataclasses import dataclass
import math,time

BASE_RADIUS=3000
ENHANCED_RADIUS=3800
POLICY='offline_feique_owned_status_selected_then_nearest_xy_v1'

def _rid(value):
    if type(value)is not int or not 0<value<2**64:raise ValueError('Invalid status actor RID')
    return value

def _scene(value):
    if type(value)is not str or not 1<=len(value)<=256 or '\0'in value:raise ValueError('Invalid status scene token')
    return value

def _time(value):
    if type(value)not in(int,float)or not math.isfinite(value):raise ValueError('Invalid status time')
    return float(value)

def _buff(value):
    if type(value)is not int or not 0<value<2**31:raise ValueError('Invalid status buff ID')
    return value

def _position(value):
    if not isinstance(value,(list,tuple))or len(value)!=4:raise ValueError('Physical XYZ/layer required')
    for coordinate in value[:3]:
        if type(coordinate)not in(int,float)or not math.isfinite(coordinate)or abs(coordinate)>2**31-1:raise ValueError('Invalid physical coordinate')
    if type(value[3])is not int or not 0<=value[3]<=255:raise ValueError('Invalid physical layer')
    return tuple(value)

@dataclass(frozen=True)
class TargetView:
    actor_id:int
    hp:int
    hostile:bool
    physical_position:tuple
    scene_token:str
    def __post_init__(self):
        _rid(self.actor_id);_scene(self.scene_token)
        if type(self.hp)is not int or self.hp<0:raise ValueError('Invalid target HP')
        if type(self.hostile)is not bool:raise ValueError('Hostility must be authoritative bool')
        object.__setattr__(self,'physical_position',_position(self.physical_position))

@dataclass(frozen=True)
class StatusRecord:
    buff_id:int
    source_id:int
    target_id:int
    expires_at:float
    scene_token:str
    group_id:int|None=None

class StatusRegistry:
    def __init__(self,scene_token,*,clock=time.monotonic,buff_groups=None):
        self.scene_token=_scene(scene_token);self.clock=clock;self._rows={}
        self.buff_groups=dict(buff_groups or {})
        for buff,group in self.buff_groups.items():_buff(buff);_buff(group)
    def reset(self,scene_token):
        self.scene_token=_scene(scene_token);self._rows.clear()
    def apply(self,buff_id,source_id,target_id,*,expires_at,scene_token):
        """Call only after the combat owner's accepted status application."""
        key=(_buff(buff_id),_rid(source_id),_rid(target_id));now=_time(self.clock())
        expiry=_time(expires_at);scene_token=_scene(scene_token)
        if scene_token!=self.scene_token or expiry<=now:raise ValueError('Stale status application')
        if len(self._rows)>=4096 and key not in self._rows:raise ValueError('Status registry capacity')
        self._rows[key]=StatusRecord(*key,expiry,scene_token,self.buff_groups.get(buff_id))
    def prune(self):
        now=_time(self.clock())
        for key,row in list(self._rows.items()):
            if row.expires_at<=now:del self._rows[key]
    def has(self,buff_id,source_id,target_id,*,scene_token):
        target_id=_rid(target_id)
        return target_id in self.active_targets(buff_id,source_id,scene_token=scene_token)
    def active_targets(self,buff_id,source_id,*,scene_token):
        buff_id=_buff(buff_id);source_id=_rid(source_id);_scene(scene_token)
        self.prune()
        if scene_token!=self.scene_token:return frozenset()
        return frozenset(row.target_id for row in self._rows.values()
            if row.buff_id==buff_id and row.source_id==source_id and row.scene_token==scene_token)
    def active_group_targets(self,group_id,source_id,*,scene_token):
        group_id=_buff(group_id);source_id=_rid(source_id);_scene(scene_token)
        self.prune()
        if scene_token!=self.scene_token:return frozenset()
        return frozenset(row.target_id for row in self._rows.values()
            if row.group_id==group_id and row.source_id==source_id and row.scene_token==scene_token)
    def remove(self,buff_id,source_id,target_id):
        self._rows.pop((_buff(buff_id),_rid(source_id),_rid(target_id)),None)
    def remove_actor(self,actor_id):
        actor_id=_rid(actor_id)
        for key,row in list(self._rows.items()):
            if actor_id in(row.source_id,row.target_id):del self._rows[key]

@dataclass(frozen=True)
class TrackingDecision:
    target:TargetView
    distance_squared:float
    radius:int
    status_buff_id:int|None
    status_group_id:int|None=None
    policy:str=POLICY

def select_feique_target(*,caster_id,caster_position,scene_token,candidates,statuses,
                          required_buff_id=None,required_group_id=None,selected_target_id=0,enhanced_radius=False):
    """Pure target choice apart from expiry pruning; required status has no default.

    Caller must prove which exact mark grants pursuit. Neither a parasite name
    nor any selected RID substitutes for an active own-source status. The
    enhancement flag must come from authoritative original enhancement data,
    never merely from owning a new visual heart or a client request.
    """
    caster_id=_rid(caster_id);position=_position(caster_position);scene_token=_scene(scene_token)
    if (required_buff_id is None)==(required_group_id is None):raise ValueError('Exactly one proven status ID or family is required')
    if required_buff_id is not None:required_buff_id=_buff(required_buff_id)
    if required_group_id is not None:required_group_id=_buff(required_group_id)
    if not isinstance(statuses,StatusRegistry):raise ValueError('Authoritative status registry required')
    if type(selected_target_id)is not int or not 0<=selected_target_id<2**64:raise ValueError('Invalid requested selection')
    if type(enhanced_radius)is not bool:raise ValueError('Enhancement must be authoritative bool')
    radius=ENHANCED_RADIUS if enhanced_radius else BASE_RADIUS
    candidates=list(candidates)
    if len(candidates)>4096 or any(not isinstance(v,TargetView)for v in candidates):raise ValueError('Bounded target snapshots required')
    if len({v.actor_id for v in candidates})!=len(candidates):raise ValueError('Ambiguous duplicate target snapshot')
    marked=(statuses.active_targets(required_buff_id,caster_id,scene_token=scene_token)
        if required_buff_id is not None else statuses.active_group_targets(required_group_id,caster_id,scene_token=scene_token))
    eligible=[]
    for target in candidates:
        p=target.physical_position
        if target.actor_id==caster_id or target.hp==0 or not target.hostile or target.scene_token!=scene_token or p[3]!=position[3]:continue
        distance=(p[0]-position[0])**2+(p[1]-position[1])**2
        if distance>radius**2 or target.actor_id not in marked:continue
        eligible.append(TrackingDecision(target,distance,radius,required_buff_id,required_group_id))
    if not eligible:return None
    return min(eligible,key=lambda d:(d.target.actor_id!=selected_target_id,d.distance_squared,d.target.actor_id))
