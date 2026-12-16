"""Typed actual TX umbrella anchors;no guessed actor/native arrival.

Retreat origin is its original paid Cast's fresh native owner pose. Spin's
LOCAL endpoint uses true issued121081,accepted facing,original1200 geometry
and the existing four native terrain points. Its one Phase Store installs
the anchor;later ref1 selection/blink/gather need that exact capability.
"""
from dataclasses import dataclass,replace
import copy,math
from native_career_action_read import now as action_now
from native_career_mechanic_state import NAMESPACE,profile_fingerprint
from native_career_sequence import _sha
from native_career_target_registry import point
from native_entry_motion import sample,MAX_STEP

SPIN=12108001;FIRST=12108101;RETREAT=12111001;EMPOWER=12106001
ATTR='_career_umbrella_source';KEY='career_umbrella_sources';_SEAL=object()
POLICY='LOCAL true original umbrella phase/native4point ground anchor;not client physics arrival or spawned actor'
def enabled(e):return bool(e.profile.get('_description_semantics_enabled')is True and e.profile['id']==7)
def _statuses(state):return(state or{}).get(NAMESPACE,{}).get('7',{}).get('statuses',{})
def _state(state):return state.setdefault('status',{}).setdefault(KEY,{})
def _service(e):
    s=getattr(e,ATTR,None)
    if s is None:s=Service(e);setattr(e,ATTR,s)
    return s
@dataclass(frozen=True)
class Anchor:
    seal:object;token:str;owner:object;entry:object;scope:tuple;profile:str;session:object
    root:int;flow:int;generation:int;position:tuple;wire:tuple;origin:tuple;until:float
    raw:object;phase:object;signature:str
    def __deepcopy__(self,memo):return self
def _signature(a):return _sha(dict(token=a.token,scope=a.scope,profile=a.profile,session=a.session,
    root=a.root,flow=a.flow,generation=a.generation,position=a.position,wire=a.wire,origin=a.origin,
    until=a.until,raw=a.raw,phase=id(a.phase),policy=POLICY))
def _new(owner,e,context,root,flow,generation,position,wire,origin,until,*,raw=None,phase=None):
    s=_service(e);_trim(s)
    if len(s.ready)>=128:raise ValueError('Bounded active actual umbrella anchor ledger full')
    identity=(id(e),context['scope'],root,flow,generation,position,wire,origin,raw)
    a=Anchor(_SEAL,'umbrella:'+_sha(identity),owner,e,tuple(context['scope']),profile_fingerprint(e.profile),
        getattr(owner.c,'session_nonce',None),root,flow,generation,point(position),point(wire),point(origin),until,raw,phase,'')
    return replace(a,signature=_signature(a))
class Service:
    def __init__(self,e):self.e=e;self.pending={};self.ready={};self.committed={};self.notified=set()
def _trim(s):
    e=s.e;now=action_now(e);fp=profile_fingerprint(e.profile)
    for token,a in list(s.ready.items()):
        if now>=a.until or a.scope!=e.scope or a.profile!=fp or getattr(a.owner.c,'session_nonce',None)!=a.session:
            s.ready.pop(token,None);s.committed.pop(token,None)
def _blink(e,owner,state=None):
    blink=_statuses(e.state if state is None else state).get('spin_blink')
    pair=_service(e).committed.get((blink or{}).get('anchor_token'))
    if not blink or not pair or not action_now(e)<blink['until']:raise ValueError('Actual committed spin-hit umbrella blink lease required')
    a=_valid(pair[0],e,owner)
    if(point(blink['position'])!=a.position or tuple(blink['scope'])!=a.scope
       or(blink['source_flow'],blink['source_generation'])!=(a.flow,a.generation)):
        raise ValueError('Actual spin-hit source anchor identity changed')
    return blink,a

