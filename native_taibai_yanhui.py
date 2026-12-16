"""燕回武曲按当前长说明授予规避；落地使用原生样本，不以计时替代。

普通非穿透来袭沿既有本地分类；不声称恢复161141服务端授予回调。
状态只随原施放、受击或Tick事务安装，原有场景/诀要撤销负责清理。
"""
ROOT = 16112001
WUQU = 16112100
MARK = 'yanhui_evade'
POLICY = 'LOCAL 燕回武曲后撤发出后规避普通非穿透攻击，首次腾空前限原位移段，腾空后落地或主动攻击取消'


def facts(entry, context, row=None):
    if entry.profile['id'] != 1:
        return context
    out = dict(context)
    root = out['root']
    if root in entry.rows:
        actual = row if row is not None else entry.row(root)
        # 剑履七段原Category1均为0；依当前长说明补全主动攻击取消。
        out['yanhui_attack_cast'] = actual['words'][11] in (1, 2) or root == 16400000
    from native_career_event_read import values
    state, now, _ = values(entry, context)
    if state is None:
        return out
    marker = state.get('career_semantics', {}).get('1', {}).get('counters', {}).get(MARK)
    if marker is None:
        return out
    motion = state.get('status', {}).get('career_motion_issued')
    out['yanhui_motion_issued'] = bool(motion and motion['root'] == ROOT
        and (motion['flow'], motion['generation']) == (marker['flow'], marker['generation'])
        and motion['motion_issued'] and now >= motion['issued_at'])
    if out['yanhui_motion_issued']:
        out['yanhui_launch_until'] = motion['issued_at'] + motion['movement_seconds']
    # 后撤已提交后，烟霞等非攻击技能替换待发动作不应撤掉这次规避。
    if marker['active'] or out['yanhui_motion_issued']:
        return out
    pending = entry.pending
    out['yanhui_cast_pending'] = bool(entry.generation == marker['generation']
        and (pending and pending['valid'] and pending['plan']['spell'] == ROOT
             and pending['plan']['flow'] == marker['flow']
             or any(p['kind'] == 'default' and p['root'] == ROOT and p['flow'] == marker['flow']
                    and entry.authorize(raw) is p for raw, p in entry.issued.items())))
    return out


def grant(draft):
    if draft.selected(WUQU):
        draft.own['counters'][MARK] = dict(source=ROOT,
            flow=draft.context['flow'], generation=draft.context['generation'],
            sample_sequence=draft.context.get('native_position_sequence', 0),
            active=False, air_seen=draft.context.get('original_native_is_air') is True, policy=POLICY)


def update(draft):
    marker = draft.own['counters'].get(MARK)
    if marker is None:
        return False
    c = draft.context
    air = c.get('original_native_is_air')
    sequence = c.get('native_position_sequence', 0)
    if c.get('yanhui_motion_issued') is True:
        marker['active'] = True
        marker['launch_until'] = c['yanhui_launch_until']
    # 首次腾空后的受击可能很晚才结算。用本次腾空的首个样本时刻区分后续普通跳跃。
    first_air_at = c.get('native_air_takeoff_at', draft.now) if air else draft.now
    launch_expired = (marker['active'] and not marker['air_seen'] and air is not None
        and first_air_at >= marker['launch_until'])
    ended = (draft.event in ('cast', 'before_damage') and c.get('yanhui_attack_cast') is True
        or launch_expired
        or c.get('native_air_landing_sequence', 0) > marker['sample_sequence']
        or air is False and marker['air_seen'] and sequence > marker['sample_sequence']
        or not marker['active'] and c.get('yanhui_cast_pending') is False)
    if ended:
        del draft.own['counters'][MARK]
        draft.handled.add('yanhui.evade_ended')
        return False
    if air is True:
        marker['air_seen'] = True
    return marker['active'] and (air is True or air is False and not marker['air_seen'])


def incoming_facts(controller, context):
    if controller.entry.profile['id'] != 1 or controller.entry.profile.get('_description_semantics_enabled') is not True:
        return context
    out = dict(context)
    if controller.player_source is None:
        node = controller.attacker.before
        registered = node.get('attack_facts', {}).get(str(controller.skill), {})
        pierces = registered.get('pierces_immunity', node.get('pierces_immunity', out['pierces_immunity']))
        if type(pierces) is not bool:
            raise ValueError('燕回规避要求已登记或既有本地来袭穿透分类')
    else:
        pierces = out['pierces_immunity']
    out['yanhui_evade_ordinary'] = controller.environment_source is None and not pierces
    out.setdefault('fact_origins', {})['yanhui_evade_ordinary'] = POLICY
    return out


def incoming_context(controller):
    context = controller.context
    if (controller.entry.profile['id'] != 1
        or controller.entry.profile.get('_description_semantics_enabled') is not True
        or 'original_native_is_air' in context):
        return context
    if controller.event_read is not None:
        return context
    if controller.action_read is not None:
        observation = controller.action_read.observation
        if observation is None:
            return context
        observed = observation.facts()
        if not observed['available']:
            return context
        return dict(context, **{k: v for k, v in observed['values'].items() if k in (
            'original_native_is_air', 'native_position_sequence', 'native_air_landing_sequence', 'native_air_takeoff_at')})
    actor, mid, scene, _ = context['scope']
    sample = controller.owner.terrain.player_sample(scene, actor, mid)
    if sample is None or tuple(sample['physical_position']) + (sample['position'][3],) != tuple(context['position']):
        return context
    from native_air_fact import project
    return project(dict(context, native_position_sequence=sample.get('placement_sequence', 0)), sample)
