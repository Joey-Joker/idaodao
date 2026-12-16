"""角色阅历与跨级余量；由奖励事务统一保存等级、物品和属性。"""
from calendar_experience_protocol import build_sync


def initial():
    return {}


def validate(value):
    if value == {}:
        return
    if type(value) is not dict or set(value) != {'level', 'current', 'extra', 'extra_ratio'}:
        raise ValueError('角色阅历存档字段错误')
    build_sync(value['level'], value['current'], 0, value['extra'], value['extra_ratio'])


def view(state, role):
    saved = state.actor_experience
    if not saved:
        return dict(level=role['level'], current=0, extra=0, extra_ratio=0)
    if saved['level'] != role['level']:
        raise ValueError('角色等级与阅历不一致，须先恢复已提交的升级')
    return dict(saved)


def packet(state, role):
    from gm_online_level import xp_thresholds
    value = view(state, role)
    return build_sync(value['level'], value['current'], xp_thresholds()[(role['career'], value['level'])],
                      value['extra'], value['extra_ratio'])


def credit(state, role, amount):
    from gm_online_level import xp_thresholds
    if type(amount) is not int or amount < 0:
        raise ValueError('阅历奖励数量错误')
    if any(row['result'].get('_pending_role_write') for row in state.gm_history.values()):
        raise ValueError('已有等级事务尚未恢复，暂不能领取新的阅历奖励')
    value = view(state, role)
    total = value['current'] + amount
    thresholds = xp_thresholds()
    while total >= thresholds[(role['career'], value['level'])]:
        if value['level'] == 200:
            raise ValueError('本次阅历超出已支持的200级范围，整份奖励未领取')
        total -= thresholds[(role['career'], value['level'])]
        value['level'] += 1
    value['current'] = total
    validate(value)
    state.actor_experience = value
