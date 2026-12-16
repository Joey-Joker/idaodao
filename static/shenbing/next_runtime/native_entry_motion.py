"""Explicit offline 3m ground dodge for four source-incomplete career moves.

Original root gates/cost/CD remain owned by EntrySkills. A bounded native
ground query precedes event31; the original shared FORWARD dodge behavior
11061 is selected per cast with59/58. No global resource, position, spawn,
teleport or movement-save edit occurs. Issuance is not physical-arrival proof.
"""
import math,struct
from skill_behavior_protocol import with_behavior
from skill_movement_protocol import MovePoint,build_move_event
from common_motion_protocol import append_events,build_ascend_event,build_smash_event

IDS=frozenset((13117001,20004001,11141034,11160301))
ROLLS={1107005:(11061,0.),1107006:(11060,math.pi),1107007:(11062,math.pi/2),1107008:(11063,-math.pi/2),
       1107001:(11060,math.pi),1107002:(11061,0.),1107003:(11062,math.pi/2),1107004:(11063,-math.pi/2)}
POLICY='offline-missing-career-motion-ground-forward300-v1'
DISTANCE=300;FORWARD_BEHAVIOR=11061;QUERY_SECONDS=1.5
MAX_STEP=80;MAX_DRIFT=60;MAX_JOBS=8
MAX_COMMIT_RETRIES=3;COMMIT_SECONDS=5.

def emit(r,name,**values):
    try:r.emit(name,**values)
    except OSError:pass

def controller(r):return getattr(r.c.active[0],'entry_skills',None)
def jobs(r):
    if not hasattr(r,'_entry_motion_jobs'):r._entry_motion_jobs={}
    return r._entry_motion_jobs
def key(phase):return phase['generation'],phase['root'],phase['flow'],phase['ordinal']

def build(packet,points,direction,behavior=FORWARD_BEHAVIOR):
    """Compose only our known direction template,59/58 and native event31."""
    result=with_behavior(packet,behavior)
    if points:
        event=build_move_event(points,direction)
        result=bytearray(result[:-8]+event+result[-8:]);result[37]+=1
        struct.pack_into('>I',result,0,len(result));result=bytes(result)
    return result

def common_geometry(phase):
    """Original Soar A/B offsets; other geometry is explicit offline policy.

    Original virtual speed/650 scaling and collision are not recovered here.
    We use factor1 (reference speed650), never reinterpret Slide gravity as
    distance. Unsupported server Ascend uses a separately named 3m/2.8m leap.
    """
    ops=phase.get('common_motion_operations',[])
    soar=next((op for op in ops if op['operation']=='Soar'),None)
    if soar:
        a,b,c,d=soar['arguments']
        return dict(kind='soar',distance=float(a),height=float(b),air_seconds=2.,
                    policy='offline-soar-reference650-offset-owned-landing31-v2')
    if any(op['operation']=='Smash'for op in ops):
        return dict(kind='smash',distance=0.,height=0.,air_seconds=0.,policy='offline-native-ground-smash-path-v1')
    if any(op['operation']in('Ascend','Slide')for op in ops):
        return dict(kind='leap',distance=300.,height=280.,air_seconds=2.,policy='offline-missing-ascend-slide-forward300-up280-v1')
    return None

def sample(r,scope):
    if (not r.c.scene_ready or r.mall.actor!=scope[0]or r.c.npcs.scene!=scope[2]
        or r.store.state.powers[0][0]<=0 or r.store.state.travel.get('pending')is not None):raise ValueError('motion_owner_scene_changed')
    ctx=r.store.state.travel.get('instance')
    if (ctx['id']if ctx else 0)!=scope[3]or ctx and ctx['map_id']!=scope[1]:raise ValueError('motion_instance_changed')
    s=r.terrain.player_sample(scope[2],scope[0],scope[1])if r.terrain else None
    if not s:raise ValueError('motion_fresh_native_position_missing')
    if (len(s.get('physical_position',()))!=3 or len(s.get('position',()))!=4 or
        any(type(v)not in(int,float)or not math.isfinite(v)for v in(*s['physical_position'],*s['position']))):
        raise ValueError('motion_invalid_native_position')
    return s