def _valid(a,e,owner,*,pending=False):
    if(not enabled(e)or a.seal is not _SEAL or a.signature!=_signature(a)or a.entry is not e or a.owner is not owner
       or a.scope!=e.scope or a.profile!=profile_fingerprint(e.profile)or getattr(owner.c,'session_nonce',None)!=a.session
       or owner.c.active[0].entry_skills is not e or owner.c.profile is not e.profile or not owner.c.scene_ready
       or not owner.active()or owner.store.state.powers[0][0]<=0 or not action_now(e)<a.until):
        raise ValueError('Actual umbrella source scope/profile/role/lifetime changed')
    cast=owner.casts.get((a.root,a.flow))
    if not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=a.generation:
        raise ValueError('Actual original paid umbrella cast lifetime required')
    if pending:
        if e.authorize(a.raw)is not a.phase or a.phase.get('done')or e.generation!=a.generation:
            raise ValueError('Original issued umbrella ground phase revoked')
    else:
        pair=_service(e).committed.get(a.token)
        if not pair or pair[0]is not a or pair[1]not in getattr(e,'_career_action_installed',{}):
            raise ValueError('Actual umbrella original Store receipt missing')
    return a

def adapt(e,plan,context):
    if not enabled(e):return plan
    if plan['spell']==EMPOWER and _statuses(e.state).get('spin_blink'):
        blink,a=_blink(e,e._career_cast_owner)
        if RETREAT not in e.profile.get('skills',())or not e.handles(RETREAT):raise ValueError('Learned original return behavior configuration required')
        from native_career_sequence import _stage
        st=_stage(e,EMPOWER,EMPOWER,hold=0,delay=0)
        behavior=e.row(12111201)['behaviorID']
        if behavior!=121112:raise ValueError('Original return behavior121112 changed')
        st.update(override=behavior,career_actual_phase_precast_required=False)
        st['row']['_current_owned_spin_blink']=dict(anchor=a.token,original_return_behavior=behavior,
            original_return_root=RETREAT,original_return_row_sha256=_sha(e.row(12111201)),
            policy='LOCAL existing learned same-career return behavior on actual empowered root;no child skill admission')
        plan['stages']=[st];return plan
    if plan['spell']!=RETREAT:return plan
    from native_career_sequence import _stage
    owner=e._career_cast_owner;before=_statuses(e.state).get('umbrella_return');after=_statuses(plan['state'])
    if before:
        token=(e.state or{}).get('status',{}).get(KEY,{}).get('retreat')
        pair=_service(e).committed.get(token);a=_valid(pair[0],e,owner)if pair else None
        if not a or point(before['position'])!=a.position:raise ValueError('Current real retreat anchor capability required')
        st=_stage(e,RETREAT,12111201,hold=0,delay=0);row=st['row']
        from native_entry_skills import args
        removed=[];fn=row['functions']['NeedsStatusFunc']
        for frame in fn.get('frames',()):
            cond=frame.get('conditions',());ops=frame.get('operations',())
            if(len(cond)==2 and cond[0]['operation_name']=='IsHaveBuff'and args(cond[0])==['EventSource','ID','121111','Stack','1','Source','All','>=','0','True']
               and cond[1]['operation_name']=='Not'and len(ops)==1 and ops[0]['operation_name']=='BlockEvent'and args(ops[0])==['All']):removed.append(frame)
        if len(removed)!=1:raise ValueError('Exact original return Buff121111 gate required')
        fn['frames']=[f for f in fn['frames']if f not in removed]
        row['_current_real_umbrella_return']=dict(anchor=a.token,original_frames=copy.deepcopy(removed),policy='current committed own10s umbrella lease replaces exact old native Buff predicate')
        st['career_actual_phase_precast_required']=True;plan['stages']=[st];return plan
    lease=after.get('umbrella_return')
    if not lease or point(lease['position'])!=point(context['position']):raise ValueError('Actual new retreat native origin required')
    native=sample(owner,tuple(context['scope']));wire=point(native['position'])
    a=_new(owner,e,context,RETREAT,plan['flow'],plan['generation'],context['position'],wire,context['position'],lease['until'])
    _service(e).ready[a.token]=a;_state(plan['state'])['retreat']=a.token
    plan['stages']=[_stage(e,RETREAT,12111101)];return plan

