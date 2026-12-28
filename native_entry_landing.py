"""Owned physics completion for an accepted reconstructed airborne entry.

Original31 handles actual vertical return; standalone46 was observed inert.
The1.2s fallback preserves airborne paths; air-rush contact may finish earlier.
New airborne phases replace the sole lease; scene/role/death/loading revoke it.
No destination is persisted or presented as an observed native position.
"""
import math,os
from skill_movement_protocol import MovePoint,build_move_event
from common_motion_protocol import append_events,build_descend_event,build_smash_event
POLICY='offline-owned-air-entry-native-ground-transition-v5'

def arm(r,phase,job):
    from native_entry_motion import controller,emit
    serial=getattr(r,'_air_landing_serial',0)+1;r._air_landing_serial=serial
    geometry=job.get('geometry') or {};wait=geometry.get('land_after',1.2);now=r.clock()
    owner=controller(r);state=owner.fresh_state(job['scope'])
    r._air_landing=dict(serial=serial,scope=job['scope'],owner=owner,root=phase['root'],flow=phase['flow'],
        armed_at=now,due=now+wait,deadline=now+wait+3.8,ticket=None,answer=None,begin=None,point=None,queries=0,direction=job['direction'],
        seen_air=False,owned_air_until=state['air_until'],
        owned_serials={int(bid):row['serial']for bid,row in state['buffs'].get(str(owner.actor),{}).items()},
        first_flight=geometry.get('kind')=='career_flight'and (geometry.get('stage')==1 or os.environ.get('TD_FAST_MOVEMENT')=='1'),
        export_flight=geometry.get('kind')=='career_export_path'and os.environ.get('TD_FAST_MOVEMENT')=='1',
        is_career_flight=geometry.get('kind') in ('career_flight','career_export_path'),
        smash_fallback=geometry.get('kind')=='career_export_path'and os.environ.get('TD_FAST_MOVEMENT')=='1',
        keep_altitude=bool(geometry.get('keep_altitude')),
        descend_args=geometry.get('descend_args'),
        seen_dash=False,descend_sent_at=None,descend_origin_z=None,last_pos=None,still_since=None,
        template=job['packet'],natural_touchdown=geometry.get('kind') in ('air_rush','career_flight','career_export_path'),touchdown_sent=False)
    emit(r,'career_air_landing_armed',root=phase['root'],flow=phase['flow'],policy=POLICY,serial=serial)

