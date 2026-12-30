"""帮主返利的点券消费里程碑和原客户端报文。"""
from datetime import datetime, timedelta, timezone
from functools import cache
import json
import struct

from skill_protocol import request_body, response


CLAIM, CLAIM_RSP, QUERY, QUERY_RSP = range(0x26D6, 0x26DA)
SAVE_VERSION = 204
SPENDING = 'rebate_spending'
CLAIMS = 'rebate_claims'
# DividendBasicTable 的 2801 行。离线世界采用留档中的最近一期。
START = int(datetime(2026, 10, 16, tzinfo=timezone(timedelta(hours=8))).timestamp())
END = START + 7775999
SEASON = str(START)
# FamilyContributeawardTable 的 16 条实际配置。
TIERS = {
    tier: (points * 1000000, package, level)
    for tier, (points, package, level) in enumerate((
        (1, 1908180, 1), (5, 1908181, 2), (10, 1908182, 4), (15, 1908182, 4),
        (20, 1908182, 5), (25, 1908182, 5), (30, 1908183, 5), (35, 1908183, 5),
        (40, 1908183, 5), (45, 1908183, 5), (50, 1908183, 5), (60, 1908184, 5),
        (70, 1908184, 5), (80, 1908184, 5), (90, 1908184, 5), (100, 1908184, 5),
    ), 1)
}


def active(now):
    return START <= now < END


def record(social, points, now):
    guild = social['family_id']
    if guild and points and active(now):
        book = social[SPENDING].setdefault(SEASON, {})
        key = f'{guild:016x}'
        book[key] = book.get(key, 0) + points


def status(actors, family):
    key = f"{family['id']:016x}"
    points = sum(member_points(progress, key) for progress in actors.values())
    return points, family.get(CLAIMS, {}).get(SEASON, [])


def member_points(social, guild):
    return social[SPENDING].get(SEASON, {}).get(guild, 0)


@cache
def packages():
    from family_league_rewards import SOURCE

    wanted = {row[1] for row in TIERS.values()}
    result = {}
    for row in json.loads(SOURCE.read_bytes()):
        identifier = row['m_nId']
        if identifier not in wanted:
            continue
        items = tuple(zip(row['m_nItemIdArray'], row['m_nItemNumArray'], row['m_nItemBindArray'], strict=True))
        if (identifier in result or row['m_nMoneyTypeArray'] or row['m_nMoneyNumArray'] or not items
                or any(tid <= 0 or count <= 0 or flags != 1 for tid, count, flags in items)):
            raise ValueError('帮主返利奖励配置无效。')
        result[identifier] = items
    if result.keys() != wanted:
        raise ValueError('帮主返利奖励配置不完整。')
    return result


def decode(mid, inner, actor):
    body = request_body(mid, inner)
    if struct.unpack_from('>Q', inner, 16)[0] != actor:
        raise ValueError('帮主返利请求角色不符')
    if mid == QUERY and body == b'\0':
        return None
    if mid == CLAIM and len(body) == 4:
        return struct.unpack('>i', body)[0]
    raise ValueError('无效帮主返利请求')


def query_packet(points=0, claims=()):
    return response(QUERY_RSP, struct.pack('>Qi', points, len(claims)) +
                    b''.join(struct.pack('>i', tier) for tier in claims))


def claim_packet(tier, error=0):
    return response(CLAIM_RSP, struct.pack('>ii', error, tier))
