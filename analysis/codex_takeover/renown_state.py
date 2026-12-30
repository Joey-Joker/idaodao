"""个人名望银行。新银行明确采用本地零值，奖励只修改已证明的当前余额。"""
from renown_protocol import FIELDS, validate

POLICY = 'offline-renown-zero-start-current-credit-v1'
UNSYNCED = 0xffffffff


def initial():
    # 原ctor含未同步哨兵，不是本地新角色的权威银行；不把哨兵当可用余额。
    return dict.fromkeys(FIELDS, 0)


def credit(state, amount):
    validate(state.renown)
    if type(amount) is not int or not 0 <= amount < UNSYNCED:
        raise ValueError('名望奖励数量错误')
    if state.renown['bFame_exceed_daily_limit'] == 1:
        raise ValueError('当前名望记录已达到每日上限，名望未增加')
    current = state.renown['dwFame_cur_value']
    if current == UNSYNCED:
        raise ValueError('名望余额尚未同步，名望未增加')
    if current + amount >= UNSYNCED:
        raise ValueError('名望余额将超出可用范围')
    proposed = dict(state.renown)
    proposed['dwFame_cur_value'] = current + amount
    state.renown = proposed
    return proposed
