"""MahjongGameCfgTable 的牌桌积分及原流水编号。"""

from collections import Counter
from dataclasses import dataclass


BASE = 10
# 规则页编号和消息中的牌型编号顺序不同，见客户端 35940C0。
CARD_TYPES = (2, 3, 8, 5, 4, 9, 6, 11, 10, 15, 12, 14, 7, 13)
WIN_RATES = (1, 2, 4, 4, 4, 8, 4, 16, 16, 32, 16, 64, 4, 16)
DRAW_RATES = (1, 2, 4, 4, 1, 1, 1)
SPECIAL_DRAW_MINIMUM = (0, 0, 0, 0, 64, 32, 0)
FEED_GANG_POINTS, HELP_GANG_POINTS = 10, 10
CONCEALED_GANG_POINTS, ADD_GANG_POINTS = 20, 10
LACK_POINTS, NOT_WAITING_POINTS = 50, 10

(FEED_GANG, CONCEALED_GANG, ADD_GANG, SELF_DRAW, FROM_DISCARD, HELP_GANG, OPEN_GANG,
 LACK, NOT_WAITING, REFUND) = range(10)


@dataclass(frozen=True)
class Transfer:
    payer: int
    recipient: int
    points: int
    reason: int


def win_points(pattern, kind, hand, melds, card):
    cards = Counter(hand)
    cards[card] += 1
    for meld in melds:
        cards.update(meld)
    roots = sum(count == 4 for count in cards.values())
    fan = WIN_RATES[pattern] * DRAW_RATES[kind] * (1 << roots)
    return BASE * max(fan, SPECIAL_DRAW_MINIMUM[kind])