def prepare(r,packet,phase,context):
    from native_shenbing_active_dispatch import prepare as prepare_shenbing
    shenbing=prepare_shenbing(r,packet,phase,context)
    if shenbing is not None:return shenbing
    if phase['root']==1101091:
        from native_first_jump import prepare as prepare_first_jump
        return prepare_first_jump(r,packet,phase,context)
    geometry=common_geometry(phase)
    if phase['kind']!='default'or phase['root']not in IDS|ROLLS.keys()and geometry is None:return None
    e=controller(r);k=key(phase);scope=context['scope']
    if e is None or not e.handles(phase['root'])or e.authorize(packet)is not phase:raise ValueError('Unowned career motion phase')
    pending=jobs(r);job=pending.get(k)
    if job is None:
        s=sample(r,scope);cast=r.casts.get((phase['root'],phase['flow']))
        if cast is None:raise ValueError('motion_entry_cast_missing')
        direction=cast['request']['caster_direction']
        if type(direction)not in(int,float)or not math.isfinite(direction):raise ValueError('motion_direction_invalid')
        if len(pending)>=MAX_JOBS:raise ValueError('motion_query_bound')
        behavior,offset=ROLLS.get(phase['root'],(FORWARD_BEHAVIOR,0.))
        distance_total=geometry['distance']if geometry else DISTANCE
        if not math.isfinite(distance_total)or not 0<=distance_total<=3000:raise ValueError('bounded_common_motion_distance')
        if geometry and(not math.isfinite(geometry['height'])or not 0<=geometry['height']<=3000):raise ValueError('bounded_common_motion_height')
        wire=s['position'];points=[]
        for i in range(4):
            distance=distance_total*i/3
            points.append(dict(key=f'entry-motion:{phase["generation"]}:{phase["flow"]}:{i}',
                x=round(wire[0]+math.cos(direction+offset)*distance),y=round(wire[1]+math.sin(direction+offset)*distance),layer=wire[3]))
        error=None
        try:ticket=r.terrain.request(scope[2],scope[0],scope[1],points,wire[2])
        except (ValueError,OSError)as exc:ticket=None;error=str(exc)
        job=dict(packet=packet,phase=phase,owner=e,scope=scope,begin=s,points=points,ticket=ticket,
            deadline=r.clock()+QUERY_SECONDS,direction=direction,answer=None,failed=None,retry_at=0,
            attempts=0,commit_deadline=r.clock()+COMMIT_SECONDS,behavior=behavior,geometry=geometry)
        pending[k]=job
        if not ticket:job['failed']='motion_ground_query_unavailable'+(':'+error if error else '')
        emit(r,'career_motion_ground_requested',root=phase['root'],flow=phase['flow'],policy=POLICY,
            distance=distance_total,points=len(points),native_position_verified=False,common_geometry=geometry)
    if job['owner']is not e or job['scope']!=scope:raise ValueError('motion_scope_changed')
    if job['answer']is None and job['failed']is None:
        try:job['answer']=r.terrain.take(job['ticket'])
        except (ValueError,OSError)as exc:job['failed']='motion_ground_result_unavailable:'+str(exc)
        if job['answer']is None and r.clock()>=job['deadline']:job['failed']='motion_ground_query_timeout'
    if job['answer']is None and job['failed']is None:return dict(pending=True)
    points=[];reason=job['failed']
    if reason is None:
        try:
            s=sample(r,scope);answer=job['answer'];old=job['begin'];wire=s['position']
            if (wire[3]!=old['position'][3]or math.dist(s['physical_position'][:2],old['physical_position'][:2])>MAX_DRIFT):
                raise ValueError('motion_start_changed_during_query')
            if answer.get('scene')!=scope[2]or len(answer.get('points',()))!=len(job['points']):raise ValueError('motion_ground_scope_or_count')
            rows={p['key']:p for p in answer['points']}
            if len(rows)!=4:raise ValueError('motion_ground_key_collision')
            previous=None;geometry=job['geometry'];factor=s.get('z_factor')
            if geometry and factor not in(1,2):
                ratio=s['physical_position'][2]/wire[2]if wire[2]else None
                factor=next((f for f in(1,2)if ratio is not None and abs(ratio-f)<.01),None)
                if factor is None:raise ValueError('motion_native_z_factor_missing')
            for i,q in enumerate(job['points']):
                p=rows.get(q['key'])
                if (p is None or p.get('ok')is not True or p.get('x')!=q['x']or p.get('y')!=q['y']or
                    p.get('layer',q['layer'])!=q['layer']or
                    any(type(p.get(f))not in(int,float)or not math.isfinite(p[f])for f in('wire_z','physical_z'))):
                    raise ValueError('motion_untrusted_ground_point')
                if geometry is None:
                    if i==0 and abs(p['physical_z']-s['physical_position'][2])>MAX_STEP:raise ValueError('motion_not_grounded')
                    if previous is not None and abs(p['physical_z']-previous)>MAX_STEP:raise ValueError('motion_ground_step_too_high')
                    z=round(p['wire_z'])
                else:
                    start_z=s['physical_position'][2]
                    if geometry['kind']=='smash':physical_z=start_z+(p['physical_z']-start_z)*i/3
                    else:physical_z=start_z+geometry['height']*i/3
                    if physical_z+MAX_STEP<p['physical_z']:raise ValueError('motion_path_below_native_ground')
                    z=round(physical_z/factor)
                previous=p['physical_z'];points.append(MovePoint(q['x'],q['y'],z,q['layer']))
            # Start from the latest actual client sample, never an issued
            # endpoint. Intermediate heights remain original query results.
            points[0]=MovePoint(round(wire[0]),round(wire[1]),round(wire[2]),wire[3])
            if geometry:
                events=([build_smash_event()]if geometry['kind']=='smash'else[build_ascend_event()])
                reply=append_events(packet,[*events,build_move_event(points,job['direction'])])
            elif phase['root']in ROLLS:reply=append_events(packet,[build_move_event(points,job['direction'])])
            else:reply=build(packet,points,job['direction'],job['behavior'])
        except ValueError as error:reason=str(error)
    if reason is not None:
        points=[];reply=packet if geometry or phase['root']in ROLLS else build(packet,[],job['direction'],job['behavior'])
    return dict(pending=False,packet=reply,job_key=k,points=points,reason=reason,
                issued_motion=bool(points),native_position_verified=False,policy=geometry['policy']if geometry else POLICY,
                air_seconds=geometry['air_seconds']if geometry else 0.,distance=geometry['distance']if geometry else DISTANCE,
                peak_height=geometry['height']if geometry else 0.)

