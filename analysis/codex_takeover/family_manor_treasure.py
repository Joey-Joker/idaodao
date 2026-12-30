"""江湖异宝的领地分配与寿命，取自 ManorTreasureTable 和 ManorTreasureCfgTable。"""
from datetime import datetime, timedelta, timezone
from random import Random

from actor_activity_state import DAY, OFFSET, day_start
from family_manor_buildings import project


KINDS = (1, 2, 3, 4, 5)
ITEM_BASE = 3000000
ITEMS = frozenset(ITEM_BASE+kind for kind in KINDS)
DROP_NOTICE = 12698
SALARY_KIND = 1
SALARY_REWARD = (2002038, 1, 1)
MAX_LIFE = 20
DAILY_CHECK = 15*60
DAILY_COST, TRANSFER_COST = 1, 2
BEIJING = timezone(timedelta(seconds=OFFSET))


def month_start(now):
    local = datetime.fromtimestamp(now, BEIJING)
    return int(local.replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp())


def validate(state, owners, raids):
    if (type(state) is not dict or state.keys() - {'raid'} != {'month', 'checked', 'sites'}
            or type(state['month']) is not int or not 0 < state['month'] < 2**31
            or month_start(state['month']) != state['month']
            or type(state['checked']) is not int or not state['month']-DAY <= state['checked'] < 2**31
            or day_start(state['checked']) != state['checked']
            or state['checked'] >= state['month'] and month_start(state['checked']) != state['month']):
        raise ValueError('无效的江湖异宝账期。')
    rows = state['sites']
    if (type(rows) is not dict or len(rows) > len(KINDS) or not rows.keys() <= owners.keys()
            or any(type(row) is not list or len(row) != 2 or type(row[0]) is not int or row[0] not in KINDS
                   or type(row[1]) is not int or not 0 < row[1] <= MAX_LIFE for row in rows.values())):
        raise ValueError('无效的江湖异宝归属。')
    transit = state.get('raid', {})
    if (type(transit) is not dict or not transit.keys() <= raids.keys() or len(transit) > len(KINDS)
            or any(type(row) is not list or len(row) != 4 or any(type(i) is not int for i in row)
                   or row[0] not in KINDS or not 0 < row[1] <= MAX_LIFE
                   or not (0 <= row[2] < 2**64 and 0 <= row[3] < 2**64 and bool(row[2]) == bool(row[3]))
                   or raids[key]['day'] < state['month'] or not row[2] and raids[key]['closed']
                   for key, row in transit.items())):
        raise ValueError('无效的掠夺战江湖异宝账目。')
    kinds = [row[0] for row in (*rows.values(), *transit.values())]
    if len(set(kinds)) != len(kinds):
        raise ValueError('同一异宝出现了多个归属。')


def age(state, checked):
    days = (checked-state['checked'])//DAY
    if days <= 0:
        return False
    cost = days*DAILY_COST
    state['sites'] = {site: [kind, life-cost] for site, (kind, life) in state['sites'].items() if life > cost}
    for key, row in tuple(state.get('raid', {}).items()):
        row[1] -= cost
        if row[1] <= 0:
            del state['raid'][key]
    state['checked'] = checked
    return True


def settle(world, sites, families, now):
    from family_manor import owner_camp

    if not world['distributed_at']:
        return False
    month, checked = month_start(now), day_start(now-DAILY_CHECK)
    state = world['treasure']
    if state is not None and month <= state['month']:
        return month == state['month'] and age(state, checked)
    eligible = {site: families[guild] for site, guild in world['owners'].items()
                if guild in families and sites[site]['kind'] in (1, 2) and owner_camp(site, families[guild])}
    if state is None and not eligible:
        return False
    branches = {}
    for site, guild in eligible.items():
        if sites[site]['kind'] == 2:
            at = max(month, world['distributed_at'])
            score = project(sites[site], guild.get('manor'), at)['exp']
            branches.setdefault(guild['alliance'], []).append((-score, site))
    picked = [min(rows)[1] for _, rows in sorted(branches.items())]
    rng = Random(f"{month}:{world['distributed_at']}")
    pool = sorted(eligible.keys()-set(picked))
    picked.extend(rng.sample(pool, min(len(KINDS)-len(picked), len(pool))))
    kinds = list(KINDS)
    rng.shuffle(kinds)
    state = dict(month=month, checked=month-DAY, sites={str(site): [kind, MAX_LIFE] for site, kind in zip(picked, kinds)})
    age(state, checked)
    world['treasure'] = state
    return True


