"""Keep exact source-audited basic ground paths on their owned child phases.

Caller must already own the EntrySkills phase and its transaction.
Preparation is pure with respect to game/store/movement state. Call committed
only after successful phase settlement; it changes a scene-local prediction,
never a persisted spawn or a claim of actual native arrival. Taibai/Shaolin
third stages are CT_POSTPONE300/500ms: their caster movement belongs to
alternate CHANT, not DEFAULT. No stage inherits another stage's distance.
"""
import math
from skill_movement_protocol import MovePoint,with_move_path

POLICY='offline-source-bound-basic-child-native-signed-path-v3'
KNOWN={
    (5,17100001,17100101):82.81644439697266,
    (0,18101001,18101101):232.10400390625,
    (1,16105001,16105101):87.13580322265625,
    (0,18101001,18101301):250.85098266601562,
    (0,18101001,18101401):200.53799438476562,
    (1,16105001,16105201):148.593994140625,
    (5,17100001,17100201):46.09464645385742,
    (5,17100001,17100301):99.48413848876953,
    (3,13118001,13118101):88.40769958496094,
    (3,13118001,13118201):68.50679779052734,
    (3,13118001,13118301):130.114013671875,
    (6,11001001,11001101):80.00003051757812,
    (6,11001001,11001201):38.09822082519531,
}
CHANT_KNOWN={(1,16105001,16105301):142.4197998046875,
             (6,11001001,11001301):102.90518188476562}

def prepare(host,packet,phase,context):
    """Attach event31 before target/damage to the exact owned native phase."""
    profile=host.c.profile;key=(profile['id'],phase.get('root'),phase.get('skill'))
    kind=phase.get('kind');known=KNOWN if kind=='default'else CHANT_KNOWN if kind=='open'else {}
    if key not in known:return None
    from native_knack_effects import base_motion_overridden
    if base_motion_overridden(profile,phase['root']):return None
    e=getattr(host.c.active[0],'entry_skills',None)
    if(e is None or e.actor!=host.mall.actor or e.scope!=context['scope']or
       phase.get('valid')is not True or phase.get('generation')!=e.generation or not e.handles(phase['root'])or
       e.authorize(packet)is not phase):raise ValueError('Unowned basic motion phase')
    source=phase.get('career_sequence')
    if key[:2]==(5,17100001) and source is not None:
        stage=source.sequence.plan['stages'][source.ordinal-1]
        if stage.get('wire_skill')==17109010 and stage['row'].get('_wudu_pojun_shadow')==17109010:
            return None  # 影刺·破军采用独立动作，普通三段的位移仅属于各自原招。
    scope=context['scope']
    cast=host.casts.get((phase['root'],phase['flow']))
    if not cast:raise ValueError('Basic motion cast missing')
    direction=cast['request'].get('caster_direction')
    if type(direction)not in(int,float)or not math.isfinite(direction):raise ValueError('Finite original basic direction required')
    routine=int.from_bytes(packet[35:37],'big')
    if (int.from_bytes(packet[12:16],'big')!=phase['skill']or
        int.from_bytes(packet[16:24],'big')!=host.mall.actor or
        routine!=(0x101 if kind=='default'else 0x21)):
        raise ValueError('Actual basic child native phase required')
    from native_entry_motion import sample
    native=sample(host,scope)
    if math.dist(native['physical_position'],context['position'][:3])>40:raise ValueError('Basic motion source drifted')
    point=native['position']
    if len(point)!=4 or any(type(v)is not int for v in point):raise ValueError('Native wire position required')
    x,y,z,layer=point;distance=known[key]
    end=MovePoint(round(x+math.cos(direction)*distance),round(y+math.sin(direction)*distance),z,layer)
    start=MovePoint(x,y,z,layer)
    result=with_move_path(packet,[start,end],direction)
    movement=getattr(host.c,'movement',None)
    return dict(packet=result,policy=POLICY,root=phase['root'],skill=phase['skill'],flow=phase['flow'],kind=kind,
        scope=scope,phase=phase,controller=e,generation=phase['generation'],distance=distance,
        start=(x,y,z,layer),end=(end.x,end.y,end.z,end.layer),movement=movement,
        previous_prediction=getattr(movement,'position',None),arrival_verified=False)

def committed(host,job):
    """Optional post-transaction prediction update, never a Store/native write."""
    if job is None:return False
    e=getattr(host.c.active[0],'entry_skills',None);phase=job['phase']
    movement=getattr(host.c,'movement',None)
    if(e is not job['controller']or e.generation!=job['generation']or e.scope!=job['scope']or
       phase.get('valid')is not True or phase.get('done')is not True or movement is None or
       movement is not job['movement']or getattr(movement,'actor',None)!=host.mall.actor or
       getattr(movement,'position',None)!=job['previous_prediction']):return False
    movement.position=job['end']
    return True

def accept_open(host,packet,phase,context):
    """Exact source-audited CHANT presentation; no HP/cost/Store operation.

    Shared accept calls this only after its existing cast/snapshot ownership
    checks. DEFAULT remains a separate phase after its original cast delay.
    """
    key=(host.c.profile['id'],phase.get('root'),phase.get('skill'))
    if phase.get('kind')!='open'or key not in CHANT_KNOWN:return None
    e=getattr(host.c.active[0],'entry_skills',None)
    if(e is None or e.authorize(packet)is not phase or e.scope!=context['scope']or
       phase.get('valid')is not True or phase.get('generation')!=e.generation):
        raise ValueError('Unowned basic CHANT motion phase')
    if phase.get('done'):return []
    job=prepare(host,packet,phase,context)
    if job is None:return None
    phase['done']=True
    committed(host,job)
    return [job['packet']]