def record_cast(prepared,proposal):
    if prepared is None:return
    from native_wanxiang_team_source import record_cast as record_wanxiang_cast
    record_wanxiang_cast(prepared)
    from native_career_cast_bridge import Commit,_SEAL as CAST_SEAL,_payload
    if type(prepared)is not Commit or prepared.seal is not CAST_SEAL:raise ValueError('Sealed original umbrella Cast required')
    e=prepared.cast.controller
    from native_changsheng_five_source import record_cast as record_actual_manual_chain
    record_actual_manual_chain(prepared,proposal)
    if e.profile.get('id')==9:
        from native_yihua_return_owner import record_cast as record_yihua_return
        record_yihua_return(prepared,proposal);return
    if e.profile.get('id')==1:
        from native_taibai_return_owner import record_cast as record_taibai_return
        record_taibai_return(prepared,proposal);return
    if not enabled(e):return
    if proposal['spell']==12114001:
        from native_career_tianxiang_mark_channel import record_cast as record_mark_cast
        record_mark_cast(prepared,proposal);return
    if proposal['spell']==SPIN:
        from native_career_umbrella_channel import record_cast as record_spin_cast
        record_spin_cast(prepared,proposal);return
    if proposal['spell']!=RETREAT:return
    token=prepared.action.state.get('status',{}).get(KEY,{}).get('retreat');s=_service(e);a=s.ready.get(token)
    if a is None or a.generation!=proposal['generation']:return
    if(prepared.action.token not in getattr(e,'_career_action_installed',{})or prepared.cast.owner.store.state is not prepared.store
       or a.signature!=_signature(a)or a.position!=point(prepared.cast.mechanic_context['position'])
       or prepared.cast.payload_sha256!=_payload(prepared.cast)):
        raise ValueError('Actual original retreat Cast Store/pose receipt required')
    s.committed[a.token]=(a,prepared.action.token)

def prepare_context(owner,e,raw,phase,context):
    """Original accepted DEFAULT preflight ->(waiting,fresh context)."""
    if not enabled(e)or phase['root']not in(SPIN,RETREAT):return False,context
    if phase['root']==RETREAT:return False,context
    s=_service(e);out=copy.deepcopy(context)
    if phase['skill']!=FIRST:
        token=(e.state or{}).get('status',{}).get(KEY,{}).get(f'spin:{phase["flow"]}:{phase["generation"]}')
        pair=s.committed.get(token)
        if pair:
            a=_valid(pair[0],e,owner);out.update(umbrella_token=a.token,umbrella_position=a.position,umbrella_policy=POLICY)
        return False,out
    if e.authorize(raw)is not phase or phase.get('done'):raise ValueError('Actual unconsumed first spin phase required')
    job=s.pending.get(raw)
    if job is None:
        from native_career_motion_owner import authorize_phase
        authority=authorize_phase(owner,e,raw,phase,context);cast=owner.casts[(SPIN,phase['flow'])]
        direction=cast['request']['caster_direction'];native=sample(owner,tuple(context['scope']));origin=point(context['position']);wire=point(native['position'])
        from world_mob_targeting import decode_geometry
        from native_career_sequence import resolve_phase_row
        row=resolve_phase_row(e,phase,context);g=decode_geometry(row['raw_hex'])
        if(g['range'],g['width'],g['refPoint'],g['cooperatorType'])!=(1200.,600.,0,4):raise ValueError('Original first umbrella geometry1200/600 required')
        end=(origin[0]+math.cos(direction)*1200,origin[1]+math.sin(direction)*1200)
        points=tuple(dict(key=f'umbrella:{phase["flow"]}:{phase["generation"]}:{i}',
            x=round(origin[0]+(end[0]-origin[0])*i/3),y=round(origin[1]+(end[1]-origin[1])*i/3),layer=origin[3])for i in range(4))
        ticket=owner.terrain.request(context['scope'][2],e.actor,context['scope'][1],list(points),wire[2])
        job=dict(owner=owner,raw=raw,phase=phase,authority=authority,scope=tuple(context['scope']),generation=e.generation,
            profile=profile_fingerprint(e.profile),origin=origin,wire=wire,points=points,ticket=ticket,terrain=owner.terrain,
            started=action_now(e),deadline=min(phase['expires'],action_now(e)+3),anchor=None)
        job['signature']=_job_signature(job)
        s.pending[raw]=job
    _job_valid(e,job)
    if job['anchor']is None:
        answer=job['terrain'].take(job['ticket'])
        if answer is None:return True,out
        if type(answer)is not dict or answer.get('scene')!=job['scope'][2]or len(answer.get('points',()))!=4:raise ValueError('Exact umbrella native4point reply required')
        rows={r.get('key'):r for r in answer['points']};prev=job['origin'][2]
        if len(rows)!=4:raise ValueError('Duplicate umbrella terrain point')
        for q in job['points']:
            r=rows.get(q['key']);z=r.get('physical_z')if r else None;wz=r.get('wire_z')if r else None
            if(not r or r.get('ok')is not True or any(r.get(k)!=q[k]for k in('x','y'))or r.get('layer',q['layer'])!=q['layer']
               or any(type(v)not in(int,float)or not math.isfinite(v)for v in(z,wz))or abs(z-prev)>MAX_STEP):
                raise ValueError('Original scoped umbrella native ground/path unavailable')
            prev=z
        last=job['points'][-1];position=(last['x'],last['y'],z,last['layer']);wire=(last['x'],last['y'],round(wz),last['layer'])
        a=_new(owner,e,context,SPIN,phase['flow'],phase['generation'],position,wire,job['origin'],job['started']+10,raw=raw,phase=phase)
        job['anchor']=a;s.ready[a.token]=a
    a=_valid(job['anchor'],e,owner,pending=True);out.update(umbrella_token=a.token,umbrella_position=a.position,umbrella_policy=POLICY)
    return False,out

