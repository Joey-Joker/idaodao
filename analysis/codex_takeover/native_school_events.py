"""少林与从龙门派见闻，按主线提交、对话和位面结算分别推进。"""
from copy import deepcopy
import math
import struct
from uuid import uuid4

from school_event_entries import ENTRIES
from skill_protocol import response

# 主线提交脚本开启首段。入场条件另取 EventConfigTable 的 AttendConditionScript1。
START_QUEST = {6: 25090, 10: 2601}
ATTEND_QUEST = {6: 25090, 10: 26046}
CHAPTERS = {6: (18530, 18531, 18532), 10: (18596, 18597, 18598)}
PLOTS = {18530: (3275, 3276), 18531: (3277, 3278, 3279, 3280), 18532: (3281,),
         18596: (3282,), 18597: (3283,), 18598: (3284,)}
# 位面编号、传送点，目标地图及坐标由原 TransferTable 解析。
ROUTES = {18530: (517230, 2013001), 18531: (517231, 2013002), 18532: (517232, 2013003),
          18596: (517297, 2013111), 18597: (517298, 2013112), 18598: (517296, 2013110)}
PLANES = {plane: event for event, (plane, _) in ROUTES.items()}
MAPS = {18530: 13830, 18531: 13831, 18532: 13832, 18596: 13897, 18597: 13898, 18598: 13896}


def committed_path(opening):
    from story_opening import story_path
    if not opening:
        return ()
    quest = opening['quest']
    path = story_path(quest, opening.get('route'), late_pool=opening.get('late_pool', False))
    return path[:path.index(quest)]


def validate_steps(steps):
    if type(steps) is not dict or not steps or len(steps) > len(PLOTS):
        raise ValueError('门派见闻进度无效')
    sizes = {str(event): len(plots) for event, plots in PLOTS.items()}
    for key, step in steps.items():
        if key not in sizes or type(step) is not int or not 1 <= step <= sizes[key]:
            raise ValueError('门派见闻剧情阶段错误')


def finished(progress):
    return {int(key) for key, step in progress.get('school_steps', {}).items()
            if step == len(PLOTS[int(key)])}


def story_plots(state):
    committed = committed_path(state.story_opening)
    steps = state.quick_events.get('school_steps', {})
    plots = {}
    for career, start in START_QUEST.items():
        if start not in committed:
            continue
        for event in CHAPTERS[career]:
            step = steps.get(str(event), 0)
            for index, plot in enumerate(PLOTS[event][:step + 1]):
                plots[str(plot)] = 2 if index < step else 1
    return plots


def plot_packet(plot, status):
    return response(0x4F6C, struct.pack('>ii', int(plot), status))


def opening_packets(state, career):
    from native_quick_events import combined_plots
    plots = combined_plots(state)
    return [plot_packet(plot, plots[str(plot)]) for event in CHAPTERS[career]
            for plot in PLOTS[event] if str(plot) in plots]


def add_points(catalog, career):
    for entry in ENTRIES.values():
        if entry['event'] not in CHAPTERS[career]:
            continue
        manifest, _ = catalog[entry['map_id']]
        slot, template = entry['instance_id'], entry['template_id']
        # 从龙·玄与主线共用一个点，秦拭雪的两条回答也共用同一个人。
        point = next((p for p in manifest['npcs'] if p['instance_id'] == slot), None)
        if point is None:
            point = dict(instance_id=slot, template_id=template, layer=entry['layer'],
                         position=dict(x=entry['x'], y=entry['y']), heading=math.radians(entry['heading']))
            manifest['npcs'].append(point)
            manifest['definitions'][str(template)] = dict(id=template, name=entry['name'], type=1,
                level=entry['level'], avatar_id=entry['avatar_id'], selectable=1)
        elif point['template_id'] != template:
            raise ValueError('门派见闻与其他人物点位冲突')
        point['school_plot'] = entry['plot']
    from story_school_scenes import add_scene_points
    for event in CHAPTERS[career]:
        add_scene_points(catalog, event, MAPS[event])


def available(state, career, plot):
    group = state.quick_events.get('groups', {}).get('1')
    if (group and group['career'] == career) or str(career) in state.quick_events.get('transfers', {}):
        return False
    committed = committed_path(state.story_opening)
    if START_QUEST[career] not in committed or ATTEND_QUEST[career] not in committed:
        return False
    for event in CHAPTERS[career]:
        step = state.quick_events.get('school_steps', {}).get(str(event), 0)
        if step < len(PLOTS[event]) and PLOTS[event][step] == plot:
            return True
    return False


