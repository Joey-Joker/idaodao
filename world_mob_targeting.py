"""Pure original-dimension targeting for two audited Wudu world-mob skills.

Center-point collision is an explicit offline policy, not recovered official
server volume/LOS arithmetic. No nearest-target fallback, marked-target pursuit,
resource deduction, private-dungeon policy, packets or persistence lives here.
"""
from pathlib import Path
from functools import lru_cache
from collections.abc import Mapping
import copy,json,math,struct
from world_mob_combat import _context,_mob,_int,WorldCombatRejected,MAX_VISIBLE

POLICY='offline-original-wudu-centerpoint-shapes-v1'
HERE=Path(__file__).resolve().parent
LINGSE=17106001;LINGSE_DAMAGE=17106501
FEIQUE=17104001;FEIQUE_VISUAL=17104101;FEIQUE_DAMAGE=17104301
class TargetingRejected(WorldCombatRejected):pass

def decode_geometry(raw_hex):
    raw=bytes.fromhex(raw_hex)
    if len(raw)<0x110:raise TargetingRejected('short_original_skill_geometry')
    i=lambda o:struct.unpack_from('<i',raw,o)[0]
    f=lambda o:struct.unpack_from('<f',raw,o)[0]
    return dict(cooperatorType=i(0xb0),refPoint=i(0xb4),method=i(0xb8),connectivity=i(0xbc),
      modelType=i(0xc0),direction=i(0xc8),directionParam=f(0xcc),range=f(0xd0),
      distanceOffset=f(0xd4),directionOffset=f(0xd8),width=f(0xdc),angle=f(0xe0),
      defendRange=f(0xe4),height=i(0xe8),identity=i(0xec),distanceMin=i(0x108),distanceMax=i(0x10c))

@lru_cache(maxsize=1)
def original_geometries():
    """Retained complete raw geometry only; missing Feique read stays explicit."""
    data=json.loads((HERE/'static/combat/current_combat_capture.json').read_text(encoding='utf-8'))
    rows={r['id']:decode_geometry(r['raw']) for r in data['snapshot']['statements']['rows'] if r['id'] in (LINGSE,LINGSE_DAMAGE)}
    path=HERE/'static/world_mobs/targeting_resources.json'
    if path.exists():
        extra=json.loads(path.read_text(encoding='utf-8'))
        if extra.get('schema')!='original-world-mob-targeting-resources':raise TargetingRejected('targeting_resource_schema')
        for row in extra['rows']:
            if row['id'] in (LINGSE,LINGSE_DAMAGE,FEIQUE,FEIQUE_VISUAL,FEIQUE_DAMAGE):
                if struct.unpack_from('<I',bytes.fromhex(row['raw_hex']))[0]!=row['id']:
                    raise TargetingRejected('original_geometry_identity_mismatch')
                rows[row['id']]=decode_geometry(row['raw_hex'])
    return rows

def _position(value):
    if not isinstance(value,(tuple,list)) or len(value)!=4:raise TargetingRejected('unresolved_physical_position')
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in value[:3]):raise TargetingRejected('invalid_physical_position')
    _int(value[3],'layer',0,255)
    return tuple(value)