def clear_failed_air_state(r,phase,result,state,packets):
    """Quote marker cleanup on the caller's clone; never revoke an active lift.

    A terrain-rejected Common path did not create air geometry. Its original
    phase may still add charge markers; letting them survive blocks recovery
    and the next grounded cast. Costs and durable state stay with the caller.
    """
    e=controller(r)
    if (not result or result.get('pending')or result.get('issued_motion')
        or result.get('air_seconds',0)<=0 or not e or phase['root']not in e.common_entries):return
    lease=getattr(r,'_air_landing',None)
    if lease and lease.get('owner')is e and lease.get('scope')==e.scope and r.clock()<lease['deadline']:return
    from native_buff_protocol import build_buff_remove
    for bid in(11007,11008,11053):
        old=state['buffs'].get(str(e.actor),{}).pop(str(bid),None)
        if old and old.get('native'):packets.append(build_buff_remove(e.actor,bid,old['serial']))
    state['combos'].pop('1101700',None);state['air_until']=0.
    state['status'].pop('owned_air_geometry',None)

def committed(r,phase,result,*,accepted=True):
    from native_shenbing_active_dispatch import committed as committed_shenbing
    if committed_shenbing(r,phase,result,accepted=accepted):return
    if not result or result.get('pending'):return
    if result.get('first_jump_native45'):return
    job=jobs(r).get(result['job_key'])
    if job and result.get('issued_motion')and result.get('air_seconds',0)>0:
        from native_entry_landing import arm
        arm(r,phase,job)
    jobs(r).pop(result['job_key'],None)
    emit(r,'career_motion_issued',root=phase['root'],flow=phase['flow'],policy=result['policy'],
        distance=result['distance'],behavior=ROLLS.get(phase['root'],(FORWARD_BEHAVIOR,0))[0],issued_motion=result['issued_motion'],reason=result['reason'],
        peak_height=result['peak_height'],
        points=[[p.x,p.y,p.z,p.layer]for p in result['points']],native_position_verified=False)

def poll(r):
    from native_entry_landing import poll as poll_landing
    pending=jobs(r);packets=poll_landing(r);e=controller(r)
    from native_shenbing_active_dispatch import poll as poll_shenbing
    packets.extend(poll_shenbing(r))
    for k,job in list(pending.items()):
        phase=job['phase'];packet=job['packet']
        if (e is not job['owner']or e.authorize(packet)is not phase or phase.get('done')):
            pending.pop(k,None);continue
        try:sample(r,job['scope'])
        except ValueError:pending.pop(k,None);e.cancel('motion_scene_unavailable');continue
        if job['attempts']>=MAX_COMMIT_RETRIES or r.clock()>=job['commit_deadline']:
            pending.pop(k,None);e.cancel('motion_commit_deadline')
            from skill_support import build_cast_failure
            packets.append(build_cast_failure(phase['root'],phase['flow']));continue
        if r.clock()<job['retry_at']:continue
        if job['answer']is None and job['failed']is None:
            try:job['answer']=r.terrain.take(job['ticket'])
            except (ValueError,OSError)as exc:job['failed']='motion_ground_result_unavailable:'+str(exc)
            if job['answer']is None and r.clock()<job['deadline']:continue
            if job['answer']is None:job['failed']='motion_ground_query_timeout'
        job['attempts']+=1
        try:packets.extend(r.accepted([packet]))
        except OSError as error:
            # The auto-poll does not disconnect the player on a transient
            # phase-receipt save failure. New input/scope still revokes it.
            job['retry_at']=r.clock()+.5
            try:r.emit('career_motion_io_retry',root=phase['root'],flow=phase['flow'],error=str(error)[:256])
            except OSError:pass
    return packets
