"""原帮派资源上交请求、道具单位和帮派配置。"""
from fractions import Fraction
from functools import cache
from pathlib import Path
import re
import struct

from actor_activity_state import DAY
from skill_protocol import request_body, response


REQUEST, RESULT = 0x2566, 0x256B
MONEY, JADE = 1, 2
NPC_PERSONAL, NPC_PUBLIC, BAG = 1, 2, 3
ITEM_KINDS = {2002054: MONEY, 2002055: JADE, 3000006: MONEY, 3000007: JADE}
PERSONAL = frozenset((3000006, 3000007))
UNIT = {MONEY: 10_000, JADE: 5}
SILVER_PER_PERSONAL_ITEM = 5000
ACTION = 'resource_donation'
SAVE_VERSION = 205
NPC_TEMPLATE = 10124725
NPC_POINTS = {(10010, 12195): (223504, 106287), (250014, 491): (75765, 148789)}


@cache
def rules():
    path = Path(__file__).parent / 'static/social/family_table_00.xml'
    raw = path.read_text(encoding='utf-8')
    row = re.search(r'<m_Familys nCrossDeclareNum=[^>]+>', raw)[0]
    attrs = dict(re.findall(r'(\w+)\s*=\s*"([^"]+)"', row))
    return {MONEY: (int(attrs['nResDonateMoneyMax']), int(attrs['nMoneyMax']), Fraction(attrs['fResDonateContMoney'])),
            JADE: (int(attrs['nResDonateJadeMax']), int(attrs['nJadeMax']), Fraction(attrs['fResDonateContJade']))}


def initial():
    return dict(day=0, spent=[0, 0], families={}, weeks={})


def member_totals(book, guild, week):
    total = book['families'].get(guild, (0, 0))
    weeks = book['weeks'].get(guild, {})
    if week is None:
        return tuple((amount, 0, 0) for amount in total)
    current = weeks.get(str(week), (0, 0))
    previous = weeks.get(str(week - 7 * DAY), (0, 0))
    return tuple(zip(total, current, previous, strict=True))


def decode(inner, actor):
    body = request_body(REQUEST, inner)
    if len(body) != 13 or struct.unpack_from('>Q', inner, 16)[0] != actor:
        raise ValueError('无效帮派资源上交请求')
    kind, npc, position = struct.unpack('>BQi', body)
    if kind == BAG and npc == 0 and position >= 0:
        return kind, npc, position
    if kind in (NPC_PERSONAL, NPC_PUBLIC) and npc and position == 0:
        return kind, npc, position
    raise ValueError('无效帮派资源上交方式')


def result(actor, kind, error=0):
    return response(RESULT, struct.pack('>Qii', actor, kind, error))
