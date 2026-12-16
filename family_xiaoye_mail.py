"""枭野争锋个人奖与决战阵营普发奖的系统邮件。"""
from hashlib import sha256

from actor_activity_state import DAY
import family_xiaoye as xiaoye
from weekly_calendar_state import week_start


EXPIRE_SECONDS = 365 * DAY
PRIOR_PACKAGES = (1901001, 1901002, 1901003, 1901004)
PRIOR_RANK_PACKAGES = (1901101, 1901102, 1901103, 1901104, 1901105)
FINAL_PACKAGE = 1901224
KIND = {'p': xiaoye.PRIOR, 'f': xiaoye.FINAL}


def sent_at(battle, week):
    return week + 2 * DAY + xiaoye.WINDOWS[battle][2]


def latest_closed(battle, now):
    week = week_start(now)
    return week if sent_at(battle, week) <= now else week - 7 * DAY


def awards(actors, families, roles, actor, now, latest_final):
    social = actors[actor]
    alliance = social['alliance_id']
    if not alliance:
        return {}
    inbox = social['xiaoye_rewards']
    grants = {}
    prior_areas = {str(area) for area in xiaoye.battle_areas(xiaoye.PRIOR, alliance)}
    for period, by_guild in social['xiaoye_damage'].items():
        week = int(period)
        key = f'p.{week}'
        sent = sent_at(xiaoye.PRIOR, week)
        if key in inbox or not sent <= now < sent + EXPIRE_SECONDS:
            continue
        guilds = {int(guild, 16) for guild, areas in by_guild.items()
                  if any(areas[area][0] for area in prior_areas & areas.keys())}
        if not guilds:
            continue
        level = roles[actor]['level']
        participation = PRIOR_PACKAGES[sum(level > limit for limit in (120, 140, 150))]
        areas = xiaoye.area_results(actors, families, roles, week, alliance, now)
        rank = min((rank for result in areas.values()
                    for rank, guild in enumerate(result.guilds[:len(PRIOR_RANK_PACKAGES)])
                    if guild.guild in guilds), default=None)
        packages = [participation]
        if rank is not None:
            packages.append(PRIOR_RANK_PACKAGES[rank])
        grants[key] = dict(packages=packages, read_at=0, claimed=False)

    joined = social['alliance_joined_at'] or social['joined_at']
    final_areas = xiaoye.final_occupy_rules().keys()
    played = set()
    for progress in actors.values():
        played.update(progress['xiaoye_moon'])
        played.update(period for period, sources in progress['xiaoye_pvp'].items() if sources)
        played.update(period for period, by_guild in progress['xiaoye_damage'].items()
                      if any(areas[area][0] for areas in by_guild.values() for area in final_areas & areas.keys()))
    for period in played:
        week = int(period)
        key = f'f.{week}'
        sent = sent_at(xiaoye.FINAL, week)
        eligible = joined <= sent if joined else week == latest_final
        if key not in inbox and eligible and sent <= now < sent + EXPIRE_SECONDS:
            grants[key] = dict(packages=[FINAL_PACKAGE], read_at=0, claimed=False)
    return grants


def validate(inbox):
    from social_state import _integer

    if type(inbox) is not dict:
        raise ValueError('无效枭野个人奖励邮件')
    for key, row in inbox.items():
        kind, sep, period = key.partition('.') if type(key) is str else ('', '', '')
        if kind not in KIND or not sep or not period.isascii() or not period.isdecimal() or len(period) > 10:
            raise ValueError('无效枭野奖励场次')
        week = int(period)
        _integer(week, 1, 2**31 - 1, 'xiaoye_rewards.week')
        if str(week) != period or week_start(week) != week:
            raise ValueError('无效枭野奖励周起点')
        if type(row) is not dict or row.keys() != {'packages', 'read_at', 'claimed'} or type(row['claimed']) is not bool:
            raise ValueError('无效枭野奖励回执')
        packages = row['packages']
        if (type(packages) is not list or not packages or any(type(package) is not int for package in packages)
                or kind == 'f' and packages != [FINAL_PACKAGE]
                or kind == 'p' and (len(packages) > 2 or packages[0] not in PRIOR_PACKAGES
                                    or len(packages) == 2 and packages[1] not in PRIOR_RANK_PACKAGES)):
            raise ValueError('无效枭野奖励内容')
        sent = sent_at(KIND[kind], week)
        _integer(sent, 1, 2**31 - 1, 'xiaoye_rewards.sent')
        _integer(row['read_at'], sent if row['read_at'] else 0, 2**31 - 1, 'xiaoye_rewards.read_at')
        if row['claimed'] and not row['read_at']:
            raise ValueError('枭野奖励已领但缺少阅读时间')


def incoming(inbox, actor, now):
    rules = xiaoye._route_data()['personal_rewards']
    rows = []
    for key, receipt in inbox.items():
        kind, period = key.split('.')
        sent = sent_at(KIND[kind], int(period))
        expires = min(2**31 - 1, sent + EXPIRE_SECONDS)
        if not sent <= now < expires:
            continue
        items, flags = {}, {}
        silver = 0
        for reward in receipt['packages']:
            package = rules[str(reward)]
            for tid, count, binding in package['items']:
                items[tid] = items.get(tid, 0) + count
                flags[tid] = binding
            silver += package['bound_silver']
        title = '枭野争锋个人奖励' if kind == 'p' else '枭野决战阵营奖励'
        text = f'{title}已结算。领取附件时同时获得碎银{silver // 10000}金。'
        digest = sha256(f'xiaoye-mail:{actor}:{key}'.encode()).digest()
        mail = (1 << 48) | int.from_bytes(digest[:6], 'big')
        rows.append(dict(id=mail, sent=sent, expires=expires, sender='帮派' if kind == 'p' else '盟会', title=title, text=text,
                         attachments=tuple(items.items()), attachment_flags=flags, bound_silver=silver,
                         read_at=receipt['read_at'], claimed=receipt['claimed'], xiaoye_reward=key))
    return rows
