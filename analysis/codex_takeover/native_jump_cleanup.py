"""Exact original speed-jump stop producer,not another learned jump/path.

1105001(clientSkill) dispatches1105002 while its original11015 run group is
active. Only a successfully committed1105013-owned11028 instance authorizes
this stop. Original cleanup runs on Entry's proposed ledger;no second MP cost,
damage or server-generated trajectory is introduced.
"""
import copy, os
from native_jump import validate_jump

PRODUCER=1105001;START=1105013;STOP=1105002;BUFF=11028;GROUP=11015
STATUS_KEY='native_jump_cleanup_producer'
POLICY='original-producer-qualified-native-speed-jump-cleanup-v1'

def producer_qualified(profile,rows=None):
    if not profile or PRODUCER not in profile.get('_offline_learning',{}).get('intrinsic_ids',()):return False
    if rows is None:
        from native_common_skills import material
        rows=material()['rows']
    root=rows.get(PRODUCER);leaf=rows.get(STOP)
    if not root or not leaf or root['words'][15]&255!=1 or leaf['words'][15]&255 or(leaf['words'][15]>>8)&255!=1:return False
    expected=['EventSource','Group',str(GROUP),'Stack','1','Source','All','>=','0','True']
    calls=[]
    for frame in root['functions']['LogicFunc'].get('frames',[]):
        for op in frame['operations']:
            if op['operation_name']=='CastSkill'and[a['value']for a in op['arguments']]==['EventSource','EventSource',str(STOP),'0','0']:
                calls.append(frame)
    return len(calls)==1 and len(calls[0]['conditions'])==1 and calls[0]['conditions'][0]['operation_name']=='IsHaveBuff'and[a['value']for a in calls[0]['conditions'][0]['arguments']]==expected

def validate_request(request,inner,actor,profile):
    if request['spell_id']!=STOP or not producer_qualified(profile):raise ValueError('unqualified original jump cleanup producer')
    # Same observed self/33 shape,without expanding the two normal JUMP_IDS.
    validate_jump(request,inner,actor)

def record_producer(entry,plan):
    if plan['spell']!=START:return
    if not producer_qualified(entry.profile):raise ValueError('Original jump producer source missing')
    row=plan['state']['buffs'].get(str(entry.actor),{}).get(str(BUFF))
    if not row or row['group']!=GROUP or row['until']<=entry.clock():raise ValueError('Committed jump run instance missing')
    plan['state']['status'][STATUS_KEY]=dict(source_skill=START,scope=tuple(plan['scope']),serial=row['serial'],flow=plan['flow'])

def require_cleanup(entry,state,context):
    if not producer_qualified(entry.profile):raise ValueError('unqualified original jump cleanup producer')
    scope=tuple(context.get('scope',()))
    if len(scope)!=4 or scope[0]!=entry.actor or entry.scope!=scope:raise ValueError('jump cleanup scene scope changed')
    hp=context.get('powers',{}).get(0,())
    if len(hp)!=2 or hp[0]<=0:raise ValueError('jump cleanup owner is not alive')
    if context.get('source_sequence',0)!=0:raise ValueError('unverified jump cleanup sequence')
    if os.environ.get('TD_FAST_MOVEMENT')=='1':
        now=entry.clock();status=state.get('status',{})
        if now<status.get('career_flight_launch_until',0):
            raise ValueError('jump cleanup blocked during active career flight')
        if status.get('career_flight_active') and (
            context.get('original_native_is_air') is not False
            or now<status.get('career_flight_started_at',0)+1.2):
            raise ValueError('jump cleanup blocked during active career flight')
    token=state.get('status',{}).get(STATUS_KEY);row=state.get('buffs',{}).get(str(entry.actor),{}).get(str(BUFF))
    if(not token or token.get('source_skill')!=START or tuple(token.get('scope',()))!=scope
       or not row or row['group']!=GROUP or row['until']<=entry.clock()or row['serial']!=token.get('serial')):
        if os.environ.get('TD_FAST_MOVEMENT')=='1':
            return None
        raise ValueError('jump cleanup lacks its owned original run producer')
    return copy.deepcopy(token)

def can_cleanup(entry,context):
    """Pure QA eligibility;context must be an actual fresh authority snapshot."""
    try:require_cleanup(entry,entry.fresh_state(tuple(context.get('scope',()))),context)
    except(ValueError,TypeError,KeyError,AttributeError):return False
    return True

def prepare_cleanup(entry,plan):
    if plan['spell']!=STOP:return
    # Original unconditional ClearBuff operations have already been applied
    # to the clone. Conditional11021/11049 motion is not another trajectory.
    plan['state']['status'].pop(STATUS_KEY,None)
    plan['common_motion_operations']=[]
    plan['jump_cleanup_policy']=POLICY
