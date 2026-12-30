"""醉饮江河破军的主动选区与人数奖励，供原NPC和玩家结算共用。"""
import copy
import math

ROOT = 13110001
GROUP = 13110201
SHAPE = 'gaibang_zuiyin_selected_area'
LOCAL_RULES = dict(cast_range_cm=1000, radius_cm=500, height_cm=300,
                   damage_per_extra_player=.1, control_seconds=.8,
                   sprint_multiplier=2, zongjiu_damage_multiplier=1.5,
                   zongjiu_range_multiplier=1.5)
POLICY = ('LOCAL 醉饮破军沿原虎尾普通叶13122001伤害和动作，选点距离1000cm、'
          '同层半径500cm、高差300cm；type2只解码XY及层，中心高度沿施法者，'
          '每多一名实中玩家伤害+10%，击飞0.8秒、疾奔速度2倍；'
          '多玩家命中所得纵酒使神龙曳尾破军范围及伤害各1.5倍，均为本地取值。')


def enabled(profile):
    from native_career_mechanic_state import selected_knack
    return (profile['id'] == 3 and profile.get('_description_semantics_enabled') is True
            and ROOT in profile['skills'] and selected_knack(profile, GROUP))


def damage_factor(players):
    return 1 + LOCAL_RULES['damage_per_extra_player'] * max(0, players - 1)


def cast_facts(owner, entry, context):
    if context['root'] != ROOT or not enabled(entry.profile):
        return context
    request = owner.casts[(ROOT, context['flow'])]['request']
    origin = context['position']
    if request['target_type'] == 2:
        from native_skill_target_point import decode
        point = decode(request)
        center = (point['x'], point['y'], origin[2], point['terrain_layer'])
    elif context.get('target_position') is not None:
        center = tuple(context['target_position'])
    else:
        raise ValueError('醉饮破军需要选定区域或目标位置')
    if center[3] != origin[3] or math.dist(origin[:3], center[:3]) > LOCAL_RULES['cast_range_cm']:
        raise ValueError('醉饮破军选区超出本地10米施距或所在层')
    return dict(context, zuiyin_center=center)


def project_row(entry, row):
    out = copy.deepcopy(row)
    source = entry.row(13122001)
    out['words'][24:29] = source['words'][24:29]
    out['behaviorID'] = source['behaviorID']
    out['selection'].update(identity=0, range=LOCAL_RULES['radius_cm'],
                            distanceMax=LOCAL_RULES['cast_range_cm']
                            + math.hypot(LOCAL_RULES['radius_cm'], LOCAL_RULES['height_cm']))
    out['_local_career_damage_source'] = dict(root=13121001, skill=13122001, policy=POLICY)
    return out


def adapt(entry, plan, context):
    from native_career_sequence import _stage
    stage = _stage(entry, ROOT, ROOT, hold=0, delay=0)
    stage['row'] = project_row(entry, stage['row'])
    stage['row']['_zuiyin_pojun_center'] = tuple(context['zuiyin_center'])
    stage['behavior'] = stage['row']['behaviorID']
    stage['career_local_fallback'] = True
    stage['career_actual_phase_precast_required'] = True
    return dict(plan, stages=[stage])


def contains(center, position):
    from native_career_target_registry import inside_radius
    return inside_radius(center, position, LOCAL_RULES['radius_cm'],
                         height_cm=LOCAL_RULES['height_cm'])


def select_targets(owner, entry, packet, context, data):
    phase, row, registry, cast, origin = data
    from native_career_description_selection import _result
    from native_career_target_registry import within
    center = row['_zuiyin_pojun_center']
    targets = [target for target in within(registry, center, LOCAL_RULES['radius_cm'],
                                          height_cm=LOCAL_RULES['height_cm'])
               if registry.private or cast['generation_map'].get(target.actor) == target.generation]
    return _result(owner, entry, packet, context, data, targets, center,
                   dict(shape=SHAPE, physical_z_verified=False), policy=POLICY)