def resolve_targets(context,caster,request,mobs,*,accepted_spell,phase='accepted',self_buffs=(),
                    service_actor_ids=(),generation_map=None,geometries=None,policy=POLICY):
    """Resolve all eligible current world mobs inside an audited original shape.

    caster is a native_dungeon_damage.Combatant with fresh physical position.
    Lingse's camera-aligned rectangle uses request.caster_direction radians.
    Feique requires the independently accepted original landing child17104301,
    phase='landing', and original self Buff171041; visual17104101 never damages.
    """
    if policy!=POLICY:raise TargetingRejected('unsupported_geometry_policy')
    ctx=_context(context)
    if getattr(caster,'actor_id',None)!=ctx['owner'] or getattr(caster,'kind',None)!='player':raise TargetingRejected('caster_context_mismatch')
    if not caster.alive or caster.hp<=0:raise TargetingRejected('caster_dead')
    cp=_position(caster.position)
    if not isinstance(request,Mapping):raise TargetingRejected('invalid_request')
    entry=request.get('spell_id');geometries=original_geometries() if geometries is None else geometries
    if entry==LINGSE and accepted_spell in (LINGSE,LINGSE_DAMAGE):
        geometry_skill=LINGSE;damage_skill=LINGSE_DAMAGE;quote_skill=LINGSE;shape='forward_rectangle'
    elif entry in (FEIQUE,FEIQUE_VISUAL,FEIQUE_DAMAGE):
        if accepted_spell!=FEIQUE_DAMAGE or phase!='landing':
            return dict(policy=policy,entry_skill=entry,damage_skill=None,quote_skill=None,geometry_skill=None,
                        targets=[],reason='awaiting_original_feique_landing',geometry=None)
        if 171041 not in self_buffs:raise TargetingRejected('feique_landing_marker_missing')
        geometry_skill=FEIQUE_DAMAGE;damage_skill=FEIQUE_DAMAGE;quote_skill=FEIQUE_DAMAGE;shape='self_round'
    else:raise TargetingRejected('unsupported_world_area_skill')
    original=geometries.get(geometry_skill)
    if original is None:raise TargetingRejected('complete_original_geometry_unavailable_'+str(geometry_skill))
    g=copy.deepcopy(original)
    expected=(2,4,2,1400,400) if geometry_skill==LINGSE else (5,2,None,600,None)
    if (g.get('method'),g.get('modelType'))!=expected[:2] or g.get('range')!=expected[3]:raise TargetingRejected('original_shape_changed')
    if geometry_skill==LINGSE and (g.get('direction')!=2 or g.get('width')!=400):raise TargetingRejected('original_rectangle_changed')
    # These dimensions are proved zero for Lingse. Other authored offsets,
    # sectors, vertical selectors and cooperators require their own interpreter.
    for key in ('cooperatorType','refPoint','distanceOffset','directionOffset','directionParam','height','angle'):
        if key not in g or g[key]!=0:raise TargetingRejected('unsupported_original_selector_'+key)
    if g.get('identity')!=0 or g.get('connectivity')!=1:raise TargetingRejected('unsupported_original_relation_or_connectivity')
    direction=request.get('caster_direction')
    if shape=='forward_rectangle':
        if type(direction) not in (int,float) or not math.isfinite(direction):raise TargetingRejected('camera_request_direction_required')
        ux,uy=math.cos(direction),math.sin(direction)
        # Inclusive edges must survive the roundoff of rotating physical XY.
        tolerance=8*math.ulp(g['range'])
    else:ux=uy=0
    if not isinstance(mobs,Mapping) or len(mobs)>MAX_VISIBLE:raise TargetingRejected('invalid_visible_mobs')
    blocked=set(service_actor_ids);targets=[];seen=set();excluded=[]
    if generation_map is not None and not isinstance(generation_map,Mapping):raise TargetingRejected('invalid_generation_lock')
    for key,row in mobs.items():
        if not isinstance(row,Mapping):raise TargetingRejected('invalid_mob')
        actor=row.get('actor');_int(actor,'mob_actor',1)
        if key not in (actor,str(actor)) or actor in seen:raise TargetingRejected('duplicate_or_mismatched_mob_key')
        seen.add(actor)
        locked_generation=row.get('generation') if generation_map is None else generation_map.get(actor,generation_map.get(str(actor)))
        if locked_generation is None:
            excluded.append(dict(actor=actor,reason='not_in_cast_generation_lock'));continue
        try:npc=_mob(row,ctx,generation=locked_generation,service_actor_ids=blocked)
        except (WorldCombatRejected,ValueError) as exc:
            excluded.append(dict(actor=actor,reason=getattr(exc,'code',str(exc))));continue
        p=_position(npc.position);dx,dy=(p[i]-cp[i] for i in range(2))
        if p[3]!=cp[3]:continue
        # Existing damage engine also imposes this physical scalar reach. This
        # conservative envelope avoids inventing an unbounded height default0.
        if math.dist(cp[:3],p[:3])>g['range']:continue
        if shape=='forward_rectangle':
            forward=dx*ux+dy*uy;lateral=-dx*uy+dy*ux
            if not (-tolerance<=forward<=g['range']+tolerance and abs(lateral)<=g['width']/2+tolerance):continue
        targets.append(dict(actor=actor,generation=row['generation'],expected_position=p))
    targets.sort(key=lambda r:r['actor']) # stable RID order, never nearest preference
    if len(targets)>255:raise TargetingRejected('native_target_vector_capacity')
    return dict(policy=policy,entry_skill=entry,geometry_skill=geometry_skill,quote_skill=quote_skill,
                damage_skill=damage_skill,targets=targets,excluded=excluded,reason=None,
                geometry=dict(shape=shape,original=g,origin=cp,direction=direction if shape=='forward_rectangle' else None,
                  centerpoint_policy=True,official_volume_or_los=False,scalar_envelope=True))
