"""领地挑战入场凭据、阵营和参战记录。"""
from dataclasses import dataclass
from bisect import bisect_left
from collections import Counter
from functools import cache
from itertools import groupby
import json
from pathlib import Path
import struct

from actor_activity_state import DAY, day_start
from family_manor_bids import FIGHT_END, FIGHT_START, PENALTY_PRICES, penalty_at
import family_manor_guards as guards
from skill_protocol import response


ENTER_REQ, ENTER_RSP = 0x503e, 0x503f
REPAIR_REQ, REPAIR_RSP = 0x5068, 0x5069
RECORD_REQ, RECORD_RSP = 0x506a, 0x506b
HISTORY_REQ, HISTORY_RSP = 0x5070, 0x5071
SAVE_VERSION = 187
TIMED_LOSS_VERSION = 189
REPAIR_SAVE_VERSION = 192
BOARD_SAVE_VERSION = 193
COMMAND_LOSS_SAVE_VERSION = 195
EARLY_EXIT_SAVE_VERSION = 196
ASSIST_SAVE_VERSION = 197
REPAIR_ACTION = 'manor_repair'
REPAIR_COST = (20_000_000, 30_000_000, 40_000_000, 50_000_000)
REPAIR_HP = (30, 30, 20, 20)
MORALE = 1000
EVENT = 20026
KILL_ACHIEVEMENT_EVENTS = {False: 200261, True: 200251}
SHOW_BOARD, UPDATE_BOARD, SHOW_RULES = 20326, 16332, 17753
UNDERSTRENGTH_NOTICES = (20116, 20124)
COMMANDER_LOSS = 3
COMMANDER_NOTICES = (20005, 20003)
EARLY_EXIT_LOSS = 5
PERSONAL_EXHAUSTED_NOTICE = 17005
ASSIST_SECONDS = 30
# INSTANCE.20026：低于10人每个完整分钟扣100。离线10个角色槽含双方帮主。
UNDERSTRENGTH_LOSS = 100
MIN_LEVEL = {1: 61, 2: 61, 3: 30}
RESULT_LIMIT = 512
FORT_THRESHOLDS = (20, 40, 80, 120, 200, 300, 500, 700, 950, 1000)
FORT_DAMAGE = (600, 500, 400, 300, 275, 245, 225, 200, 100, 0)
PENALTY_CHANGE = (-9, -3, -3, -2, -2, -1, -1, 0, 1, 3)


@cache
def routes():
    path = Path(__file__).resolve().parent / 'static/social/family_manor_battle_routes.json'
    return {row['site']: row for row in json.loads(path.read_bytes())}


def fight_open(day, now):
    return day + DAY + FIGHT_START <= now < day + DAY + FIGHT_END


