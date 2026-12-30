"""Uninstalled review overlay for original first-jump SharedEntry + one45.

Only tests explicitly entering installed() use patches. No game/process IO,
no production import, no learned skill grant, trajectory or Air marker.
"""
from contextlib import ExitStack,contextmanager
import copy
from unittest.mock import patch

from skill_protocol import decode_cast_request
from common_motion_protocol import append_events
from static.movement import start_soar_candidate as soar
from static.movement.jump_self_selection_candidate import normalized_request

FIRST=1101091;PRODUCERS=(1101000,1101011)
POLICY='review-only-first-jump-shared-entry-native45-v1'


def _edge(row,child):
    found=[]
    for frame in row['functions']['LogicFunc']['frames']:
        for operation in frame['operations']:
            values=[argument['value']for argument in operation['arguments']]
            if operation['operation_name']=='CastSkill'and values==['EventSource','EventSource',str(child),'0','0']:
                found.append(frame)
    if len(found)!=1:raise ValueError('Missing exact original first-jump producer edge')
    return found[0]


def producer_material(profile,common):
    if 1101000 not in profile.get('_offline_learning',{}).get('intrinsic_ids',()):
        raise ValueError('Original intrinsic jump source permission missing')
    original=common.material()['rows']
    parents=[original[sid]for sid in PRODUCERS]
    if any(row['words'][15]&255!=1 for row in parents):raise ValueError('Original local producer source changed')
    edges=(_edge(parents[0],1101011),_edge(parents[1],FIRST))
    row=copy.deepcopy(soar.source()['rows'][FIRST])
    if row['costMP']!=10 or row['selection']['identity']!=4 or row['selection']['range']!=0:
        raise ValueError('Original first-jump scalar source changed')
    if any(row['words'][i]for i in range(24,29)):raise ValueError('First jump must have no damage coefficients')
    return dict(row=row,parents=parents,edges=edges)


def resources_overlay(profile,base,common):
    result=copy.deepcopy(base)
    try:source=producer_material(profile,common)
    except ValueError:return result
    result['rows'][FIRST]=dict(source['row'],common_source=True)
    result['entries'][FIRST]=dict(career=profile['id'],name='原普通第一段跳跃',mode='variant',xp=False,
        common=True,intrinsic=True,native_prediction_ack_only=True,policy=POLICY)
    return result


@contextmanager
def installed(actor,profile):
    """Temporary isolated-test overlay; caller must never use for live dispatch."""
    import native_common_skills as common
    import native_entry_motion as motion
    import native_gameplay as gameplay
    original_provider=common.common_entry_resources;original_before=common.before_check
    original_plan=common.prepare_plan;original_motion=motion.prepare;original_committed=motion.committed
    original_handle=gameplay.Skills.handle_request

    def provider(p):return resources_overlay(p,original_provider(p),common)

    def before(e,row,state,context,packets):
        if row['id']!=FIRST:return original_before(e,row,state,context,packets)
        source=producer_material(e.profile,common)
        for parent,edge in zip(source['parents'],source['edges']):
            e.check(parent,state,context)
            if not e.condition(edge['conditions'],state,context):raise ValueError('Original first-jump producer conditions blocked')

    def plan(e,p,context):
        original_plan(e,p,context)
        if p['spell']==FIRST:
            # Full original Logic remains retained in row. Only45 is delegated
            # here; do not also schedule reconstructed common31/54 geometry.
            p['common_motion_operations']=[]
            p['first_jump_policy']=POLICY

    def prepare(r,packet,phase,context):
        if phase['root']!=FIRST:return original_motion(r,packet,phase,context)
        e=r.c.active[0].entry_skills
        if(phase['kind']!='default'or phase['skill']!=FIRST or e.authorize(packet)is not phase
            or phase.get('done')or not e.handles(FIRST)):raise ValueError('Unowned first-jump DEFAULT')
        producer_material(e.profile,common)
        cast=r.casts.get((FIRST,phase['flow']))
        if cast is None:raise ValueError('Missing first-jump preflight')
        req=cast['request']
        if req['selected_target_id']or req['target_type']!=0 or req['target_raw']!='33' or req['sequence_id']!=0:
            raise ValueError('First-jump effective self request changed')
        quote=soar.quote(FIRST,e.actor,phase['flow'],req['caster_direction'])
        return dict(pending=False,packet=append_events(packet,[quote['event']]),issued_motion=False,
            air_seconds=0.,first_jump_native45=True,policy=POLICY,physical_success_verified=False)

    def committed(r,phase,result):
        if result and result.get('first_jump_native45'):
            # No direct publication or mutation: the normal caller has just
            # committed its receipt,sets phase.done,and returns this packet.
            return
        return original_committed(r,phase,result)

    def decode(packet):
        request=decode_cast_request(packet)
        try:return normalized_request(request,packet,actor,profile)
        except ValueError:return request  # existing typed rejection retains malformed-input handling

    def handle(s,mid,inner):
        if mid==0x172:
            request=decode_cast_request(inner)
            if request['spell_id']==FIRST:
                try:
                    producer_material(s.profile,common)
                    normalized_request(request,inner,s.actor,s.profile)
                    if not s.entry_skills or not s.entry_skills.handles(FIRST):raise ValueError('Shared first-jump entry missing')
                except (ValueError,KeyError):return[]
        return original_handle(s,mid,inner)

    with ExitStack()as stack:
        for target,value in(('native_common_skills.common_entry_resources',provider),
                ('native_common_skills.before_check',before),('native_common_skills.prepare_plan',plan),
                ('native_entry_motion.prepare',prepare),('native_entry_motion.committed',committed),
                ('native_gameplay.Skills.handle_request',handle)):
            stack.enter_context(patch(target,new=value))
        for module in('native_gameplay','native_dungeon_runtime','native_world_mob_runtime'):
            stack.enter_context(patch(module+'.decode_cast_request',side_effect=decode))
        yield
