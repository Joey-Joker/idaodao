"""流风真实队友位置驱动四点地形；运动与费用/治疗共享原Tick Store。"""
from dataclasses import dataclass,replace
import copy,math
from native_career_mechanic_state import profile_fingerprint
from native_career_sequence import _sha
from native_career_target_registry import point
import native_tianxiang_fusion as f

ATTR='_tianxiang_follow_motion';HISTORY='_tianxiang_follow_packets';_SEAL=object()
POLICY='LOCAL paid Liufeng follow each1s;fresh actual peer target within30m;stop150cm;original4point ground and sameStore;no native arrival claim'

class AwaitFollow(ValueError):pass

@dataclass(frozen=True)
class Authority:
    seal:object;owner:object;controller:object;scope:tuple;kind:str;root:int;skill:int;flow:int;generation:int;ordinal:int
    packet:bytes;direction:float;behavior:int;phase:object;cast_plan:object;original_context:dict;before_generation:int
    row_hash:str;profile_hash:str;service:object;destination:tuple;target:dict;signature:str
    def __deepcopy__(self,memo):return self

class Service:
    def __init__(self,commit,proposal):
        from native_career_motion_owner import CareerMotionOwner
        self.commit=commit;self.plan=proposal;self.owner=commit.cast.owner;self.e=commit.cast.controller
        self.motion=CareerMotionOwner(self.owner,self.e);self.job=None;self.authority=None;self.prepared=None

def record_cast(commit,proposal):
    e=commit.cast.controller
    if e.profile['id']!=7:return
    previous=getattr(e,ATTR,None)
    if previous and previous.job:previous.motion.discard(previous.job)
    follow=f.current(e.state)
    if follow and proposal['spell']in f.ROOTS:setattr(e,ATTR,Service(commit,proposal))
    elif previous:setattr(e,ATTR,None)

def _target(service,context):
    from native_tianxiang_team_source import peers
    e=service.e;o=service.owner;follow=f.current(e.state)
    if not follow:return None
    if follow['target']==e.actor:
        return dict(actor=e.actor,generation=id(e),position=tuple(context['position']),lease_token=None,scope=e.scope)
    for peer in peers(o,e,context['scope'],context['position']):
        if(peer['scope'][0]==follow['target']and peer['generation']==follow['target_generation']
            and peer['lease_token']==follow['target_lease']and peer['hp'][0]>0
            and math.dist(peer['position'][:3],context['position'][:3])<=3000):
            return dict(actor=peer['scope'][0],generation=peer['generation'],position=tuple(peer['position']),
                lease_token=peer['lease_token'],scope=tuple(peer['scope']))
    return None

def _signature(a):
    return _sha((id(a.service),id(a.service.commit),a.scope,a.root,a.flow,a.generation,a.ordinal,a.packet,
        a.destination,a.target,a.original_context,a.row_hash,a.profile_hash))

def validate_authority(a,after_store=False):
    if type(a)is not Authority or a.seal is not _SEAL or a.signature!=_signature(a):raise ValueError('Actual Liufeng motion authority required')
    e=a.controller;s=a.service;o=a.owner;follow=f.current(e.state)
    from native_career_cast_bridge import _payload
    if(getattr(e,ATTR,None)is not s or s.authority is not a or not follow or follow['root']!=a.root
        or follow['flow']!=a.flow or follow['generation']!=a.generation or e.generation!=a.generation
        or e.scope!=a.scope or profile_fingerprint(e.profile)!=follow['profile']or o.c.active[0].entry_skills is not e
        or not o.c.scene_ready or not o.active()or o.store.state.powers[0][0]<=0
        or s.commit.cast.payload_sha256!=_payload(s.commit.cast)):
        raise ValueError('Liufeng paid follow source changed')
    paid=o.casts[(a.root,a.flow)]
    if paid.get('charged')is not True or paid.get('entry_generation')!=a.generation:raise ValueError('Liufeng original payment absent')
    if _target(s,a.original_context)!=a.target:raise ValueError('Liufeng peer moved or left before movement Store')
    from native_career_motion_owner import _stamp
    if a.profile_hash!=_stamp(e):raise ValueError('Liufeng profile changed')
    return e

def owned_anchor(a,action,position):
    if type(a)is not Authority:return False
    validate_authority(a)
    if action.get('source_root')!=a.root or point(position)!=a.destination:raise ValueError('Liufeng source-bound destination changed')
    return True

