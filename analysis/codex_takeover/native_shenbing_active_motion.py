"""Explicit offline KongQueLing vertical landing, owned facts and pure jobs.

No process/game calls, Store writer, resource ledger or timer thread. Native
Ascend/Slide operands stay evidence; they are not guessed distances or time.
Caller installs returned job state only after its own phase transaction succeeds.
"""
import copy,json,math
from pathlib import Path
from common_motion_protocol import append_events,build_smash_event
from skill_movement_protocol import MovePoint,build_move_event

POLICY='offline-shenbing-current-xy-native-ground-landing-v1'
DEFAULTS=dict(timeout_seconds=3.,max_drop=5000.,max_xy_drift=60.,ground_tolerance=15.,sample_max_age=1.)
ROOTS=frozenset((202663011,202663111,202663211,202663311,202664011))
MOTION_SKILL=202664037
POLICY_PATH=Path(__file__).resolve().parent/'static/shenbing/active_motion_policy.json'

class LandingRejected(ValueError):pass

def load_policy(path=POLICY_PATH):
    raw=Path(path).read_bytes()
    if len(raw)>8192:raise LandingRejected('landing_policy_size_bound')
    data=json.loads(raw)
    if data.get('schema')!='offline-shenbing-active-motion-policy'or data.get('version')!=1 or data.get('policy')!=POLICY:
        raise LandingRejected('landing_policy_schema')
    return config(data['settings'])

def _number(value,label):
    if type(value)not in(int,float)or not math.isfinite(value):raise LandingRejected('invalid_'+label)
    return float(value)

def config(values=None):
    result=dict(DEFAULTS)
    if values is not None:
        if type(values)is not dict or set(values)-set(result):raise LandingRejected('unknown_landing_policy_field')
        result.update(values)
    limits=dict(timeout_seconds=(.2,10),max_drop=(1,20000),max_xy_drift=(1,100),ground_tolerance=(1,60),sample_max_age=(.01,1.))
    for key,value in result.items():
        lo,hi=limits[key]
        if not lo<=_number(value,key)<=hi:raise LandingRejected('landing_policy_bound_'+key)
    return result

def native_record(terrain,scope):
    """Defensive read of the existing terrain receiver's stamped native sample.

    The stamp is the receiver's monotonic arrival time, never supplied by C2S.
    NpcTerrain._receive_player already checks compression/position and context.
    """
    expected=dict(scene=scope[2],actor=str(scope[0]),map_id=scope[1])
    with terrain.lock:
        if terrain.context!=expected or terrain.latest_player is None:return None
        received,payload=terrain.latest_player;now=terrain.clock()
        if not 0<=now-received<=1:return None
        return dict(received_at=received,sample=copy.deepcopy(payload))

def _sample(record,scope,now,settings):
    if type(record)is not dict:raise LandingRejected('fresh_native_sample_missing')
    at=_number(record.get('received_at'),'native_sample_stamp')
    if not 0<=now-at<=settings['sample_max_age']:raise LandingRejected('native_sample_stale')
    sample=record.get('sample')
    if type(sample)is not dict or sample.get('scene')!=scope[2]or sample.get('actor')!=str(scope[0])or sample.get('map_id')!=scope[1]:
        raise LandingRejected('native_sample_scope_changed')
    wire=sample.get('position');physical=sample.get('physical_position');factor=sample.get('z_factor')
    if not isinstance(wire,(tuple,list))or len(wire)!=4 or not isinstance(physical,(tuple,list))or len(physical)!=3 or factor not in(1,2):
        raise LandingRejected('native_sample_layout')
    if any(type(v)is not int for v in wire)or any(abs(_number(v,'native_coordinate'))>2**23-1 for v in physical):
        raise LandingRejected('native_coordinate_bound')
    if list(wire)!=[math.trunc(physical[0]),math.trunc(physical[1]),math.trunc(physical[2]/factor),wire[3]]:
        raise LandingRejected('native_compression_mismatch')
    return sample,at

def _scope(context):
    scope=context.get('scope')
    if not isinstance(scope,(list,tuple))or len(scope)!=4 or type(scope[0])is not int or((scope[0]>>48)&15)!=1 or type(scope[1])is not int or scope[1]<=0 or type(scope[2])is not str or not scope[2]or type(scope[3])is not int:
        raise LandingRejected('owned_landing_scope_required')
    hp=context.get('powers',{}).get(0)
    if not hp or hp[0]<=0:raise LandingRejected('landing_player_dead')
    if type(context.get('target'))is not int or context['target']<=0 or context['target']==scope[0]or context.get('target_is_player'):
        raise LandingRejected('landing_selected_hostile_required')
    return tuple(scope)

def begin(phase,context,record,*,target_generation,now,policy=None):
    now=_number(now,'landing_clock');settings=config(policy);scope=_scope(context)
    if(phase.get('root')not in ROOTS or phase.get('skill')!=MOTION_SKILL or phase.get('kind')!='default'or
        phase.get('shenbing_active',{}).get('route')!='air'):
        raise LandingRejected('owned_KongQueLing_air_motion_phase_required')
    if type(target_generation)is not int or target_generation<0:raise LandingRejected('target_generation_required')
    sample,at=_sample(record,scope,now,settings);wire=sample['position']
    if not 0<_number(context.get('native_height'),'original_height')<=settings['max_drop']:raise LandingRejected('original_air_branch_height_required')
    key=(phase['generation'],phase['root'],phase['flow'],phase['ordinal'])
    point=dict(key=f'shenbing-land:{key[0]}:{key[2]}',x=wire[0],y=wire[1],layer=wire[3])
    return dict(policy=POLICY,settings=settings,key=key,scope=scope,target=context['target'],target_generation=target_generation,
        phase=copy.deepcopy(phase),point=point,initial=copy.deepcopy(record),begin=now,deadline=now+settings['timeout_seconds'],
        state='need_ground',issued_at=None,last_sample_at=at,ground=None,wire_points=None,
        original_motion=dict(MoveTolerateOnce=['100000'],Ascend=['-1420','300','1'],Slide=['0','980','0','2000','10000','False']))

