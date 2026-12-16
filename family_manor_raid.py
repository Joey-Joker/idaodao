"""地盘掠夺竞拍账目及据点摘要的类型0槽。"""
import struct
from bisect import bisect_right
from collections import Counter

from actor_activity_state import DAY, day_start
from build_create_role_probe import cs
from family_manor_bids import EMPTY_BID, PRICE_UNIT, encode_bid
from family_resource_donation import JADE, MONEY, UNIT
from weekly_calendar_state import week_start


KIND = 0
ACTION = 'manor_raid_bid'
LEDGER = 'manor_raid_bids'
SAVE_VERSION = 199
MATCH_SAVE_VERSION = 201
REWARD_SAVE_VERSION = 202
DUTIES = (1, 12)  # FamilyAuthTable.bloot
MIN_GUILD_LEVEL = 5  # ManorCommTable.iPlunderFamilyLevel
ATTACK_POWER = (1600, 1800)  # ManorPlunderCostTable.iFamilyPower，最多两次
OPEN, CLOSE = 19*3600, 20*3600
FIGHT_START, FIGHT_END = 20*3600+30*60, 21*3600+10*60
EVENT = 20025
SHOW_BOARD, START_TIMER = 651104, 375
SHOW_RESULT = 20782
SIDE_HELP = (12602, 12554)
MIN_PLAYER_LEVEL, ELITE_SECONDS = 60, 180
MIN_SIDE_PLAYERS, SHORTAGE_SECONDS = 20, 180
SHORTAGE_NOTICES = (21070, 21073)
EXTENSION, MAX_EXTENSION = 300, 600
BASE_PRICE, MAX_PRICE = 5_000_000, 20_000_000_000_000
PRICE_STAGES = ((100_010_000, 50_000_000), (500_010_000, 50_000_000),
                (1_000_010_000, 100_000_000))
RESOURCES = (
    ((0, 10_000, 30_000, 50_000, 100_000, 200_000, 500_000, 750_000, 1_000_000),
     (500, 1000, 2000, 3000, 4500, 6000, 7500, 9000, 10500), PRICE_UNIT),
    ((0, 1000, 2000, 5000, 10_000, 20_000, 50_000, 100_000, 200_000),
     (10, 25, 50, 125, 250, 500, 1000, 1500, 2000), 1),
)
LOOT_ITEMS = (3000006, 3000007)
LOOT_UNITS = (UNIT[MONEY], UNIT[JADE])
LOOT_WAVES = 5


