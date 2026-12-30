"""Bounded requery for an owned roll, airborne rush or career flight.

Only its unchanged phase/generation may reuse the same cost receipt. All
new heights are queried,not shifted;the absolute5s commit deadline stays.
"""
import copy,math

MAX_REQUERIES=2
POLICY='offline-owned-ground-roll-requery-fresh-origin-v1'


def requery(r,phase,context):
    import native_entry_motion as motion
    root=phase.get('root');rush=root==1103200
    job=motion.jobs(r).get(motion.key(phase));e=motion.controller(r)
    if(not job or job['owner']is not e or job['phase']is not phase or job['scope']!=context['scope']
       or job.get('failed')is not None
       or job.get('requeries',0)>=MAX_REQUERIES or r.clock()>=job['commit_deadline']):return False
    geometry=job['geometry']
    flight=geometry and geometry['kind']=='career_flight'
    if phase['kind']!='default' or not(flight or rush or root in motion.ROLLS):return False
    if job.get('answer')is None:
        try:job['answer']=r.terrain.take(job['ticket'])
        except (ValueError,OSError)as exc:
            job['failed']='motion_ground_result_unavailable:'+str(exc);return False
    answer=job.get('answer')
    if not isinstance(answer,dict)or answer.get('scene')!=context['scope'][2]:return False
    received=answer.get('points',[])
    if type(received)is not list or len(received)!=len(job['points']):return False
    rows={p.get('key'):p for p in received if type(p)is dict}
    if len(rows)!=len(job['points']):return False
    for q in job['points']:
        p=rows.get(q['key'])
        if(not p or p.get('ok')is not True or p.get('x')!=q['x']or p.get('y')!=q['y']
           or any(type(p.get(k))not in(int,float)or not math.isfinite(p[k])for k in('wire_z','physical_z'))):return False
    try:s=motion.sample(r,context['scope'])
    except (ValueError,OSError):return False
    old=job['begin'];wire=s['position']
    distance_total=job['distance_total']
    drift=math.dist(s['physical_position'][:2],old['physical_position'][:2])
    air=s.get('native_air',{});ride=s.get('native_transport',{})
    if type(air)is not dict or type(ride)is not dict:return False
    max_drift=3000 if flight else distance_total+motion.MAX_DRIFT
    if(not motion.MAX_DRIFT<drift<=max_drift or wire[3]!=old['position'][3]
       or (not (rush or flight) and abs(s['physical_position'][2]-old['physical_position'][2])>motion.MAX_STEP)
       or s.get('z_factor')not in(1,2)or s.get('z_factor')!=old.get('z_factor')
       or air.get('known')is not True
       or (not flight and air.get('value') is not rush)
       or (flight and geometry['stage']>1 and air.get('value') is not True)
       or ride.get('known')is not True or type(ride.get('mode'))is not int or ride['mode']!=0):return False
    if (rush or flight) and motion.rush_origin_fits(job,s):return False
    offset=0. if rush or flight else motion.ROLLS[root][1];direction=job['direction'];points=[]
    for i in range(4):
        distance=distance_total*i/3
        points.append(dict(key=job['points'][i]['key'],x=round(wire[0]+math.cos(direction+offset)*distance),
                           y=round(wire[1]+math.sin(direction+offset)*distance),layer=wire[3]))
    try:ticket=r.terrain.request(context['scope'][2],context['scope'][0],context['scope'][1],points,wire[2])
    except (ValueError,OSError):return False
    if not ticket:return False
    job.update(begin=copy.deepcopy(s),points=points,ticket=ticket,answer=None,
               deadline=min(r.clock()+motion.QUERY_SECONDS,job['commit_deadline']),
               requeries=job.get('requeries',0)+1)
    event='career_flight_ground_requeried' if flight else 'career_air_rush_ground_requeried' if rush else 'career_roll_ground_requeried'
    motion.emit(r,event,root=root,flow=phase['flow'],
                drift=drift,count=job['requeries'],policy=POLICY,native_position_verified=False)
    return True

