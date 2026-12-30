"""成就独立进度；完成和奖励随角色背包在同一事务中保存。"""
from datetime import datetime

from achievement_protocol import MAX_COMPLETIONS
from mall_period_policy import LOCAL_TIME

SAVE_VERSION = 249


def initial():
    return dict(completed={}, counters={}, claimed_levels={}, titles={}, selected_titles=[0] * 8,
                mail={}, experience_receipts={}, last_login_day=0, login_days=0, shengyuan_notified=False)


def ensure(state):
    if not state.achievements:
        state.achievements = initial()
    return state.achievements


def validate(progress):
    if progress == {}:
        return
    from achievement_catalog import SHENGYUAN_ID, catalog
    base_fields = initial().keys() - {'shengyuan_notified'}
    if type(progress) is not dict or progress.keys() - {'shengyuan_notified'} != base_fields:
        raise ValueError('成就存档字段错误')
    data = catalog()
    for field, limit, keys in (('completed', min(MAX_COMPLETIONS, len(data['definitions'])), data['definitions']),
                              ('counters', 15311, data['requirements']),
                              ('claimed_levels', 4, {str(i) for i in range(4)}),
                              ('titles', 1120, {str(i) for i in range(1, 1120)})):
        rows = progress[field]
        if type(rows) is not dict or len(rows) > limit:
            raise ValueError('成就存档记录数量错误：' + field)
        maximum = 2**64 - 1 if field == 'counters' else 36 if field == 'claimed_levels' else 2**32 - 1
        for key, value in rows.items():
            if key not in keys or type(value) is not int or not 0 <= value <= maximum:
                raise ValueError('成就存档记录错误：' + field)
            if field in ('completed', 'titles') and not value:
                raise ValueError('成就完成时间不能为空')
    if ('shengyuan_notified' in progress and type(progress['shengyuan_notified']) is not bool
            or progress.get('shengyuan_notified', False)
            and str(SHENGYUAN_ID) not in progress['completed']):
        raise ValueError('生缘成就通知记录错误')
    selected = progress['selected_titles']
    if type(selected) is not list or len(selected) != 8 or any(type(v) is not int or not 0 <= v < 1120 for v in selected):
        raise ValueError('成就称号栏错误')
    if len([v for v in selected if v]) != len({v for v in selected if v}):
        raise ValueError('成就称号不能重复佩戴')
    for field in ('last_login_day', 'login_days'):
        if type(progress[field]) is not int or not 0 <= progress[field] < 2**32:
            raise ValueError('成就存档数值错误：' + field)
    import re
    receipts = progress['experience_receipts']
    if type(receipts) is not dict or len(receipts) > 4096:
        raise ValueError('成就阅历回执数量错误')
    for token, ids in receipts.items():
        if (re.fullmatch('[0-9a-f]{32}[.][0-9a-f]{64}', token) is None
                or type(ids) is not list or not 1 <= len(ids) <= 20
                or any(type(aid) is not int or str(aid) not in data['definitions'] for aid in ids)):
            raise ValueError('成就阅历回执错误')
    if type(progress['mail']) is not dict or len(progress['mail']) > len(data['definitions']):
        raise ValueError('成就奖励邮件数量错误')
    for key, row in progress['mail'].items():
        if key not in data['definitions'] or type(row) is not dict or row.keys() != {'sent', 'read_at', 'claimed', 'taken', 'items'}:
            raise ValueError('成就奖励邮件字段错误')
        if (type(row['sent']) is not int or not 0 < row['sent'] < 2**31
                or type(row['read_at']) is not int or not 0 <= row['read_at'] < 2**31
                or type(row['claimed']) is not bool or row['claimed'] and not row['read_at']
                or type(row['items']) is not list or not 1 <= len(row['items']) <= 5):
            raise ValueError('成就奖励邮件状态错误')
        if (type(row['taken']) is not int or not 0 <= row['taken'] < 1 << len(row['items'])
                or row['claimed'] != (row['taken'] == (1 << len(row['items'])) - 1)):
            raise ValueError('成就奖励邮件附件状态错误')
        for item in row['items']:
            if (type(item) is not list or len(item) != 3 or any(type(v) is not int for v in item)
                    or not 0 < item[0] < 2**32 or not 0 < item[1] <= 65535 or item[2] not in (0, 1)):
                raise ValueError('成就奖励邮件物品错误')


def record_login(state, now):
    progress = ensure(state)
    day = int(datetime.fromtimestamp(now, LOCAL_TIME).strftime('%Y%m%d'))
    if day <= progress['last_login_day']:
        return False
    progress['last_login_day'] = day
    progress['login_days'] += 1
    return True
