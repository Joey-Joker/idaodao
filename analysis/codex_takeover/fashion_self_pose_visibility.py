"""附近角色可见的持物、休憩、雅姿和独奏持续状态。"""
from functools import cache

import fashion_cliff_sit as cliff_sit
import fashion_elegant_idle as elegant
import fashion_held_props as held
import fashion_juling_rest as juling
import fashion_moon_rest as moon
from fashion_stop_skills import PROP_STOPS

FUGU = 20200922
INSTRUMENTS = {
    20201044: (401110, 401114),
    20201059: (401125, 401130),
    20201074: (401140, 401145),
    20201089: (401155, 401160),
    20201104: (401170, 401175),
}


@cache
def self_poses():
    from literal_skill_books import NATIVE_STATUSES, buff_material, material, status_parameters
    from fashion_multi_performance import LOCK, SWING, SWING_DISMOUNT, SWING_LEAVE, source as multi_source
    from fashion_sheyue import ROOT as CANNON
    from fashion_sheyue_flight import LAND, row as cannon_row

    data = material()
    definitions = buff_material()
    learned = {skill for book in data['books'].values() for skill in book['learns']}
    # SkillShowType 偏移 0x1C8。原类型 6 为 SST_TEMPORARILYLEAVEACTION。
    roots = {skill for skill in learned
             if bytes.fromhex(data['rows'][skill]['raw_hex'])[0x1c8:0x1cc] == b'\x06\x00\x00\x00'}
    roots.update((FUGU, 20201537))
    phases = frozenset(map(int, moon.PHASES))
    poses = {}
    for anchor in roots:
        producer = juling.POSTURE if anchor == juling.ROOT else anchor
        callback = 'PreCastFunc' if anchor == juling.ROOT else 'LogicFunc'
        for frame in data['rows'][producer]['functions'][callback]['frames']:
            for op in frame['operations']:
                if op['operation_name'] != 'AddBuff':
                    continue
                values = [arg['value'] for arg in op['arguments']]
                if values[:2] != ['EventSource', 'EventSource'] or values[4:] != ['1', '0', '1', 'None']:
                    continue
                buff = int(values[2])
                lifetime = int(values[3])
                definition = definitions[buff]
                if lifetime >= 0 and definition['behavior'] and not definition['param'] and (
                        elegant.CATEGORY in definition['all_categories'] or anchor == moon.ROOT and buff in phases
                        or (anchor == 20201537 and buff == 401858 and lifetime == 67800
                            and 58 in definition['all_categories'])):
                    statuses = status_parameters(buff, definition)
                    poses.setdefault((anchor, buff), (producer, statuses, set()))[2].add(lifetime)
    elegant_status = ((NATIVE_STATUSES['StatusTemporaryLeave'], 1),)
    poses.update({(skill, pose): (skill, elegant_status, {0}) for skill, pose in elegant.POSES.items()})

    poses[(cliff_sit.SIT, cliff_sit.POSE)] = (cliff_sit.SIT, (), {0})
    authored = multi_source()
    leave = authored['rows'][str(SWING_LEAVE)]
    gaze, = (int(op['arguments'][3]['value'])
             for frame in leave['functions']['LogicFunc']['frames'] for op in frame['operations']
             if op['operation_name'] == 'AddBuff' and op['arguments'][2]['value'] == str(SWING_DISMOUNT))
    bind = authored['behaviors'][str(leave['behaviorID'])]['bind_ms']
    for buff, lifetime in ((SWING_DISMOUNT, gaze), (LOCK, bind)):
        statuses = status_parameters(buff, definitions[buff])
        poses[(SWING, buff)] = (SWING_LEAVE, statuses, {lifetime})
    for producer in range(LAND + 1, LAND + 4):
        buff, lifetime = next(
            (int(op['arguments'][2]['value']), int(op['arguments'][3]['value']))
            for frame in cannon_row(producer)['functions']['LogicFunc']['frames'] for op in frame['operations']
            if op['operation_name'] == 'AddBuff')
        poses[(CANNON, buff)] = (producer, status_parameters(buff, definitions[buff]), {lifetime})
    for root, (_, states) in PROP_STOPS.items():
        for buff in states:
            poses[(root, buff)] = (root, status_parameters(buff, definitions[buff]), {0})
    # 五套唐韵各有持乐状态、十条循环演奏状态和只给本人的菜单状态。
    for root, (stance, first_song) in INSTRUMENTS.items():
        performances = zip(range(root + 4, root + 14), range(first_song, first_song + 10), strict=True)
        for producer, buff in ((root, stance), *performances):
            recipe = ['EventSource', 'EventSource', str(buff)]
            lifetimes = set()
            for frame in data['rows'][producer]['functions']['LogicFunc']['frames']:
                for op in frame['operations']:
                    if op['operation_name'] != 'AddBuff':
                        continue
                    args = [arg['value'] for arg in op['arguments']]
                    if args[:3] == recipe and args[4:] == ['1', '0', '1', 'None']:
                        lifetimes.add(int(args[3]))
            if not lifetimes:
                raise ValueError(f'Original instrument presentation missing: {producer}, {buff}')
            poses[(root, buff)] = (producer, status_parameters(buff, definitions[buff]), lifetimes)
    return {key: (producer, statuses, frozenset(lifetimes))
            for key, (producer, statuses, lifetimes) in poses.items()}


def visible_pose(buff, anchor, *, producer=None):
    if anchor == 20164130:
        if buff in (400263, 400264) and (producer is None or producer in (20164131, 20164132, 20164133)):
            statuses = ((54, 1),) if buff == 400263 else ((12, 1), (54, 1))
            return statuses, (0,)
        if buff == 400266 and (producer is None or producer == 20164135):
            return ((12, 1), (54, 1)), (13500, 13300, 10130)
        return None
    # 在本角色状态内检查确切的施放行。接收端按已发表的原锚点再次校验包。
    if producer is None or (producer, buff) in held.wardrobe_effects():
        statuses = held.visible_pose_statuses(buff, anchor)
        if statuses is not None:
            return statuses, (0,)
    pose = self_poses().get((anchor, buff))
    if pose is not None and (producer is None or producer == pose[0]):
        return pose[1:]
    return None