def instance_id(day, site):
    return 0x4d414e4f52000000 | (day // DAY << 8) | site


def enter_reply(site, kind, error=0):
    return response(ENTER_RSP, struct.pack('>iBi', site, kind, error))


def repair_count(fort, now):
    saved_day, count = fort.get('repair', (0, 0))
    return count if day_start(now) == saved_day else 0


def repair_reply(error=0, count=0):
    return response(REPAIR_RSP, struct.pack('>ii', error, count))


def history_reply(site, records, error=0):
    from build_create_role_probe import cs
    from family_manor import sites
    from family_manor_bids import SITE_TYPES

    rows = records_for(site, records)[:50]
    data = bytearray(struct.pack('>iBi', error, site, len(rows)))
    for row in rows:
        attack, defence = row['names']
        damage, first, last = row.get('fort_hit', (0, 0, 0))
        data.extend(struct.pack('>i', row['ended']) + cs(attack.encode()) + cs(defence.encode()))
        kind = 0 if row.get('raid') else SITE_TYPES[sites()[site]['kind']]
        data.extend(struct.pack('>q5B', damage, row['winner'] == 2, kind,
                                first, last, bool(row['captured'])))
    return response(HISTORY_RSP, data)


def records_for(site, records):
    return sorted((row for row in records.values() if row['site'] == site),
                  key=lambda row: (row['ended'], row['day']), reverse=True)


def record_reply(site, records, error=0):
    from build_create_role_probe import cs

    rows = records_for(site, records)[:50]
    data = bytearray(struct.pack('>ii', error, 2*len(rows)))
    for row in rows:
        hit, first, last = row.get('fort_hit', (0, 0, 0))
        for index, guild in enumerate(row['pair'], 1):
            attacker = index == 1
            data.extend(struct.pack('>Q3i4B', guild, row['source'] if attacker else site, row['ended'],
                                    hit if attacker else 0, row['winner'] == index, not attacker,
                                    first if attacker else 0, last if attacker else 0))
            data.extend(cs(row['names'][index-1].encode()))
    return response(RECORD_RSP, data)


def contribution_rows(fort, families):
    from build_create_role_probe import cs

    damage = fort['damage']
    first = next(iter(damage), None)
    ranked = sorted(damage, key=lambda guild: (-damage[guild][0], damage[guild][1], int(guild)))
    return tuple(struct.pack('>QqiB', int(guild), *damage[guild], 0)
                 + cs(families[int(guild)]['name'].encode()) + bytes((guild == first,))
                 for guild in ranked if int(guild) in families)[:100]


def destination(site, side, *, revive=False):
    route = routes()[site]
    x, y, z, layer = route['revive' if revive else 'entry'][side-1]
    return dict(map_id=route['map'], x=x, y=y, z=z, layer=layer, direction=0.)


@dataclass(frozen=True)
class CombatSide:
    day: int
    site: int
    pair: tuple
    side: int
    raid: bool = False

    @property
    def instance(self):
        if self.raid:
            from family_manor_raid import instance_id as raid_id
            return raid_id(self.day, self.site)
        return instance_id(self.day, self.site)

    @property
    def guild(self):
        return self.pair[self.side - 1]

    def open_at(self, now):
        if self.raid:
            from family_manor_raid import FIGHT_END as raid_end, FIGHT_START as raid_start
            return self.day + raid_start <= now < self.day + raid_end
        return fight_open(self.day, now)

    @classmethod
    def from_context(cls, scene):
        match = scene['manor_match']
        return cls(scene['created'], match['site'], tuple(match['pair']), match['side'], match.get('raid', False))


def pvp_identity(host):
    travel = host.store.state.travel
    scene = travel['instance']
    if (scene is None or 'manor_match' not in scene or scene['phase'] != 'active' or travel['pending']
            or scene['map_id'] != host.map_id):
        return None
    side = CombatSide.from_context(scene)
    social = host.store.state.social
    return side if social['family_id'] == side.guild and side.open_at(int(host.store.wall_clock())) else None


def record_entry(social, side):
    book = social['manor_combat']
    key = str(side.instance)
    if key not in book:
        while len(book) >= 32:
            del book[min(book, key=int)]
        book[key] = dict(day=side.day, site=side.site, pair=list(side.pair), side=side.side, deaths=0)
        if side.raid:
            book[key]['raid'] = True
    row = book[key]
    if tuple(row['pair']) != side.pair or row['side'] != side.side:
        raise ValueError('领地参战记录与当前阵营不符。')
    return row


def record_defeat(social, side, now, killer, *, commander=False):
    row = record_entry(social, side)
    row['deaths'] += 1
    row.setdefault('losses', []).append(now)
    if commander:
        row.setdefault('commander_losses', []).append(now)
    if killer is None:
        row.pop('contacts', None)
        return
    kills = row.setdefault('killers', {})
    key = str(killer)
    kills[key] = kills.get(key, 0) + 1
    if commander and side.raid:
        commanders = row.setdefault('commander_killers', {})
        commanders[key] = commanders.get(key, 0) + 1
    for actor, at in row.pop('contacts', {}).items():
        if actor != key and 0 <= now - at <= ASSIST_SECONDS:
            assists = row.setdefault('assists', {})
            assists[actor] = assists.get(actor, 0) + 1


def record_hit(social, side, now, source, hp_lost, killed, *, commander=False):
    if killed:
        record_defeat(social, side, now, source, commander=commander)
    elif hp_lost:
        row = record_entry(social, side)
        contacts = {actor: at for actor, at in row.get('contacts', {}).items() if 0 <= now - at <= ASSIST_SECONDS}
        contacts[str(source)] = now
        row['contacts'] = contacts


def personal_morale(row):
    return max(0, MORALE - row['deaths'] - EARLY_EXIT_LOSS * row.get('early_exits', 0))


def score(day, site, pair, progress, now):
    start = day + DAY + FIGHT_START
    deadline = day + DAY + FIGHT_END
    empty_deadline = min(deadline, start + (MORALE+UNDERSTRENGTH_LOSS-1)//UNDERSTRENGTH_LOSS*60)
    key = str(instance_id(day, site))
    actors = {}
    losses = []
    for actor, social in progress.items():
        row = social['manor_combat'].get(key)
        if row is None or tuple(row['pair']) != pair:
            continue
        actors[actor] = row
        side = row['side'] - 1
        timed = row.get('losses', ())
        losses.extend((stamp, side, 1) for stamp in timed if stamp <= now)
        losses.extend((stamp, side, COMMANDER_LOSS) for stamp in row.get('commander_losses', ()) if stamp <= now)
        if now >= empty_deadline:
            losses.append((empty_deadline, side, row['deaths'] - len(timed)))
    for stamp in range(start + 60, min(now, deadline) + 1, 60):
        losses.extend(((stamp, 0, UNDERSTRENGTH_LOSS), (stamp, 1, UNDERSTRENGTH_LOSS)))
    morale = [MORALE, MORALE]
    for stamp, at_time in groupby(sorted(losses), key=lambda loss: loss[0]):
        for _, side, points in at_time:
            morale[side] -= points
        if min(morale) <= 0:
            winner = 1 if not actors or morale[0] > morale[1] else 2
            final = [max(0, points) for points in morale]
            difference = abs(final[0]-final[1]) if any(final) else min(MORALE, abs(morale[0]-morale[1]))
            return final, actors, (stamp, winner, final, difference)
    if now < deadline:
        return morale, actors, None
    return morale, actors, (deadline, 1 if not actors or morale[0] > morale[1] else 2,
                            morale, abs(morale[0]-morale[1]))


def commander_defeats(side, progress, now):
    defeats = [0, 0]
    key = str(side.instance)
    for social in progress.values():
        row = social['manor_combat'].get(key)
        if row is not None and tuple(row['pair']) == side.pair:
            defeats[row['side']-1] += bisect_left(row.get('commander_losses', ()), now+1)
    return tuple(defeats)


def result(day, site, attacker, bid, progress, now):
    return score(day, site, (attacker, bid['target']), progress, now)[2]


def build_panel(side, progress, now, revive_at):
    from native_family_npc_combat import REVIVE_SECONDS
    from static.dungeons.designer_event_protocol import full_data

    morale, actors, _ = score(side.day, side.site, side.pair, progress, now)
    kills, assists = Counter(), Counter()
    for row in actors.values():
        kills.update(row.get('killers', {}))
        assists.update(row.get('assists', {}))
    slots = [0] * 32
    slots[1], slots[4], slots[5] = side.site, morale[1], morale[0]
    slots[6] = REVIVE_SECONDS
    slots[7] = revive_at - REVIVE_SECONDS if revive_at else 0
    rows = []
    for actor, row in sorted(actors.items()):
        stats = [0] * 40
        stats[1] = personal_morale(row)
        stats[2], stats[3], stats[5], stats[6] = assists[str(actor)], kills[str(actor)], 1+row['side'], MORALE - stats[1]
        rows.append((actor, stats))
    return full_data(EVENT, side.day+DAY+FIGHT_START, event_ints=slots, actor_rows=rows)


def settle(world, groups, progress, families, now):
    from family_manor import owner_camp, sites
    from family_manor_treasure import owner_changed as treasure_owner_changed

    owners, started, forts, records = (world[key] for key in ('owners', 'since', 'forts', 'results'))
    finished = []
    for (day, site), rows in groups.items():
        if now < max(bid['end'] for _, bid in rows) or day + DAY + FIGHT_START > now:
            continue
        attacker, bid = rows[0]
        key = str(instance_id(day, site))
        if (key in records or bid['status'] not in ('pending', 'winner') or bid['target'] not in families
                or (bid['status'] == 'pending' and owners.get(site) != bid['target'])):
            continue
        outcome = result(day, site, attacker, bid, progress, now)
        if outcome is not None:
            ended, winner, morale, difference = outcome
            finished.append((ended, site, day, attacker, bid, winner, morale, difference))

    for ended, site, day, attacker, bid, winner, morale, difference in sorted(finished):
        source = bid['source']
        if site in world['guards'] and owners.get(site) == bid['target']:
            pair = attacker, bid['target']
            survivors = guards.living(world['guards'][site], guards.totals(instance_id(day, site), pair, progress))
            if survivors:
                world['guards'][site] = survivors
            else:
                del world['guards'][site]
        if winner == 2 and bid['kind'] == 2 and source and sites()[source]['kind'] == 2:
            family = families[attacker]
            layers, base = penalty_at(family.get('manor_penalty'), ended)
            change = PENALTY_CHANGE[bisect_left(FORT_THRESHOLDS, difference)]
            updated = min(len(PENALTY_PRICES) - 1, layers + change)
            if updated > 0:
                family['manor_penalty'] = [updated, ended if updated > layers else base]
            else:
                family.pop('manor_penalty', None)
        challenger = owners.get(source, 0) if source else attacker
        defender = owners.get(site, 0)
        captured = 0
        protection = 0
        fort_hit = []
        if winner == 1:
            captured = challenger
        elif bid['kind'] == 2 and defender in families and challenger in families and challenger != defender:
            row = forts.setdefault(site, dict(hp=MORALE, protect=0, damage={}))
            damage = min(row['hp'], FORT_DAMAGE[bisect_left(FORT_THRESHOLDS, difference)])
            if damage:
                hits = row['damage']
                first = not hits
                score = hits.setdefault(str(challenger), [0, ended])
                score[0] += damage + 50*first
                row['hp'] -= damage
                fort_hit = [damage, int(first), int(row['hp'] == 0)]
                if row['hp'] == 0:
                    score[0] += 100
                    candidates = sorted(((int(guild), score) for guild, score in hits.items()),
                                        key=lambda hit: (-hit[1][0], hit[0] != challenger, hit[1][1], hit[0]))
                    for candidate, (points, _) in candidates:
                        if candidate != defender and candidate in families and owner_camp(site, families[candidate]):
                            captured = candidate
                            source = next((place for place, guild in owners.items() if guild == candidate), 0)
                            days = (ended - started.get(site, world['distributed_at'])) // DAY
                            base_halves = min(10, max(2, days))
                            total = sum(item[0] for item in hits.values())
                            protection = ended + (base_halves*points + 2*total - 1)//(2*total) * DAY
                            break
                    if not captured:
                        forts.pop(site)
        if (captured in families and captured != defender and owner_camp(site, families[captured])
                and (source or captured not in owners.values())):
            owners[site] = captured
            started[site] = ended
            treasure_owner_changed(world, site, ended)
            world['guards'].pop(site, None)
            forts.pop(site, None)
            if protection:
                forts[site] = dict(hp=MORALE, protect=protection, damage={})
            if source:
                world['guards'].pop(source, None)
                if defender in families and families[defender]['alliance'] == families[captured]['alliance']:
                    owners[source] = defender
                    started[source] = ended
                else:
                    owners.pop(source, None)
                    started.pop(source, None)
                treasure_owner_changed(world, source, ended)
                forts.pop(source, None)
        else:
            captured = 0
        key = str(instance_id(day, site))
        records[key] = dict(day=day, site=site, source=bid['source'], pair=[attacker, bid['target']],
                            names=[families[attacker]['name'], families[bid['target']]['name']],
                            winner=winner, morale=morale, ended=ended, captured=captured)
        if fort_hit:
            records[key]['fort_hit'] = fort_hit
    return bool(finished)


def validate_world_results(world, sites):
    for field in ('since', 'forts', 'vacant'):
        rows = world[field]
        if type(rows) is not dict or not rows.keys() <= {str(site) for site in sites}:
            raise ValueError('无效领地分配记录。')
    owners = world['owners']
    if (not world['since'].keys() <= owners.keys() or not world['forts'].keys() <= owners.keys()
            or not world['vacant'].keys().isdisjoint(owners)
            or any(type(value) is not int or not world['distributed_at'] <= value < 2**31
                   for value in world['since'].values())):
        raise ValueError('无效领地占领时间或槽位。')
    from family_manor_buildings import validate as validate_estate
    for site, estate in world['vacant'].items():
        validate_estate(estate)
        if estate['site'] != int(site):
            raise ValueError('空置领地建筑位置不符。')
    for site, fort in world['forts'].items():
        if (sites[int(site)]['kind'] != 1 or type(fort) is not dict
                or fort.keys() - {'repair'} != {'hp', 'protect', 'damage'}
                or type(fort['hp']) is not int or not 0 < fort['hp'] <= MORALE
                or type(fort['protect']) is not int or not 0 <= fort['protect'] < 2**31
                or type(fort['damage']) is not dict or len(fort['damage']) > MORALE):
            raise ValueError('无效总舵守备记录。')
        if 'repair' in fort:
            stamp = fort['repair']
            if (type(stamp) is not list or len(stamp) != 2 or any(type(value) is not int for value in stamp)
                    or not 0 < stamp[0] < 2**31 or day_start(stamp[0]) != stamp[0]
                    or not 1 <= stamp[1] <= len(REPAIR_COST)):
                raise ValueError('无效总舵守备维修记录。')
        for guild, damage in fort['damage'].items():
            if (not guild.isascii() or not guild.isdecimal() or len(guild) > 20 or not 0 < int(guild) < 2**64
                    or type(damage) is not list or len(damage) != 2
                    or any(type(value) is not int for value in damage)
                    or not 1 <= damage[0] < 2**63 or not world['distributed_at'] <= damage[1] < 2**31):
                raise ValueError('无效总舵守备伤害。')
    records = world['results']
    if type(records) is not dict or len(records) > RESULT_LIMIT:
        raise ValueError('无效领地挑战历史。')
    for key, row in records.items():
        fields = {'day', 'site', 'source', 'pair', 'names', 'winner', 'morale', 'ended', 'captured'}
        if (type(row) is not dict or row.keys() - {'fort_hit'} != fields
                or any(type(row[field]) is not int for field in ('day', 'site', 'source', 'winner', 'ended', 'captured'))
                or not 0 < row['day'] < 2**31 - 2*DAY or day_start(row['day']) != row['day']
                or row['site'] not in sites or row['source'] not in {0, *sites} or row['source'] == row['site']
                or not row['day']+DAY+FIGHT_START <= row['ended'] <= row['day']+DAY+FIGHT_END
                or not 0 <= row['captured'] < 2**64 or row['winner'] not in (1, 2)
                or type(row['names']) is not list or len(row['names']) != 2
                or any(type(name) is not str or not 0 < len(name.encode()) <= 31 or '\0' in name for name in row['names'])
                or type(row['morale']) is not list or len(row['morale']) != 2
                or any(type(score) is not int or not 0 <= score <= MORALE for score in row['morale'])
                or key != str(instance_id(row['day'], row['site']))):
            raise ValueError('无效领地挑战结算记录。')
        validate_side(dict(site=row['site'], side=row['winner'], pair=row['pair']))
        if 'fort_hit' in row:
            hit = row['fort_hit']
            if (sites[row['site']]['kind'] != 1 or row['winner'] != 2 or type(hit) is not list or len(hit) != 3
                    or any(type(v) is not int for v in hit) or not 1 <= hit[0] <= max(FORT_DAMAGE)
                    or hit[1] not in (0, 1) or hit[2] not in (0, 1)):
                raise ValueError('无效总舵守备战报。')


def validate_side(row):
    if (type(row['site']) is not int or row['site'] not in routes()
            or type(row['side']) is not int or row['side'] not in (1, 2)
            or type(row['pair']) is not list or len(row['pair']) != 2
            or any(type(guild) is not int or not 0 < guild < 2**64 for guild in row['pair'])
            or row['pair'][0] == row['pair'][1]):
        raise ValueError('无效领地战阵营凭据。')


def validate_records(book):
    if type(book) is not dict or len(book) > 32:
        raise ValueError('无效领地参战记录。')
    for key, row in book.items():
        if (type(row) is not dict or
                row.keys() - {'losses', 'killers', 'commander_losses', 'early_exits', 'contacts', 'assists',
                              'raid', 'reward_level', 'rewarded', 'commander_killers', 'guard_hits'} !=
                {'day', 'site', 'pair', 'side', 'deaths'}
                or type(row['day']) is not int or not 0 < row['day'] < 2**31 - 2 * DAY
                or day_start(row['day']) != row['day']
                or type(row['deaths']) is not int or not 0 <= row['deaths'] <= MORALE
                or 'raid' in row and row['raid'] is not True):
            raise ValueError('无效领地参战记录字段。')
        validate_side(row)
        side = CombatSide(row['day'], row['site'], tuple(row['pair']), row['side'], row.get('raid', False))
        if side.raid:
            from family_manor_raid import scheduled_day
            if (not scheduled_day(side.day) or 'early_exits' in row
                    or 'reward_level' in row and (type(row['reward_level']) is not int or not 60 <= row['reward_level'] <= 200)
                    or 'rewarded' in row and row['rewarded'] is not True):
                raise ValueError('无效地盘掠夺参战记录。')
        elif {'reward_level', 'rewarded', 'commander_killers'} & row.keys():
            raise ValueError('掠夺奖励标记只能用于掠夺场次。')
        if key != str(side.instance):
            raise ValueError('领地参战场次编号不符。')
        if 'guard_hits' in row:
            guards.validate_hits(row)
        if 'early_exits' in row and (type(row['early_exits']) is not int or
                                    not 1 <= row['early_exits'] <= MORALE // EARLY_EXIT_LOSS):
            raise ValueError('无效领地提前离场次数。')
        if 'losses' in row:
            losses = row['losses']
            if (type(losses) is not list or not 1 <= len(losses) <= row['deaths']
                    or any(type(stamp) is not int or not side.open_at(stamp) for stamp in losses)
                    or losses != sorted(losses)):
                raise ValueError('无效领地阵亡时间表。')
        if 'commander_losses' in row:
            losses = row['commander_losses']
            if (type(losses) is not list or not 1 <= len(losses) <= len(row.get('losses', ()))
                    or any(type(stamp) is not int for stamp in losses) or losses != sorted(losses)
                    or Counter(losses) - Counter(row['losses'])):
                raise ValueError('无效领地指挥官阵亡时间表。')
        for field in ('killers', 'assists', 'contacts'):
            if field not in row:
                continue
            actors = row[field]
            if (type(actors) is not dict or not 1 <= len(actors) <= 10
                    or any(not actor.isascii() or not actor.isdecimal() or len(actor) > 20 or not 0 < int(actor) < 2**64
                           or type(value) is not int for actor, value in actors.items())):
                raise ValueError('无效领地战个人战绩。')
            if field == 'contacts':
                if any(not side.open_at(at) for at in actors.values()):
                    raise ValueError('无效领地战助攻伤害时间。')
            else:
                deaths = len(row.get('losses', ()))
                if (any(not 1 <= count <= deaths for count in actors.values())
                        or field == 'killers' and sum(actors.values()) > deaths):
                    raise ValueError('无效领地战击败或助攻次数。')
        if side.raid:
            commander_killers = row.get('commander_killers', {})
            kills = row.get('killers', {})
            if (type(commander_killers) is not dict
                    or any(type(count) is not int or not 1 <= count <= kills.get(actor, 0)
                           for actor, count in commander_killers.items())
                    or sum(commander_killers.values()) != len(row.get('commander_losses', ()))):
                raise ValueError('无效地盘掠夺指挥官击败记录。')