def _job_valid(e,j):
    if(j['signature']!=_job_signature(j)or e.scope!=j['scope']or e.generation!=j['generation']or e.authorize(j['raw'])is not j['phase']or j['phase'].get('done')
       or profile_fingerprint(e.profile)!=j['profile']or j['owner'].terrain is not j['terrain']or action_now(e)>=j['deadline']):
        raise ValueError('Original umbrella pending source expired/revoked')
    native=sample(j['owner'],j['scope'])
    if point((*native['physical_position'],native['position'][3]))!=j['origin']:raise ValueError('Original umbrella launch body moved while pending')
def _job_signature(j):return _sha(dict(owner=id(j['owner']),raw=j['raw'],phase=id(j['phase']),scope=j['scope'],
    generation=j['generation'],profile=j['profile'],origin=j['origin'],wire=j['wire'],points=j['points'],
    ticket=j['ticket'],terrain=id(j['terrain']),started=j['started'],deadline=j['deadline']))

def poll_one(e,raw,j,*,notify=True):
    s=_service(e)
    if s.pending.get(raw)is not j:return []
    try:
        _job_valid(e,j)
        pending,_=prepare_context(j['owner'],e,raw,j['phase'],dict(scope=j['scope'],position=j['origin']))
        if not pending and raw not in s.notified:
            if notify:s.notified.add(raw)
            return [raw]
    except ValueError:
        s.pending.pop(raw,None);s.notified.discard(raw)
        if e.authorize(raw)is j['phase']:e.cancel('umbrella_ground_source_rejected')
    return []

def poll(e):
    if not enabled(e):return []
    s=_service(e);_trim(s);out=[]
    for raw,j in list(s.pending.items()):out.extend(poll_one(e,raw,j))
    return out
def waiting(e):return bool(enabled(e)and _service(e).pending)