def prepare(e,state,context,draft):
    if e.profile['id']!=7:return state,None
    s=getattr(e,ATTR,None);follow=f.current(state);before=f.current(e.state)
    if s is None or follow is None or before is None or follow['number']==before['number']:return state,None
    target=_target(s,context)
    if target is None:raise ValueError('Liufeng current peer source unavailable')
    origin=point(context['position']);dest=target['position'];distance=math.dist(origin[:2],dest[:2])
    if distance<=150:
        if s.job:s.motion.discard(s.job);s.job=None;s.prepared=None
        return state,None
    ratio=(distance-150)/distance;destination=(origin[0]+(dest[0]-origin[0])*ratio,
        origin[1]+(dest[1]-origin[1])*ratio,dest[2],dest[3])
    from native_career_motion_owner import _hash,_stamp,_job_hash
    stage=s.plan['stages'][0]
    a=Authority(_SEAL,s.owner,e,e.scope,'historical_follow',follow['root'],follow['root'],follow['flow'],
        follow['generation'],follow['number'],stage['default'],s.plan['direction'],stage['behavior'],None,s.plan,
        copy.deepcopy(context),e.generation,_hash(stage['row']),_stamp(e),s,point(destination),target,'')
    a=replace(a,signature=_signature(a));s.authority=a
    if s.job:
        old=s.job
        reusable=(old.authority.destination==destination and old.authority.target==target
            and tuple(old.begin['physical_position'])==origin[:3]and s.owner.clock()<old.deadline)
        if reusable:
            new=replace(old,authority=a,state=copy.deepcopy(state),before_state=copy.deepcopy(e.state),before_scope=e.scope,
                before_store=copy.deepcopy(s.owner.store.state),store_base=copy.deepcopy(draft),before_powers=s.motion._actual_powers(),signature='')
            new=replace(new,signature=_job_hash(new))
            for key,value in list(s.motion.jobs.items()):
                if value is old:s.motion.jobs[key]=new
            s.job=new;s.prepared=None
        else:s.motion.discard(old);s.job=None;s.prepared=None
    if s.job is None:
        s.job=s.motion.begin(a,[dict(kind='movement',mode='return_anchor',destination=list(destination),source_root=a.root)],
            state,dict(context,store_draft=draft))
    s.prepared=s.motion.poll_prepare(s.job)
    if s.prepared is None:raise AwaitFollow('Liufeng awaits actual four-point follow terrain')
    s.motion.validate(s.prepared)
    return copy.deepcopy(s.prepared.state),s.prepared

def merge_store(p,draft):return p.job.authority.service.motion.merge_store_draft(p,draft)if p else draft
def validate_store(p,draft):
    if p:p.job.authority.service.motion.validate_store_draft(p,draft)

def installed(tick):
    p=tick.tianxiang_follow_motion
    if p is None:return []
    s=p.job.authority.service
    if tick.owner.store.state is not tick.store:raise ValueError('Liufeng follow Store not installed')
    s.motion.install_after_store(p,committed_store=tick.store);s.job=None;s.prepared=None
    history=getattr(s.owner.c,HISTORY,None)
    if history is None:history={};setattr(s.owner.c,HISTORY,history)
    history[p.packet]=(s,p.job.authority.ordinal)
    while len(history)>32:history.pop(next(iter(history)))
    s.owner.emit('liufeng_follow_motion_committed',root=p.job.authority.root,number=p.job.authority.ordinal,
        endpoint=p.path[-1],arrival_verified=False,policy=POLICY)
    return [p.packet]

def accepted(owner,packet):
    row=getattr(owner.c,HISTORY,{}).get(packet)
    if row is None:return None
    s,number=row;follow=f.current(s.e.state)
    return [packet]if getattr(s.e,ATTR,None)is s and follow and follow['number']>=number else[]

def movement_request(c,mid,inner):
    if mid!=4 or not c.active:return None
    e=c.active[0].entry_skills
    if e is None or not f.current(e.state):return None
    follow=f.current(e.state)
    if follow['profile']!=profile_fingerprint(e.profile)or e.scope!=tuple(follow['scope'])or not c.scene_ready:return None
    s=getattr(e,ATTR,None)
    if s is None or s.owner.store.state.powers[0][0]<=0:return None
    from native_career_tick_owner import _snapshot
    context=_snapshot(s.owner,e)
    if f.active(s.owner,e,context)is None:return None
    probe=copy.copy(c.movement);probe.observe(mid,inner)
    return []
