"""帮派许愿树的原作物配置、参与记录和阶段。"""
from actor_activity_state import day_start
from weekly_calendar_state import week_start

SEED, KIND, GROUP = 40101403, 3, 3
SAPLING_SHOP, SAPLING_SHELF, SAPLING_JADE = 4102, 5345, 1000
SAPLING_WEEK, BUY_ACTION = 'wish_sapling_week', 'wish_sapling_buy'
BLESS_REQ, WISH_REQ = 0x6b80, 0x6b84
BLESS, WISH, FINISHED = 4, 5, 24
PLANT_ACTION, BLESS_ACTION, WISH_ACTION = 'wish_plant', 'wish_bless', 'wish_make'
ACTIONS = (PLANT_ACTION, BLESS_ACTION, WISH_ACTION, BUY_ACTION)
GIFT_TOTAL = 'wish_boxes'
GIFT_TEMPLATE = 2500062
GIFT_COUNTS = (10, 20, 30)
CHILD_SECONDS, GROW_SECONDS, RIPE_SECONDS = 900, 900, 7200
LIFETIME = CHILD_SECONDS + GROW_SECONDS + RIPE_SECONDS
BLESS_LIMIT, RESERVED, WISH_LIMIT = 100, 50, 150
GROUP_DAILY_LIMIT, GROUP_WEEKLY_LIMIT = 2, 1
BLESS_COINS, WISH_ITEM = 150, 40102091
SAVE_VERSION = 222


def ripe_at(crop):
    blessed = crop['wish']['blessed']
    if len(blessed) == BLESS_LIMIT:
        return max(blessed.values())
    return crop['planted'] + CHILD_SECONDS + GROW_SECONDS


def expires_at(crop):
    return ripe_at(crop) + RIPE_SECONDS


def color(crop):
    count = len(crop['wish']['blessed'])
    return int(count >= 27) + int(count >= 53)


def stage(crop, now):
    ripe = ripe_at(crop)
    if now >= ripe:
        return ripe, 2, FINISHED if now >= expires_at(crop) else WISH
    grown = crop['planted'] + CHILD_SECONDS
    if now >= grown:
        return grown, 1, BLESS
    return crop['planted'], 0, BLESS


def count_in_period(operations, action, since, now):
    return sum(row['action'] == action and since <= row['at'] <= now for row in operations.values())


def reached_group_limit(operations, action, now):
    return (count_in_period(operations, action, day_start(now), now) >= GROUP_DAILY_LIMIT
            or count_in_period(operations, action, week_start(now), now) >= GROUP_WEEKLY_LIMIT)


def validate(crop):
    from social_state import _id_key, _integer

    state = crop['wish']
    if (type(state) is not dict or state.keys() != {'blessed', 'wished'} or crop['gathered'] != 0
            or type(state['blessed']) is not dict or len(state['blessed']) > BLESS_LIMIT
            or type(state['wished']) is not list or len(state['wished']) > WISH_LIMIT):
        raise ValueError('无效帮派许愿树记录。')
    for actor, at in state['blessed'].items():
        _id_key(actor, 'wish.blessed')
        _integer(at, crop['planted'], crop['planted'] + CHILD_SECONDS + GROW_SECONDS - 1, 'wish.blessed')
    for actor in state['wished']:
        if type(actor) is not str or actor not in state['blessed']:
            raise ValueError('未祝福的角色不能许愿。')
    if len(set(state['wished'])) != len(state['wished']):
        raise ValueError('重复许愿记录。')