def instance_id(day, site):
    return 0x4d52414944000000 | (day // DAY << 8) | site


def scheduled_day(day):
    return day_start(day) == day and (day - week_start(day)) // DAY in (1, 3)


def resources(family):
    return [min(balance, totals[bisect_right(limits, balance // unit) - 1] * unit)
            for balance, (limits, totals, unit) in zip((family['money'], family['jade']), RESOURCES)]


def loot_amounts(reserve, wave):
    amounts = []
    for held, (_, totals, unit), item_unit in zip(reserve, RESOURCES, LOOT_UNITS, strict=True):
        # 余额不足只会截断最低档。按累计可分配份额换算，跨波保留不足一件的资源。
        per_wave = next(total*unit for total in totals if held <= total*unit) // LOOT_WAVES
        amounts.append(min(held, (wave+1)*per_wave)//item_unit - min(held, wave*per_wave)//item_unit)
    return amounts


def unclaimed_resources(match):
    remaining = match['reserve'].copy()
    for wave, mask in match.get('loot', {}).items():
        for slot, (units, amount) in enumerate(zip(LOOT_UNITS, loot_amounts(match['reserve'], int(wave)), strict=True)):
            if mask & (1 << slot):
                remaining[slot] -= units*amount
    return remaining


def validate_matches(matches, sites):
    from family_manor_battle import validate_side

    if type(matches) is not dict or len(matches) > 512:
        raise ValueError('无效地盘掠夺场次账目。')
    for key, row in matches.items():
        if (type(row) is not dict or row.keys() - {'ranking', 'short_since', 'loot'} != {'day', 'site', 'source', 'pair', 'reserve', 'closed',
                                                  'names', 'honor', 'winner'}
                or type(row['day']) is not int or not scheduled_day(row['day'])
                or type(row['site']) is not int or row['site'] not in sites
                or type(row['source']) is not int or row['source'] not in sites or row['source'] == row['site']
                or key != str(instance_id(row['day'], row['site']))
                or type(row['closed']) is not int or row['closed'] != 0
                and not row['day'] + FIGHT_START + ELITE_SECONDS + SHORTAGE_SECONDS <= row['closed'] <= row['day'] + FIGHT_END
                or type(row['winner']) is not int or row['winner'] not in ((1, 2) if row['closed'] else (0,))
                or type(row['honor']) is not list or len(row['honor']) != 2
                or any(type(n) is not int or not 0 <= n < 2**31 for n in row['honor'])
                or type(row['names']) is not list or len(row['names']) != 2
                or any(type(s) is not str or not 0 < len(s.encode()) <= 31 or '\0' in s for s in row['names'])
                or type(row['reserve']) is not list or len(row['reserve']) != 2
                or any(type(n) is not int or not 0 <= n <= totals[-1] * unit
                       for n, (_, totals, unit) in zip(row['reserve'], RESOURCES))):
            raise ValueError('无效地盘掠夺场次记录。')
        validate_side(dict(site=row['site'], pair=row['pair'], side=1))
        if 'loot' in row:
            loot = row['loot']
            if (type(loot) is not dict or not loot or not loot.keys() <= {str(wave) for wave in range(LOOT_WAVES)}
                    or any(type(mask) is not int or not 1 <= mask <= 3
                           or any(mask & (1 << slot) and amount == 0 for slot, amount in
                                  enumerate(loot_amounts(row['reserve'], int(wave)))) for wave, mask in loot.items())):
                raise ValueError('无效地盘掠夺战利品账目。')
        if 'short_since' in row:
            stamps = row['short_since']
            if (type(stamps) is not list or len(stamps) != 2 or not any(stamps)
                    or any(type(stamp) is not int or stamp != 0 and not
                           row['day'] + FIGHT_START + ELITE_SECONDS <= stamp < row['day'] + FIGHT_END
                           for stamp in stamps)):
                raise ValueError('无效地盘掠夺缺员时间。')
        if 'ranking' in row:
            ranking = row['ranking']
            if (not row['closed'] or type(ranking) is not list or len(ranking) > 240
                    or any(type(rank) is not list or len(rank) != 5 or any(type(n) is not int for n in rank)
                           or not 0 < rank[0] < 2**64 or rank[1] not in (1, 2)
                           or any(not 0 <= n < 2**31 for n in rank[2:]) for rank in ranking)
                    or len({rank[0] for rank in ranking}) != len(ranking)
                    or ranking != sorted(ranking, key=lambda rank: (-rank[3], rank[0]))
                    or row['honor'] != [sum(rank[3] for rank in ranking if rank[1] == side) for side in (1, 2)]):
                raise ValueError('无效地盘掠夺排名。')


def auction_day(now):
    today = day_start(now)
    weekday = (today - week_start(now)) // DAY
    if weekday == 0:
        return today - 4*DAY
    return today - (weekday - (3 if weekday >= 3 else 1))*DAY


def auction_time(day, rows):
    return day + OPEN, max((bid['end'] for _, bid in rows), default=day + CLOSE)


def minimum(top):
    if not top:
        return BASE_PRICE
    increment = next((raise_by for threshold, raise_by in reversed(PRICE_STAGES) if top >= threshold), 10_000_000)
    return top + increment


def participants_match(owners, families, source, site, guild, target):
    from family_manor import owner_camp

    return (owners.get(source) == guild and owners.get(site) == target and target in families
            and families[guild]['level'] >= MIN_GUILD_LEVEL
            and families[guild]['alliance'] != families[target]['alliance']
            and owner_camp(source, families[guild]) and owner_camp(site, families[target]))


def weekly_count(groups, site, now):
    week = week_start(now)
    return sum(bid['status'] in ('winner', 'played') for day in (week + DAY, week + 3*DAY)
               for _, bid in groups.get((day, site), ()))


def attendance(match, actors, progress):
    counts = [0, 0]
    key = str(instance_id(match['day'], match['site']))
    for actor in actors & progress.keys():
        social = progress[actor]
        row = social['manor_combat'].get(key)
        if row is not None and row['pair'] == match['pair'] and social['family_id'] == match['pair'][row['side']-1]:
            counts[row['side']-1] += 1
    return counts


def observe_attendance(match, counts, now):
    previous = match.get('short_since', [0, 0])
    observed = [((started or now) if count < MIN_SIDE_PLAYERS else 0) for started, count in zip(previous, counts)]
    if observed == previous:
        return False
    if any(observed):
        match['short_since'] = observed
    else:
        match.pop('short_since')
    return True


def shortage_result(match, now):
    attacker, defender = match.get('short_since', (0, 0))
    deadline = min((stamp + SHORTAGE_SECONDS for stamp in (attacker, defender) if stamp), default=None)
    if deadline is None or deadline >= match['day'] + FIGHT_END or now < deadline:
        return None
    return deadline, 2 if attacker else 1


def scores(match, progress):
    key = str(instance_id(match['day'], match['site']))
    records = {actor: social['manor_combat'][key] for actor, social in progress.items()
               if key in social['manor_combat'] and social['manor_combat'][key]['pair'] == match['pair']}
    kills, assists, commanders = Counter(), Counter(), Counter()
    for row in records.values():
        kills.update(row.get('killers', {}))
        assists.update(row.get('assists', {}))
        commanders.update(row.get('commander_killers', {}))
    return {actor: (row['side'], kills[str(actor)], 3*kills[str(actor)] + assists[str(actor)] + 10*commanders[str(actor)],
                    row['deaths'])
            for actor, row in records.items()}


def ranking(match, progress):
    return sorted(([actor, *stats] for actor, stats in scores(match, progress).items()),
                  key=lambda rank: (-rank[3], rank[0]))


def reward(level, rank, honor, won):
    if honor < 50 or not 61 <= level <= 120:
        return 0, 0, 0
    if level <= 80:
        fame, tokens = (744, 240) if won else (384, 0)
    else:
        fame, tokens = (840, 360) if won else (480, 0)
    return fame, tokens, 300 if 1 <= rank <= 128 else 0


def panel(side, progress, match):
    from static.dungeons.designer_event_protocol import full_data

    slots = [0]*32
    slots[1], slots[12] = side.site, match['source']
    rows = []
    ranked = match['ranking'] if 'ranking' in match else ranking(match, progress)
    if match['closed']:
        slots[27] = 3 - match['winner']
    for rank, (actor, team, kills, honor, deaths) in enumerate(ranked, 1):
        stats = [0]*40
        stats[1], stats[2] = rank if match['closed'] else 0, deaths
        stats[5], stats[8], stats[6] = team + 1, kills, honor
        slots[6-team] += honor
        rows.append((actor, stats))
    return full_data(EVENT, side.day + FIGHT_START, event_ints=slots, actor_rows=rows)


def encode(site, groups, now, unions, matches):
    day = auction_day(now)
    rows = groups.get((day, site), ())
    opens, closes = auction_time(day, rows)
    phase = 0 if now < opens else 1 if now < closes else 2
    guild, top = (next(((guild, bid) for guild, bid in rows if bid['status'] in ('winner', 'played')), (0, None))
                  if phase == 2 else rows[0] if rows else (0, None))
    match = matches.get(str(instance_id(day, site)))
    ready = match is not None and not match['closed']
    incoming = struct.pack('>Q', guild) + cs(top['name'].encode()) + bytes((match['source'],)) if ready else b''
    return (struct.pack('>Bi', KIND, int(ready)) + incoming
            + struct.pack('>iBii', weekly_count(groups, site, now), ready,
                          day + FIGHT_END if ready else 0, day + FIGHT_START if ready else 0)
            + encode_bid(phase, guild, top, closes if rows or phase == 1 else 0, unions) + EMPTY_BID)


def validate(book):
    fields = {'site', 'source', 'target', 'price', 'at', 'end', 'name', 'status'}
    if type(book) is not dict or len(book) > 3*24:
        raise ValueError('无效领地掠夺竞拍账目')
    for key, bid in book.items():
        date, _, site = key.partition(':')
        if not date.isascii() or not date.isdecimal() or len(date) > 10 or date != str(int(date)):
            raise ValueError('无效领地掠夺竞拍日期')
        day = int(date)
        if not scheduled_day(day):
            raise ValueError('无效领地掠夺竞拍日期')
        if type(bid) is not dict or bid.keys() != fields:
            raise ValueError('无效领地掠夺竞拍记录')
        limits = {'site': (1, 24), 'source': (1, 24), 'target': (1, 2**64 - 1),
                  'price': (BASE_PRICE, MAX_PRICE), 'at': (day + OPEN, day + CLOSE + MAX_EXTENSION - 1),
                  'end': (day + CLOSE, day + CLOSE + MAX_EXTENSION)}
        if any(type(bid[field]) is not int or not low <= bid[field] <= high
               for field, (low, high) in limits.items()):
            raise ValueError('无效领地掠夺竞拍字段')
        if (site != str(bid['site']) or bid['price'] % PRICE_UNIT or bid['source'] == bid['site'] or bid['at'] >= bid['end']
                or (bid['end'] - day - CLOSE) % EXTENSION
                or bid['status'] not in ('pending', 'winner', 'refunded', 'played')
                or type(bid['name']) is not str or not 0 < len(bid['name'].encode()) <= 31 or '\0' in bid['name']):
            raise ValueError('无效领地掠夺竞拍状态')