def _validate(job,context,record,target_generation,now):
    if job.get('policy')!=POLICY:raise LandingRejected('foreign_landing_policy')
    if _scope(context)!=tuple(job['scope']):raise LandingRejected('landing_scope_changed')
    if context['target']!=job['target']or target_generation!=job['target_generation']:raise LandingRejected('landing_target_generation_changed')
    if now>=job['deadline']:raise LandingRejected('landing_timeout')
    sample,at=_sample(record,job['scope'],now,job['settings'])
    initial=job['initial']['sample']
    if sample['position'][3]!=initial['position'][3]or math.dist(sample['physical_position'][:2],initial['physical_position'][:2])>job['settings']['max_xy_drift']:
        raise LandingRejected('landing_start_xy_or_layer_changed')
    return sample,at

def resolve(job,context,record,answer,*,target_generation,now):
    """Consume an already ownership-validated terrain result; never guesses Z."""
    now=_number(now,'landing_clock');sample,at=_validate(job,context,record,target_generation,now)
    if job['state']!='need_ground':raise LandingRejected('landing_ground_resolution_repeated')
    if type(answer)is not dict or any(answer.get(k)!=v for k,v in dict(scene=job['scope'][2],actor=str(job['scope'][0]),map_id=job['scope'][1]).items()):
        raise LandingRejected('landing_ground_scope')
    points=answer.get('points',[])
    if len(points)!=1:raise LandingRejected('landing_ground_point_count')
    ground=points[0];query=job['point']
    if ground.get('ok')is not True or any(ground.get(k)!=query[k]for k in('key','x','y'))or ground.get('layer',query['layer'])!=query['layer']:
        raise LandingRejected('landing_ground_query_failed')
    z=_number(ground.get('physical_z'),'ground_z');wire_z=ground.get('wire_z');factor=sample['z_factor']
    if type(wire_z)is not int or ground.get('z_factor')!=factor or math.trunc(z/factor)!=wire_z:raise LandingRejected('landing_ground_compression')
    current=sample['physical_position'][2]
    if not 0<=current-z<=job['settings']['max_drop']:raise LandingRejected('landing_ground_drop_bound')
    wire=sample['position'];out=copy.deepcopy(job)
    out.update(state='ready_to_issue',ground=copy.deepcopy(ground),last_sample_at=at,
        wire_points=[tuple(wire),(wire[0],wire[1],round((wire[2]+wire_z)/2),wire[3]),(wire[0],wire[1],wire_z,wire[3])])
    return out

def build_packet(job,packet,direction):
    """Original Smash state + path31, explicitly LOCAL landing geometry policy."""
    if job['state']!='ready_to_issue':raise LandingRejected('landing_ground_not_ready')
    if(type(packet)is not bytes or len(packet)<46 or int.from_bytes(packet[12:16],'big')!=MOTION_SKILL or
        int.from_bytes(packet[16:24],'big')!=job['scope'][0]):raise LandingRejected('landing_original_actor_phase_packet')
    points=[MovePoint(*p)for p in job['wire_points']]
    return append_events(packet,[build_smash_event(),build_move_event(points,direction)])

def issued(job,*,now):
    """Caller applies only after its native phase receipt/Store commit succeeds."""
    if job['state']!='ready_to_issue':raise LandingRejected('landing_issue_state')
    now=_number(now,'landing_clock')
    if now>=job['deadline']:raise LandingRejected('landing_timeout')
    out=copy.deepcopy(job);out.update(state='await_native_ground',issued_at=now);return out

def observe(job,context,record,*,target_generation,now):
    """Only a new received native sample after issuance can prove arrival."""
    now=_number(now,'landing_clock');sample,at=_validate(job,context,record,target_generation,now)
    if job['state']not in('await_native_ground','landed'):raise LandingRejected('landing_not_issued')
    out=copy.deepcopy(job)
    if at<=job['issued_at']or at<=job['last_sample_at']:return out
    out['last_sample_at']=at
    if abs(sample['physical_position'][2]-job['ground']['physical_z'])<=job['settings']['ground_tolerance']:
        out.update(state='landed',landed_at=now,native_landing_sample=copy.deepcopy(record))
    return out

def permits_final_damage(job,context,record,*,target_generation,now):
    sample,at=_validate(job,context,record,target_generation,_number(now,'landing_clock'))
    return bool(job['state']=='landed'and at>job['issued_at']and at>=job['native_landing_sample']['received_at']and
        abs(sample['physical_position'][2]-job['ground']['physical_z'])<=job['settings']['ground_tolerance'])

def cancel(job,reason):
    out=copy.deepcopy(job);out.update(state='cancelled',reason=str(reason)[:128]);return out