def _phase_anchor(owner,e,phase,context):
    token=context.get('umbrella_token');s=_service(e);a=s.ready.get(token)
    if a is not None and phase['skill']==FIRST and a.raw in s.pending:
        _job_valid(e,s.pending[a.raw]);return _valid(a,e,owner,pending=True)
    pair=s.committed.get(token)
    if not pair:raise ValueError('Real original umbrella source capability required')
    a=_valid(pair[0],e,owner)
    if(a.root,a.flow,a.generation)!=(phase['root'],phase['flow'],phase['generation']):raise ValueError('Original umbrella cast identity changed')
    return a
def phase_origin(owner,e,phase,row,context):
    if phase['root']==RETREAT:
        token=(e.state or{}).get('status',{}).get(KEY,{}).get('retreat');pair=_service(e).committed.get(token)
        if not pair:raise ValueError('Actual original retreat anchor missing')
        a=_valid(pair[0],e,owner)
        if(a.flow,a.generation)!=(phase['flow'],phase['generation']):raise ValueError('Actual retreat first-stage origin changed')
        return a.position
    a=_phase_anchor(owner,e,phase,context)
    return a.position if row['selection']['refPoint']==1 else point(context['position'])
def prepare_builder(e,phase,row,facts,builder):
    if e.profile.get('id')==9:
        from native_yihua_return_owner import prepare_builder as yihua_return_builder
        return yihua_return_builder(e,phase,facts,builder)
    if e.profile.get('id')==1:
        from native_taibai_return_owner import prepare_builder as taibai_return_builder
        return taibai_return_builder(e,phase,facts,builder)
    if not enabled(e)or phase['root']!=SPIN:return builder
    if facts.get('umbrella_token'):
        a=_phase_anchor(e._career_cast_owner,e,phase,facts)
        _state(builder.state)[f'spin:{phase["flow"]}:{phase["generation"]}']=a.token
    return builder
def record_hit(p,primary):
    if p is not None and p.controller.profile.get('id')==1:
        from native_taibai_return_owner import consume_hit as taibai_return_hit
        taibai_return_hit(p,primary);return
    if p is None or not enabled(p.controller):return
    if p.issued['root']==12104001:
        from native_career_tianxiang_explosions import capture as blood_explosion_hit
        blood_explosion_hit(p,primary);return
    if p.issued['root']==12114001:
        from native_career_tianxiang_mark_channel import capture as mark_hit
        mark_hit(p,primary);return
    if p.issued['root']!=SPIN or not primary or not primary['damage']:return
    a=_phase_anchor(p.owner,p.controller,p.issued,p.facts)
    blink=_statuses(p.builder.state).get('spin_blink')
    if blink:blink.update(anchor_token=a.token,source_flow=a.flow,source_generation=a.generation,scope=a.scope)
    for action in p.builder.actions:
        if action.get('kind')=='movement'and action.get('mode')=='pull_targets'and action.get('source_root')==SPIN:
            action.update(kind='umbrella_gather_request',mode='gather_to_owned_umbrella',anchor_token=a.token,
                target_generation=p.facts['target_generation'],maximum_range_cm=3000,policy=POLICY)
def installed(commit):
    from native_wanxiang_description_source import record_phase as record_wanxiang_phase
    record_wanxiang_phase(commit)
    if commit is None:return
    p=commit.phase;e=p.controller
    if e.profile.get('id')==11:
        from native_xueyi_description_source import record_phase as xueyi_description_phase
        xueyi_description_phase(commit);return
    if e.profile.get('id')==9:
        from native_yihua_description_source import record_phase as yihua_description_phase
        yihua_description_phase(commit)
        from native_yihua_return_owner import record_phase as yihua_return_phase
        yihua_return_phase(commit);return
    if e.profile.get('id')==1:
        from native_taibai_return_owner import record_phase as taibai_return_phase
        taibai_return_phase(commit);return
    if not enabled(e):return
    if p.issued['root']==12104001:
        from native_career_tianxiang_explosions import installed as install_blood_explosion
        install_blood_explosion(commit);return
    if p.issued['root']==12114001:
        from native_career_tianxiang_mark_channel import installed as install_mark_hit
        install_mark_hit(commit);return
    if p.issued['root']!=SPIN:return
    token=commit.action.state.get('status',{}).get(KEY,{}).get(f'spin:{p.issued["flow"]}:{p.issued["generation"]}')
    s=_service(e);a=s.ready.get(token)
    if a is None:return
    if token in s.committed:return
    if(commit.action.token not in getattr(e,'_career_action_installed',{})or p.owner.store.state is not commit.store
       or a.signature!=_signature(a)or a.scope!=p.scope or p.issued is not a.phase):raise ValueError('Actual umbrella same-phase Store receipt required')
    s.committed[a.token]=(a,commit.action.token);s.pending.pop(a.raw,None);s.notified.discard(a.raw)

