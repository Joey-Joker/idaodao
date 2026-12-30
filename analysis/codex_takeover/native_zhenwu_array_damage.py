"""动愈七杀离线数值：蓄力时每秒造成道法第一击20%的伤害，不伤定力。

阵伤采用原18109611的800cm水平半径、独立300cm高差和客户端伤害动作。
阵法原文无系数，沿用已记录的离线比例。
"""
from native_dungeon_damage import damage_row
import copy,math
from dataclasses import replace
from native_buff_protocol import build_buff_add,build_buff_update
from native_career_mechanic_state import profile_fingerprint
from native_career_target_registry import bind, within, selected, point

ROOT=18109501;BASIC=18101001;LEAF=18101101
PULSE_SKILL=18109611;RADIUS=800;HEIGHT=300;SHADOW_SLOT=3
MARK_BUFF=181536;MARK_FIELD="shouzhong_qisha_mark";MARK_MS=5000;DAOSHENG_MULTIPLIER=3
POLICY='LOCAL approved Shouzhong Qisha: each charging second,20% unmodified Daofa first hit,original 18109611 800cm round radius/300cm height NPC selection,no Dingli'


def pulse_targets(registry,origin):
    return within(registry,origin,RADIUS,height_cm=HEIGHT)


def _array(e,a,c):
    if(e.profile['id']!=0 or e.profile.get('_description_semantics_enabled')is not True
       or ROOT not in e.profile['skills']or BASIC not in e.profile['skills']
       or 18109601 not in e.profile.get('_knack_deco_groups',())):
        raise ValueError('Actual learned Shouzhong Qisha required')
    from native_knack_effects import expand_groups
    if not set(expand_groups([18109601]))<=set(e.profile['deco_ids']):
        raise ValueError('Actual selected Shouzhong Qisha deco required')
    own=e.state['career_semantics']['0'];area=own['statuses'].get('shouzhong_array')
    if(not area or area.get('cast_key')!=a['shouzhong_cast']or e.scope!=tuple(c['scope'])
       or tuple(own['scope'])!=e.scope or own['profile_sha']!=profile_fingerprint(e.profile)
       or not area['next_tick']<=c['now']<area['ready_at']or e.clock()>=area['ready_at']):
        raise ValueError('Current charging Shouzhong tick required')
    root,generation,flow=map(int,area['cast_key'].split(':'))
    owner=e._career_cast_owner;cast=owner.casts.get((root,flow))
    if(root!=ROOT or not cast or cast.get('charged')is not True
       or cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=generation):
        raise ValueError('Committed Shouzhong cast required')
    if(a['kind']!='owned_periodic_damage'or a['source_root']!=ROOT
       or a['coefficient_from_root']!=ROOT or a['multiplier']!=.2
       or a['determination_multiplier']!=0 or a['coefficient_policy']!=POLICY or a['radius_cm']!=RADIUS
       or a['trigger_recursive']is not False or point(a['origin'])!=point(area['position'])):
        raise ValueError('Shouzhong local damage contract changed')
    registry=bind(owner,e,c);target=selected(registry,a['target'])
    if target.generation!=a['target_generation']or target not in pulse_targets(registry,point(area['position'])):
        raise ValueError('Shouzhong actual NPC target left the array')
    return area


def coefficient(e,a,c,source):
    if 'shouzhong_cast'not in a:return None
    if source!=ROOT:raise ValueError('Shouzhong damage source changed')
    _array(e,a,c)
    from native_dungeon_damage import _raw_node,player_from_profile
    data=player_from_profile(e.profile,e.actor,position=c['position']).skill_catalog
    base=_raw_node(e.row(ROOT));raw=_raw_node(e.row(LEAF))
    base.update(fields=copy.deepcopy(raw['fields']),has_logic=False,functions={},declared_subskills=[],
                # Keep the damage engine's scalar guard outside the validated circle and height.
                selection=dict(distanceMin=0,distanceMax=math.hypot(RADIUS,HEIGHT),range=RADIUS,heightMax=HEIGHT),source=POLICY)
    data['nodes'][str(ROOT)]=base
    return ROOT,None,ROOT,True,data


def caster(e,a,c,value):
    if 'shouzhong_cast'not in a:return value
    area=_array(e,a,c)
    return replace(value,position=point(area['position']),attack_source_actor=0,adapter_notes=(*value.adapter_notes,POLICY))


def active_mark(target,now):
    mark=target.before.get(MARK_FIELD)
    if mark is not None and mark['generation']==target.generation and now<mark['until']:
        return mark
    return None


def mark_hit(primitive,target,node,plan,now):
    if plan['killed'] or not any(hit['hit'] for hit in plan['hits']):
        return primitive
    mark=active_mark(target,now)
    serial=primitive.after_serial
    if mark is None:
        serial+=1
        mark=dict(generation=target.generation,serial=serial)
        packet=build_buff_add(target.actor,MARK_BUFF,primitive.controller.actor,serial,MARK_MS)
    else:
        packet=build_buff_update(target.actor,MARK_BUFF,mark['serial'],MARK_MS,layers=1)
    node[MARK_FIELD]=dict(mark,until=now+MARK_MS/1000)
    primitive=replace(primitive,after_serial=serial,packets=(*primitive.packets,packet))
    from native_career_effects import _fingerprint
    return replace(primitive,payload_sha256=_fingerprint(primitive))


def validate_proposal(p):
    if any(q['damage_plan'].get('coefficient_policy')==POLICY for q in p.quotes):
        area=p.before_state['career_semantics']['0']['statuses']['shouzhong_array']
        if p.controller.clock()>=area['ready_at']:raise ValueError('Shouzhong charge ended before damage commit')


def pulse_packets(action,context):
    e=action.controller
    if e.profile['id']!=0 or not action.quotes:return ()
    hits=[]
    for quote in action.quotes:
        plan=quote['damage_plan']
        if plan['coefficient_policy']==POLICY and plan['damage']>0:
            hits.append(damage_row(quote['target'],plan))
    if not hits:return ()
    area=action.before_state['career_semantics']['0']['statuses']['shouzhong_array']
    shadow=area.get('shadow_actor')
    if shadow is None or context.get('presentation_puppets',{}).get(SHADOW_SLOT)!=shadow:return ()
    flow=int(area['cast_key'].rsplit(':',1)[1])
    from skill_protocol import build_cast_visual_probe
    from native_zhenwu_fusion import pulse_feedback
    return pulse_feedback(build_cast_visual_probe(PULSE_SKILL,e.actor,flow,routine=0x101),hits)
