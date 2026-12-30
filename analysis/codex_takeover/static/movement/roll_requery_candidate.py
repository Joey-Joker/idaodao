"""Isolated roll-only terrain restart;no live install or position setter.

An owned ground roll may ask again from a fresh on-foot actual sample when
the first height lookup outlived its origin. It never shifts old height
answers,extends the commit deadline,or edits native positions/Store state.
Distance remains the job's original request;native group/distance is unproved.
"""
from contextlib import contextmanager
from unittest.mock import patch
import copy,math

MAX_REQUERIES=2
POLICY='offline-owned-ground-roll-requery-fresh-origin-v1'


def requery(r,phase,context,motion):
    if phase.get('kind')!='default' or phase.get('root')not in motion.ROLLS:return False
    job=motion.jobs(r).get(motion.key(phase));e=motion.controller(r)
    if(not job or job['owner']is not e or job['phase']is not phase or job['scope']!=context['scope']
       or job.get('geometry')is not None or job.get('failed')is not None
       or job.get('requeries',0)>=MAX_REQUERIES or r.clock()>=job['commit_deadline']):return False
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
    distance_total=job.get('distance_total',motion.DISTANCE)
    drift=math.dist(s['physical_position'][:2],old['physical_position'][:2])
    air=s.get('native_air',{});ride=s.get('native_transport',{})
    if type(air)is not dict or type(ride)is not dict:return False
    if(not motion.MAX_DRIFT<drift<=distance_total+motion.MAX_DRIFT or wire[3]!=old['position'][3]
       or abs(s['physical_position'][2]-old['physical_position'][2])>motion.MAX_STEP
       or s.get('z_factor')not in(1,2)or s.get('z_factor')!=old.get('z_factor')
       or air.get('known')is not True or air.get('value')is not False
       or ride.get('known')is not True or type(ride.get('mode'))is not int or ride['mode']!=0):return False
    offset=motion.ROLLS[phase['root']][1];direction=job['direction'];points=[]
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
    motion.emit(r,'career_roll_ground_requeried',root=phase['root'],flow=phase['flow'],
                drift=drift,count=job['requeries'],policy=POLICY,native_position_verified=False)
    return True


@contextmanager
def installed():
    import native_entry_motion as motion
    original=motion.prepare
    def prepare(r,packet,phase,context):
        # The ordinary poll obtains the height result before retrying DEFAULT.
        if requery(r,phase,context,motion):return dict(pending=True)
        return original(r,packet,phase,context)
    with patch.object(motion,'prepare',side_effect=prepare):yield
