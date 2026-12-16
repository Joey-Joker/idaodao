"""雀牌桌规则页中的胡牌牌型。"""

from collections import Counter


(PING_HU, ALL_TRIPLETS, PURE, SEVEN_PAIRS, SINGLE_WAIT, PURE_TRIPLETS, DRAGON_PAIRS,
 PURE_PAIRS, PURE_SINGLE_WAIT, EARTHLY, PURE_DRAGON_PAIRS, HEAVENLY, FOUR_GANGS,
 PURE_FOUR_GANGS) = range(14)


def sets(cards):
    if not cards:
        return True
    first = cards[0]
    if cards[:3] == (first,) * 3 and sets(cards[3:]):
        return True
    if (first & 15) > 7 or first + 1 not in cards or first + 2 not in cards:
        return False
    remaining = list(cards[1:])
    remaining.remove(first + 1)
    remaining.remove(first + 2)
    return sets(tuple(remaining))


def shape(hand, melds, lack):
    if len(hand) + 3 * len(melds) != 14:
        return None
    suits = {card >> 4 for card in hand}
    suits.update(meld[0] >> 4 for meld in melds)
    if lack in suits:
        return None
    pure = len(suits) == 1
    counts = Counter(hand)
    if not melds and all(count % 2 == 0 for count in counts.values()):
        if 4 in counts.values():
            return PURE_DRAGON_PAIRS if pure else DRAGON_PAIRS
        return PURE_PAIRS if pure else SEVEN_PAIRS
    if len(hand) == 2 and len(counts) == 1:
        if all(len(meld) == 4 for meld in melds):
            return PURE_FOUR_GANGS if pure else FOUR_GANGS
        return PURE_SINGLE_WAIT if pure else SINGLE_WAIT
    cards = tuple(sorted(hand))
    normal = None
    for card, count in counts.items():
        if count < 2:
            continue
        if all((n - (2 if tile == card else 0)) % 3 == 0 for tile, n in counts.items()):
            return PURE_TRIPLETS if pure else ALL_TRIPLETS
        remaining = list(cards)
        remaining.remove(card)
        remaining.remove(card)
        if sets(tuple(remaining)):
            normal = PURE if pure else PING_HU
    return normal


def waits(hand, melds, lack, tiles):
    owned = Counter(hand)
    for meld in melds:
        owned.update(meld)
    return {card for card in tiles if card >> 4 != lack and owned[card] < 4
            and shape([*hand, card], melds, lack) is not None}
