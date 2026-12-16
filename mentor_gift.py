"""内门师徒由本机 GM 登记。敬师牌的接收次数随师父存档，跨徒弟共用。"""
from native_purchase_store import Offer, PurchaseError
from weekly_calendar_state import week_start

KEY = 'mentor_gift'
TOKEN = 40103305
LOCK = 40103309
BOX = 40103304
LIMIT = 3
TARGET_NOTICE = '请选中已登记且在线的内门师父，单个使用敬师牌。'
FURNITURE_NOTICE = '家具交互状态下无法使用敬师牌'


def register(catalog, row):
    from gift_catalog import compile_row

    condition = ('if  CheckTargetCanAcceptMentorItem()~=true then LuaSendNotice("未选中师门师父或师门师父本周3次已满"); '
                 f'return elseif CheckBuffLayerNum(199002,1) then LuaSendNotice("{FURNITURE_NOTICE}"); return false else return true end')
    script = f'AddGoods({LOCK},1,true);TargetAddGoods({BOX},1,true);TargetAddMentorItemAcceptCount()'
    if (row['condition'] != condition or row['other_effect'] != script
            or (row['preprocess'], row['batch_max'], row['cooldown']) != (2, 1, 200)):
        raise ValueError('敬师牌原条件或师徒奖励已变化')
    rule = compile_row(dict(row, condition='', preprocess=0, other_effect=f'AddGoods({LOCK},1,true)'),
                       {str(t): dict(kind='normal') for t in (TOKEN, LOCK)}, {TOKEN: 2, LOCK: 2})
    rule.update(grants=[], mode='native_mentor_gift', script=script, condition=condition, preprocess=2, batch_max=1)
    catalog['items'][str(TOKEN)] = rule
    catalog['unsupported'].pop(str(TOKEN), None)


def validate(record):
    if (type(record) is not dict or set(record) != {'master', 'week', 'received'}
            or any(type(v) is not int for v in record.values()) or not 0 <= record['master'] < 2**64
            or not 0 <= record['week'] < 2**32 or not 0 <= record['received'] <= LIMIT
            or bool(record['received']) != bool(record['week'])
            or record['week'] and week_start(record['week']) != record['week']):
        raise ValueError('内门师父或敬师牌每周接收记录无效')


def _progress(state):
    return state.identity['activities'].setdefault(KEY, dict(master=0, week=0, received=0))


def set_master(state, master_id):
    _progress(state)['master'] = master_id


def grant(context, student, draft, teacher, destination, now):
    if _progress(draft)['master'] != teacher.actor:
        raise PurchaseError(TARGET_NOTICE)
    record = _progress(destination)
    week = week_start(now)
    if week < record['week']:
        raise PurchaseError('当前时间早于上次收取敬师牌的周次。')
    if record['week'] != week:
        record.update(week=week, received=0)
    if record['received'] >= LIMIT:
        raise PurchaseError('师父本周已接收三次敬师牌，道具已保留。')
    entry = context.active[0].entry_skills
    interaction = context.housing.interaction if context.housing else None
    if ((interaction is not None and interaction.protected_entity is not None and interaction.room.owner_slot)
            or (entry is not None and entry.state is not None
                and entry._buff(entry.state, student.actor, 199002, entry.clock()))):
        raise PurchaseError(FURNITURE_NOTICE)
    for store, state, tid, who in ((student, draft, LOCK, '你的'), (teacher, destination, BOX, '师父的')):
        reward = Offer('mentor.gift', tid, 1, 'points', 0, 1)
        store._offer(reward)
        try:
            store._deliver(state, reward, 1)
        except PurchaseError as error:
            if str(error) != 'Bag is full':
                raise
            raise PurchaseError(who + '背包空间不足，敬师牌已保留。') from error
    record['received'] += 1