def advance(instances, entry):
    from jingmai_protocol import build_xiuwei_sync
    from native_quick_events import event_rewards, projection, resources
    from native_purchase_store import PurchaseError
    from native_system_chat import build_system_chat

    mall, career = instances.mall, instances.role['career']
    store = mall.store
    state = store.state
    event, plot = entry['event'], entry['plot']
    if not available(state, career, plot):
        raise PurchaseError('当前见闻阶段已改变。')
    draft = deepcopy(state)
    if entry['plane']:
        draft.travel['instance']['phase'] = 'complete'
    draft.quick_events.setdefault('groups', {})
    steps = draft.quick_events.setdefault('school_steps', {})
    step = steps[str(event)] = PLOTS[event].index(plot) + 1
    if step < len(PLOTS[event]):
        packets = [plot_packet(plot, 2), plot_packet(PLOTS[event][step], 1)]
        if event == 18531 and entry['plane']:
            packets.append(build_system_chat('回去找灵苦师兄，问问蒸馒头的方法。', server_time=int(store.wall_clock())))
        store._commit(draft)
        return packets

    row, = (r for r in resources()['groups']['1'][str(career)] if r['events'] == [event])
    limits = {limit['currency']: limit['maximum'] for limit in resources()['wallet_capacity_checks']}
    for reward in event_rewards(row):
        currency = {1: 'bound_silver', 6: 'xiuwei'}[reward['enRewardType']]
        draft.wallets[currency] = draft.wallets.get(currency, 0) + reward['iCount']
        if draft.wallets[currency] > limits[currency]:
            name = '碎银' if currency == 'bound_silver' else '修为'
            raise PurchaseError(f'领取后将超过{name}上限，请先消耗部分{name}。')
    packets = projection(draft)
    store._commit(draft)
    mall._restore()
    return [*packets, mall.money(), build_xiuwei_sync(draft.wallets['xiuwei'])]


def handle(instances, req):
    from native_purchase_store import transaction_lock, PurchaseError
    from native_travel_catalog import tables, transfer_location
    from npc_protocol import build_npc_function_response, build_npc_leave_talk

    actor, fn = req['npc'], req['function_id']
    entry = ENTRIES[fn]
    world = instances.npcs
    store = instances.mall.store
    career = instances.role['career']
    reject = [build_npc_function_response(actor, fn, error=-1)]
    if (not instances.gameplay or req['params'] or career not in CHAPTERS
            or world.map_id != entry['map_id'] or world.talking != actor):
        return reject
    with transaction_lock(store):
        state = store.state
        point = world.interaction_point(actor)
        if (instances.context or state.travel['pending'] or state.powers[0][0] <= 0 or not point
                or (point['instance_id'], point['template_id']) != (entry['instance_id'], entry['template_id'])
                or not available(state, career, entry['plot'])):
            return reject
        event = entry['event']
        packets = [build_npc_function_response(actor, fn, error=0), build_npc_leave_talk(actor)]
        try:
            store.assert_current_save()
            if entry['plane']:
                plane, transfer = ROUTES[event]
                target = transfer_location(tables()[1][transfer])
                # 这两处传送点在首位说话人视野外，面板也没有寻路。离线入场时双方相向站立。
                if event in (18596, 18598):
                    from story_school_scenes import POINTS
                    x, y, _, degrees = POINTS[event][0][4:]
                    facing = math.radians(degrees)
                    target.update(x=x + round(200 * math.cos(facing)), y=y + round(200 * math.sin(facing)),
                                  direction=facing - math.pi)
                instances.travel.location.update(zip(('x', 'y', 'z', 'layer'), world.position))
                token, context = instances._reservation(plane, target, uuid4().bytes)
                packets = instances.travel.change_instance(target, context, token, packets)
            else:
                packets.extend(advance(instances, entry))
        except (OSError, PurchaseError) as error:
            from native_system_chat import build_system_chat
            instances.emit('school_event_save_failed', event_id=event, reason=str(error))
            message = str(error) if isinstance(error, PurchaseError) else '门派见闻保存失败，请稍后再试。'
            return [*reject, build_system_chat(message, server_time=int(store.wall_clock()))]
        world.talking = None
        return packets