def poll(r):
    from native_entry_motion import controller,sample,emit
    job=getattr(r,'_air_landing',None)
    if not job:return[]
    e=controller(r);scope=job['scope'];now=r.clock()
    def finish(reason,packets=()):
        r._air_landing=None
        emit(r,'career_air_landing_finished',root=job['root'],flow=job['flow'],serial=job['serial'],reason=reason,
             policy=POLICY,native_position_verified=reason=='native_ground_confirmed',
             elapsed=now-job['armed_at'],early_touchdown=job.get('early_touchdown',False))
        return list(packets)
    def cleanup_air_state():
        packets=[]
        state=e.fresh_state(scope);version=state['version']
        if e.common:
            stop=e.common.proposed_stop(e,scope,owned_serials=job['owned_serials']);state=stop['state'];packets+=stop['packets']
        if e.fresh_state(scope)['version']==version:
            if state['air_until']==job['owned_air_until']:state['air_until']=now
            state['version']+=1;e.scope=scope;e.state=state
        return packets
    if e is not job['owner']:return finish('role_or_controller_changed')
    try:s=sample(r,scope)
    except ValueError:return finish('scene_death_or_loading')
    air=s.get('native_air',{})
    if air.get('known')is True and air.get('value')is True:job['seen_air']=True
    grounded=(job['first_flight']or job.get('export_flight'))and job['seen_air']and air.get('known')is True and air.get('value')is False
    if job['first_flight'] and air.get('value') is True and air.get('touchdown_ready') is not True:
        job['seen_dash']=True
    if now>=job['deadline']:
        if os.environ.get('TD_FAST_MOVEMENT')=='1' and job.get('is_career_flight'):
            return finish('ground_query_deadline',cleanup_air_state())
        return finish('ground_query_deadline')
    if job.get('touchdown_sent'):
        if s.get('native_air',{}).get('value') is not False:return []
        return finish('native_ground_confirmed')
    if job.get('keep_altitude'):
        if job['seen_air'] and air.get('known') is True and air.get('value') is False:
            return finish('native_ground_confirmed',cleanup_air_state())
        if job.get('descend_sent_at') is None:
            pos=s['physical_position']
            if job.get('last_pos') is None or math.dist(pos,job['last_pos'])>15:
                job['last_pos']=list(pos);job['still_since']=now
            if air.get('value') is True and air.get('touchdown_ready') is not True:
                job['seen_dash']=True
            if job.get('export_flight'):
                still_for=(now-job['still_since']) if job.get('still_since') is not None else 0.0
                dash_done=(air.get('touchdown_ready') is True and (
                    (job.get('seen_dash') and still_for>=0.20)
                    or (now>=job['armed_at']+1.2 and still_for>=0.40)))
            elif job.get('first_flight'):
                dash_done=(air.get('touchdown_ready') is True and (job.get('seen_dash') or now>=job['armed_at']+0.45))
            else:
                dash_done=(air.get('touchdown_ready') is True and (job.get('seen_dash') or now>=job['armed_at']+0.30))
            if air.get('value') is True and job.get('descend_args'):
                if not (dash_done or now>=job['due']):
                    return []
                try:
                    descend_pkt=append_events(job['template'],[build_descend_event(**job['descend_args'])])
                except ValueError:
                    descend_pkt=None
                if descend_pkt is not None:
                    ext=15.0 if job.get('is_career_flight') else 10.0
                    job.update(descend_sent_at=now,descend_origin_z=pos[2],
                               due=now,deadline=max(job['deadline'],now+ext),ticket=None,answer=None,queries=0)
                    emit(r,'career_air_descend_issued',root=job['root'],flow=job['flow'],serial=job['serial'],
                         elapsed=now-job['armed_at'],policy=POLICY)
                    return [descend_pkt]
            elif now<job['due']:
                return []
        else:
            if air.get('value') is False:
                return finish('native_ground_confirmed',cleanup_air_state())
            # Give the client time to enter 0x40003 Slide/Glide and let it land naturally.
            grace=0.50 if job.get('is_career_flight') else 0.35
            if now < job['descend_sent_at'] + grace:
                return []
            max_cap=45.0 if job.get('is_career_flight') else 30.0
            if air.get('touchdown_ready') is not True:
                job['deadline']=max(job['deadline'],min(job['armed_at']+max_cap,now+3.0))
                return []
            if job.get('descend_origin_z') is not None and s['physical_position'][2] < job['descend_origin_z'] - 20:
                job['descend_origin_z'] = s['physical_position'][2]
                job['descend_sent_at'] = now
                job['deadline']=max(job['deadline'],min(job['armed_at']+max_cap,now+3.0))
                return []
            # Safety net: if client remained stationary in 0x40004 after Event 46, fall back to terrain landing/vertical 31.
            job['keep_altitude']=False
    if job.get('descent_origin')is not None and s.get('native_air',{}).get('value')is True:
        if (s['native_air'].get('touchdown_ready')is not True or
                math.dist(s['physical_position'],job['descent_origin'])<=25):return[]
    early=now<job['due']
    first_ready=job['first_flight']and air.get('touchdown_ready')is True and (job.get('seen_dash') or now>=job['armed_at']+0.35)
    if early and not ((job['root']==1103200 and air.get('touchdown_ready')is True) or first_ready or grounded):return[]
    # The original alternate cast consumes the current lift marker. Keep
    # the bounded landing job open while its accepted charge is in progress.
    alternate=(e.state or {}).get('combos',{}).get('1101800',{})
    if job['root']==1101700 and now<alternate.get('until',0):
        return []
    if not job['ticket']:
        if job['queries']>=3:return finish('moving_ground_query_bound')
        wire=s['position'];q=dict(key='air-entry-land:'+str(job['serial']),x=round(wire[0]),y=round(wire[1]),layer=wire[3])
        try:ticket=r.terrain.request(scope[2],scope[0],scope[1],[q],wire[2])
        except(ValueError,OSError):return finish('ground_query_unavailable')
        if not ticket:return finish('ground_query_unavailable')
        job.update(ticket=ticket,begin=s,point=q);job['queries']+=1;return[]
    answer=job['answer']
    if answer is None:
        try:answer=r.terrain.take(job['ticket'])
        except(ValueError,OSError):return finish('ground_result_unavailable')
    if answer is None:return[]
    if math.dist(s['physical_position'][:2],job['begin']['physical_position'][:2])>25:
        if os.environ.get('TD_FAST_MOVEMENT')=='1' and job.get('is_career_flight'):
            job['queries']=max(0,job['queries']-1)
        job.update(ticket=None,answer=None);return[]
    rows=answer.get('points',[]);q=job['point']
    if answer.get('scene')!=scope[2]or len(rows)!=1:return finish('ground_result_scope')
    point=rows[0]
    if(point.get('ok')is not True or any(point.get(k)!=q[k]for k in('key','x','y'))
       or any(type(point.get(k))not in(int,float)or not math.isfinite(point[k])for k in('wire_z','physical_z'))):
        return finish('ground_result_invalid')
    delta=s['physical_position'][2]-point['physical_z']
    # A resting airborne controller can still be high above a lower floor.
    # Keep the checked answer for this position; never shorten that descent.
    if early and not job.get('keep_altitude') and (not (job['first_flight'] or job.get('export_flight')) or grounded) and not -20<=delta<=60:
        job['answer']=answer;return[]
    max_delta=25000 if (job['first_flight'] or job.get('export_flight')) else 8000
    if not -80<=delta<=max_delta:return finish('ground_height_bound')
    packets=[]
    native_air=s.get('native_air',{}).get('value')
    if job.get('natural_touchdown') and native_air is None:
        job.update(ticket=None,answer=None)
        return []
    natural=job.get('natural_touchdown') and native_air is True
    if delta>60:
        if job.get('descent_origin')is not None:
            job['answer']=answer;return[]
        wire=s['position'];points=[MovePoint(round(wire[0]),round(wire[1]),round(wire[2]),wire[3]),
                                 MovePoint(q['x'],q['y'],round(point['wire_z'])+(12 if natural else 0),q['layer'])]
        # Keep the accepted airborne behavior: native1106000 ignored physical
        # movement in live tests. This is only a31 vertical continuation of
        # an owned zero-damage air phase,not an ordinary cast or damage grant.
        try:
            events=([build_smash_event(),build_move_event(points,job['direction'])]
                    if job.get('smash_fallback')
                    else [build_move_event(points,job['direction'])])
            packets.append(append_events(job['template'],events))
        except ValueError:return finish('native_landing_codec_bounds')
        if natural:
            if job['first_flight']:
                # The native controller reports when this one path finishes.
                # A speed estimate must not restart it or outlive its lease.
                job.update(due=now,ticket=None,answer=None,queries=0,descent_origin=list(s['physical_position']))
                emit(r,'career_air_descent_issued',root=job['root'],flow=job['flow'],serial=job['serial'],
                    elapsed=now-job['armed_at'],height=delta,policy=POLICY)
                return packets
            # Let the owned vertical path reach terrain before changing mode.
            job.update(due=now+min(1.8,max(.25,delta/2500)),ticket=None,answer=None,queries=0)
            return packets
    elif natural:
        # Path31 can reach terrain while retaining Air. Invoke the original
        # on-foot controller's ground transition from the guarded client tick.
        if delta < -20:return finish('native_ground_transition_height')
        if not r.terrain.confirm_air_touchdown(scope[2],scope[0],scope[1],point):
            return finish('native_ground_transition_unavailable')
        job.update(touchdown_sent=True,early_touchdown=early)
    state=e.fresh_state(scope);version=state['version']
    if e.common:
        stop=e.common.proposed_stop(e,scope,owned_serials=job['owned_serials']);state=stop['state'];packets+=stop['packets']
    if e.fresh_state(scope)['version']!=version:return finish('owner_version_changed')
    if state['air_until']==job['owned_air_until']:state['air_until']=now
    state['version']+=1;e.scope=scope;e.state=state
    if natural:return packets
    return finish('native_ground_confirmed'if grounded else'issued_vertical_return'if delta>60 else'already_on_native_ground',packets)