def owner_changed(world, site, ended):
    state = world['treasure']
    if state is None or ended < state['month']:
        return
    key = str(site)
    row = state['sites'].get(key)
    if row is None:
        return
    if row[1] <= TRANSFER_COST or site not in world['owners']:
        del state['sites'][key]
    else:
        row[1] -= TRANSFER_COST


def at_site(world, site):
    state = world['treasure']
    return (0, 0) if state is None else state['sites'].get(str(site), (0, 0))


def at_raid(world, instance):
    state = world['treasure']
    return None if state is None else state.get('raid', {}).get(str(instance))


def release(world, key, match, progress):
    from family_manor_guards import totals
    from family_manor_raid_guards import WAVES, killed

    state = world['treasure']
    site = match['site']
    if (state is None or match['day'] < state['month'] or world['owners'].get(site) != match['pair'][1]
            or str(site) not in state['sites'] or at_raid(world, key) is not None):
        return False
    if killed(totals(int(key), tuple(match['pair']), progress)) != len(WAVES):
        return False
    gem = state['sites'].pop(str(site))
    state.setdefault('raid', {})[key] = [*gem, 0, 0]
    return True


def finish_raid(world, key, match):
    gem = at_raid(world, key)
    if gem is None or gem[2]:
        return
    site = match['site']
    state = world['treasure']
    if world['owners'].get(site) == match['pair'][1]:
        state['sites'].setdefault(str(site), gem[:2])
    del state['raid'][key]


def drop_on_exit(root, proposed, context, actor, now):
    from family_manor import world as load_world
    from family_manor_battle import CombatSide
    from family_manor_raid import shortage_result

    side = CombatSide.from_context(context)
    if not side.raid or not side.open_at(now):
        return False
    world = load_world(root, {}, now)
    gem = at_raid(world, side.instance)
    if gem is None or gem[2] != actor:
        return False
    match = world['raids'][str(side.instance)]
    if not match['closed'] and shortage_result(match, now) is None:
        before = len(proposed.items)
        proposed.items[:] = [item for item in proposed.items
                             if (item.guid, item.template_id) != (gem[3], ITEM_BASE+gem[0])]
        return len(proposed.items) != before
    return False


def deposit(world, proposed, family, actor):
    from family_manor import owner_camp, sites

    state = world['treasure']
    entries = {} if state is None else state.get('raid', {})
    items = {item.guid: item for item in proposed.items if item.container == 2 and item.template_id in ITEMS}
    for key, gem in entries.items():
        kind, life, carrier, guid = gem
        if carrier != actor or guid not in items or items[guid].template_id != ITEM_BASE+kind:
            continue
        match = world['raids'][key]
        if not match['closed']:
            return '掠夺战结束后才能上交江湖异宝。'
        played = proposed.social['manor_combat'].get(key)
        if played is None or played['pair'] != match['pair'] or match['pair'][played['side']-1] != family['id']:
            return '请向本场掠夺战参战的帮派上交江湖异宝。'
        site = next((site for site, guild in world['owners'].items()
                     if guild == family['id'] and sites()[site]['kind'] in (1, 2) and owner_camp(site, family)), None)
        if site is None:
            return '本帮需占领总舵或分舵才能上交江湖异宝。'
        if str(site) in state['sites']:
            return '领地已有江湖异宝，暂不能上交。'
        if any(world['raids'][active]['site'] == site and not world['raids'][active]['closed'] for active in entries):
            return '本帮领地的江湖异宝仍在争夺中。'
        if site != match['site']:
            life -= TRANSFER_COST
        if life <= 0:
            return '江湖异宝寿命不足以迁入该领地。'
        state['sites'][str(site)] = [kind, life]
        proposed.items.remove(items[guid])
        del entries[key]
        return True
    return False
