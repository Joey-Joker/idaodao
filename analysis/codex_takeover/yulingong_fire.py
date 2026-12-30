"""离火本地离线规则；830 门槛来自客户端，其余数值是本地玩法。

状态存于 instance.yulingong.fire。调用者持锁并提交传入的 State 草稿；
本模块不读写存档、不发包、不领取奖励。完成后由主线程 prepare_victory 结算。
"""
import math

from yulingong_catalog import scene


RULES = 'local_fire_v1'
TIME_LIMITS = {43001: 300, 43002: 300, 43003: 600, 43004: 600}
FORGE_TEMP = 830
OVERHEAT_TEMP = 1100
OPERATIONS = ('start', 'heat', 'cool', 'forge')


def _time(now):
    if type(now) not in (int, float) or not math.isfinite(now) or now < 0:
        raise ValueError('离火本地时间无效')
    return now


def initial(plane_id, now):
    if type(plane_id) is not int or plane_id not in TIME_LIMITS:
        raise ValueError('不是离火本地关卡')
    now = _time(now)
    boss = plane_id == 43004
    return dict(rules=RULES, plane_id=plane_id,
                phase='forging' if boss else 'waiting', temp=0, quality=0, iron=0,
                started_at=now if boss else None, updated_at=now, kills=[])


def validate(fire, context):
    fields = {'rules', 'plane_id', 'phase', 'temp', 'quality', 'iron',
              'started_at', 'updated_at', 'kills'}
    if type(fire) is not dict or set(fire) != fields:
        raise ValueError('离火本地状态字段错误')
    plane = fire['plane_id']
    if (type(plane) is not int or plane not in TIME_LIMITS
            or plane != context['plane_id'] or fire['rules'] != RULES):
        raise ValueError('离火本地状态与关卡不匹配')
    if fire['phase'] not in ('waiting', 'forging', 'complete', 'failed'):
        raise ValueError('离火本地阶段错误')
    for field, maximum in (('temp', OVERHEAT_TEMP), ('quality', 100), ('iron', 20000)):
        if type(fire[field]) is not int or not 0 <= fire[field] <= maximum:
            raise ValueError('离火本地数值错误: ' + field)
    updated = _time(fire['updated_at'])
    if fire['phase'] == 'waiting':
        if fire['started_at'] is not None or fire['temp'] or fire['quality']:
            raise ValueError('离火本地等待状态错误')
    elif fire['started_at'] is None or _time(fire['started_at']) > updated:
        raise ValueError('离火本地起始时间错误')
    kills = fire['kills']
    if (type(kills) is not list or len(kills) > 4096
            or any(type(slot) is not int or not 1 <= slot <= 4096 for slot in kills)
            or len(set(kills)) != len(kills)):
        raise ValueError('离火本地击杀记录错误')
    if plane == 43004:
        if (fire['phase'] == 'waiting' or fire['temp'] or fire['quality'] or fire['iron']
                or len(kills) > 1 or (fire['phase'] == 'complete') != bool(kills)):
            raise ValueError('离火本地首领状态错误')
    elif (fire['phase'] == 'complete') != (fire['quality'] == 100):
        raise ValueError('离火本地完成品质错误')


def tick(proposed, now):
    context = proposed.travel['instance']
    fire = context['yulingong']['fire']
    validate(fire, context)
    now = _time(now)
    if fire['phase'] in ('complete', 'failed'):
        return False
    if now < fire['updated_at']:
        raise ValueError('离火本地时间倒退')
    if fire['phase'] == 'waiting':
        return False
    if now >= fire['started_at'] + TIME_LIMITS[fire['plane_id']]:
        fire.update(phase='failed', updated_at=now)
        context['phase'] = 'complete'
        return True
    elapsed = int(now - fire['updated_at'])
    if fire['temp'] and elapsed:
        fire['temp'] = max(0, fire['temp'] - elapsed * 2)
        fire['updated_at'] += elapsed
        return True
    return False


def action(proposed, operation, now):
    if operation not in OPERATIONS:
        raise ValueError('离火本地动作应为 start/heat/cool/forge')
    context = proposed.travel['instance']
    fire = context['yulingong']['fire']
    validate(fire, context)
    if context['phase'] != 'active' or fire['phase'] in ('complete', 'failed'):
        raise ValueError('离火本地挑战已经结束')
    tick(proposed, now)
    if fire['phase'] == 'failed':
        return '【本地离火】时间耗尽，挑战失败。'
    if operation == 'start':
        if fire['phase'] == 'waiting':
            fire.update(phase='forging', temp=500, iron=fire['iron'] + 2,
                        started_at=now, updated_at=now)
            return '【本地离火】开炉，获得2份铁料；鼓风至830后锻造，品质100完成。'
        return '【本地离火】挑战已开始，计时不会重置。'
    if fire['plane_id'] == 43004:
        raise ValueError('离火肆为本地限时首领关，不能操作锻炉')
    if fire['phase'] != 'forging':
        raise ValueError('离火本地锻炉尚未开始')
    if operation == 'heat':
        fire['temp'] += 180
        if fire['temp'] > OVERHEAT_TEMP:
            fire['temp'] = 650
            fire['quality'] = max(0, fire['quality'] - 10)
            message = '炉温过高，降至650，品质损失10；可降温控火。'
        else:
            message = '鼓风升温180。'
    elif operation == 'cool':
        fire['temp'] = max(0, fire['temp'] - 200)
        message = '淬火降温200。'
    else:
        if fire['temp'] < FORGE_TEMP:
            raise ValueError('离火本地炉温不足830，不能锻造')
        if not fire['iron']:
            raise ValueError('离火本地铁料不足，请击败场内敌人补充')
        fire['iron'] -= 1
        fire['quality'] = min(100, fire['quality'] + 20)
        fire['temp'] -= 150
        if fire['quality'] == 100:
            fire['phase'] = 'complete'
            message = '品质100，铸造完成！'
        else:
            message = '消耗1份铁料，品质提升20。'
    fire['updated_at'] = now
    return '【本地离火】' + message


def death(proposed, row, now):
    """调用者已验证死亡目标；按关内 boss_id 防止重复领取铁料。"""
    context = proposed.travel['instance']
    fire = context['yulingong']['fire']
    validate(fire, context)
    slot, template = row['boss_id'], row['template_id']
    if type(slot) is not int or not 1 <= slot <= 4096:
        raise ValueError('离火本地死亡槽位错误')
    if fire['plane_id'] == 43004:
        encounter = scene(context['yulingong']['level'], fire['plane_id'])
        boss = encounter['npcs'].get(str(template))
        if boss is None or boss['attributes']['enumNpcType'] != 'ET_BOSS':
            raise ValueError('离火肆本地死亡目标不是首领')
    if fire['phase'] in ('complete', 'failed') or slot in fire['kills']:
        return False
    if context['phase'] != 'active':
        raise ValueError('离火本地挑战不在战斗阶段')
    changed = tick(proposed, now)
    if fire['phase'] == 'failed':
        return changed
    fire['kills'].append(slot)
    if fire['plane_id'] == 43004:
        fire['phase'] = 'complete'
    else:
        fire['iron'] += 1
    fire['updated_at'] = now
    return True


def won(context):
    fire = context.get('yulingong', {}).get('fire') if context else None
    return bool(fire and fire['phase'] == 'complete')


def event_values(context):
    fire = context.get('yulingong', {}).get('fire') if context else None
    return {21: fire['temp'], 22: fire['quality']} if fire else {}