def return_anchor(authority,action,position):
    if authority.root!=EMPOWER:return False
    from native_career_motion_owner import Authority,_SEAL as MOTION_SEAL,_authority
    if type(authority)is not Authority or authority.seal is not MOTION_SEAL:return False
    try:_authority(authority)
    except ValueError:return False
    e=authority.controller;owner=authority.owner
    cast=(authority.cast_plan or{}).get('_career_cast');source=cast.before_state if cast is not None else e.state
    blink=_statuses(source).get('spin_blink');pair=_service(e).committed.get((blink or{}).get('anchor_token'))
    if not blink or not pair:return False
    a=_valid(pair[0],e,owner)
    at=cast.mechanic_context['now']if cast is not None else action_now(e)
    return bool(at<blink['until']and point(position)==a.position and tuple(blink['scope'])==a.scope
        and(blink['source_flow'],blink['source_generation'])==(a.flow,a.generation))

def filter_row(e,root,row):
    if not enabled(e)or root!=EMPOWER or row['id']!=EMPOWER or not _statuses(e.state).get('spin_blink'):return row
    blink,a=_blink(e,e._career_cast_owner)
    from native_entry_skills import args
    out=copy.deepcopy(row);fn=out['functions']['NeedsStatusFunc'];removed=[]
    for frame in fn.get('frames',()):
        c=frame.get('conditions',());ops=frame.get('operations',())
        if(len(c)==2 and c[0]['operation_name']=='IsHaveBuff'and args(c[0])==['EventSource','Category','17','Stack','1','Source','All','>=','0','True']
           and c[1]['operation_name']=='Not'and any(op['operation_name']=='BlockEvent'and args(op)==['All']for op in ops)):
            removed.append(frame)
    if len(removed)!=1:raise ValueError('Exact old empowered healing-category gate required')
    fn['frames']=[f for f in fn['frames']if f not in removed]
    out['_current_owned_spin_gate']=dict(anchor=a.token,original_frames=removed,policy='real original spin-hit umbrella lease replaces exact obsolete healing-only gate')
    return out

def gather_center(authority,action):
    if action.get('kind')!='umbrella_gather_request'or action.get('source_root')!=SPIN:return None
    from native_career_target_motion import _source_authority
    try:_source_authority(authority)
    except (ValueError,AttributeError):return None
    e=authority.controller;owner=authority.owner;token=action.get('anchor_token');s=_service(e)
    a=s.ready.get(token)
    if a is not None and a.raw in s.pending:
        if authority.kind=='effect':
            state=authority.source.state
            marker=state.get('status',{}).get(KEY,{}).get(f'spin:{a.flow}:{a.generation}')
            blink=_statuses(state).get('spin_blink')
            if(marker!=a.token or not blink or blink.get('anchor_token')!=a.token
               or point(blink['position'])!=a.position or authority.ordinal!=a.phase['ordinal']
               or action not in authority.actions):return None
        elif authority.packet!=a.raw:return None
        _job_valid(e,s.pending[a.raw]);_valid(a,e,owner,pending=True)
    else:
        pair=s.committed.get(token)
        if not pair:return None
        a=_valid(pair[0],e,owner)
    if(authority.root,authority.flow,authority.generation)!=(SPIN,a.flow,a.generation):return None
    return a.position
