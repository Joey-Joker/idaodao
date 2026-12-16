"""枭野结算后的帮派拍品和参战分红名单。"""
from functools import cache
import json
from pathlib import Path
import re

import family_xiaoye as xiaoye
from family_gift_depot import MAIL_SECONDS
from family_xiaoye_mail import sent_at
from weekly_calendar_state import week_start


KEY = re.compile(r'([pf])\.([0-9a-f]{16})\.([1-9][0-9]{0,9})')
BATTLE = {'p': xiaoye.PRIOR, 'f': xiaoye.FINAL}


@cache
def rules():
    return json.loads((Path(__file__).resolve().parent / 'static/social/family_xiaoye_sales.json').read_bytes())


def settled_sales(actors):
    sales = {}
    for social in actors.values():
        for key, groups in social['xiaoye_sales'].items():
            if key in sales:
                raise ValueError('枭野同帮同场次拍卖重复结算')
            sales[key] = groups
    return sales


def best_boss(areas, guild, count):
    return min(((rank, area) for area, row in areas.items() for rank, entry in enumerate(row.guilds[:count])
                if entry.guild == guild), default=None)


def awards(actors, families, roles, guild, now):
    settled = settled_sales(actors)
    config = rules()
    alliance = families[guild]['alliance']
    stage = int(max(role['level'] for role in roles.values()) > 130)
    weeks = {int(period) for social in actors.values() for field in ('xiaoye_damage', 'xiaoye_pvp')
             for period in social[field]}
    result = {}
    for week in sorted(weeks):
        prior_key, final_key = (f'{kind}.{guild:016x}.{week}' for kind in ('p', 'f'))
        opened = sent_at(xiaoye.PRIOR, week)
        if prior_key not in settled and opened <= now < opened + MAIL_SECONDS:
            areas = xiaoye.area_results(actors, families, roles, week, alliance, now)
            best = best_boss(areas, guild, len(config['prior']))
            groups = []
            if best is not None:
                rank, area = best
                participants = sorted({row.actor for report in areas.values() for row in report.actors
                                       if row.guild == guild})
                groups.append([area, config['prior'][rank][stage], participants])
            for mid in sorted(xiaoye.moon_maps(actors, week)):
                for area in xiaoye.routes()[0][mid]['areas']:
                    row = areas.get(area)
                    if row is not None and row.owner is not None and row.owner.guild == guild:
                        fighters = sorted(actor.actor for actor in row.actors if actor.guild == guild)
                        groups.append([area, config['moon'], fighters])
            if groups:
                result[prior_key] = groups
        opened = sent_at(xiaoye.FINAL, week)
        if final_key not in settled and opened <= now < opened + MAIL_SECONDS:
            areas = xiaoye.area_results(actors, families, roles, week, alliance, now, battle=xiaoye.FINAL)
            groups = []
            best = best_boss(areas, guild, len(config['final_boss']))
            if best is not None:
                rank, area = best
                fighters = sorted(actor.actor for actor in areas[area].actors if actor.guild == guild)
                groups.append([area, config['final_boss'][rank][stage], fighters])
            for area, row in sorted(areas.items()):
                if row.owner is not None and row.owner.guild == guild:
                    fighters = sorted(actor.actor for actor in row.actors if actor.guild == guild)
                    groups.append([area, config['occupy'], fighters])
            damage = xiaoye.final_damage(actors, roles, week)[alliance]
            if guild in damage:
                limit = config['final_faction'][-1][1] - 1
                rank = xiaoye.ranked_guilds(damage)[:limit]
                placement = next((place for place, row in enumerate(rank, 1) if row[0] == guild), None)
                if placement is not None:
                    package = next(package for lo, hi, package in config['final_faction'] if lo <= placement < hi)
                    groups.append([0, package, sorted(damage[guild])])
            if groups:
                result[final_key] = groups
    return result


def validate(sales):
    from social_state import _integer

    if type(sales) is not dict:
        raise ValueError('无效枭野拍卖结算记录')
    if not sales:
        return
    config = rules()
    prior = {package for row in config['prior'] for package in row}
    final_boss = {package for row in config['final_boss'] for package in row}
    faction = {package for _, _, package in config['final_faction']}
    prior_areas = set().union(*(xiaoye.battle_areas(xiaoye.PRIOR, side) for side in (5, 6)))
    final_areas = set(xiaoye.battle_areas(xiaoye.FINAL, 5))
    for key, groups in sales.items():
        match = KEY.fullmatch(key) if type(key) is str else None
        if match is None:
            raise ValueError('无效枭野拍卖场次')
        kind, guild, period = match.groups()
        week = int(period)
        _integer(int(guild, 16), 1, 2**64 - 1, 'xiaoye_sales.guild')
        if week_start(week) != week or not 0 < sent_at(BATTLE[kind], week) < 2**31:
            raise ValueError('无效枭野拍卖周起点')
        if type(groups) is not list or not groups:
            raise ValueError('无效枭野拍卖分组')
        seen = set()
        for group in groups:
            if type(group) is not list or len(group) != 3:
                raise ValueError('无效枭野拍卖条目')
            area, reward, participants = group
            _integer(area, 0, 2**31 - 1, 'xiaoye_sales.area')
            _integer(reward, 1, 2**31 - 1, 'xiaoye_sales.reward')
            if kind == 'p' and reward == config['moon']:
                areas, packages, scope = prior_areas, {config['moon']}, area
            elif kind == 'p':
                areas, packages, scope = prior_areas, prior, 0
            elif reward == config['occupy']:
                areas, packages, scope = final_areas, {config['occupy']}, area
            elif area:
                areas, packages, scope = final_areas, final_boss, 0
            else:
                areas, packages, scope = {0}, faction, -1
            if scope in seen or area not in areas or reward not in packages:
                raise ValueError('枭野拍卖区域或奖励组不符')
            seen.add(scope)
            if type(participants) is not list or not participants:
                raise ValueError('枭野拍卖缺少参战名单')
            for actor in participants:
                _integer(actor, 1, 2**64 - 1, 'xiaoye_sales.participants')
            if participants != sorted(set(participants)):
                raise ValueError('枭野拍卖参战名单包含重复角色')
