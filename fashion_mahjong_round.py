"""雀牌桌准备、发牌、换三张、定缺与轮转。"""

from collections import Counter
from dataclasses import dataclass, field
from random import SystemRandom
import struct

import fashion_mahjong_hu as hu
import fashion_mahjong_score as score
from skill_protocol import response


PREPARE, PREPARE_RESULT, PREPARED, BEGIN = 0x7BD5, 0x7BD6, 0x7BD7, 0x7BD8
DICE, DEALT, CHANGE_START, CHANGED, CHANGE, CHANGE_RESULT = range(0x7BDC, 0x7BE2)
LACK_START, LACKS, LACK, LACK_RESULT, TURN = range(0x7BE2, 0x7BE7)
PREPARE_DEADLINE = 0x7C0A
DISCARDED, DISCARD, DISCARD_RESULT, ACTIONS, ACTION, ACTION_RESULT = range(0x7BE7, 0x7BED)
GANGED = 0x7BFE
WON, END, POINTS = 0x7BED, 0x7BEE, 0x7BF3
AUTO, AUTO_RESULT, AUTO_CHANGED = 0x7BF5, 0x7BF6, 0x7BF7
REQUESTS = (PREPARE, CHANGE, LACK, DISCARD, ACTION, AUTO)

NORMAL_TURN, PENG_TURN, OPEN_GANG_TURN, CONCEALED_GANG_TURN, ADD_GANG_TURN = range(5)
PASS, PENG, OPEN_GANG, HU, ADD_GANG, CONCEALED_GANG = range(6)
GANG_TURNS = {OPEN_GANG: OPEN_GANG_TURN, CONCEALED_GANG: CONCEALED_GANG_TURN, ADD_GANG: ADD_GANG_TURN}
FROM_DISCARD, SELF_DRAW, GANG_DRAW, LAST_DRAW, HEAVENLY_DRAW, EARTHLY_DRAW, ROB_GANG = range(7)

NOT_IN_ROOM = -7813001
INVALID_CARD = -7813005
WRONG_CHANGE_PHASE = -7813007
WRONG_LACK_PHASE = -7813008
BAD_CHANGE_COUNT = -7813010
CHANGE_DONE = -7813011
LACK_DONE = -7813012
BAD_LACK = -7813013
BAD_PREPARE = -7813015
WRONG_PLAY_PHASE = -7813017
NOT_YOUR_TURN = -7813019
INVALID_ACTION = -7813024
NO_ACTION = -7813025
BUSY = -7813026
WRONG_PREPARE_PHASE = -7813027
NOT_FULL = -7813031
MUST_DISCARD_LACK = -7813036
CHANGE_SUIT_MISMATCH = -7813043

PREPARE_SECONDS, CHANGE_SECONDS, LACK_SECONDS = 30, 30, 20
DISCARD_SECONDS, CLAIM_SECONDS = 20, 20
AUTO_SECONDS = 1
SUITS = range(3)
TILES = tuple((suit << 4) | rank for suit in SUITS for rank in range(1, 10))
RANDOM = SystemRandom()


def prepare_deadline():
    return response(PREPARE_DEADLINE, struct.pack('>i', PREPARE_SECONDS))


def reply(mid, actor, error, *, ready=False):
    if mid == PREPARE:
        return response(PREPARE_RESULT, struct.pack('>Qii', actor, ready, error))
    if mid == CHANGE:
        return response(CHANGE_RESULT, struct.pack('>ii', error, 0))
    result = {LACK: LACK_RESULT, DISCARD: DISCARD_RESULT, ACTION: ACTION_RESULT, AUTO: AUTO_RESULT}[mid]
    return response(result, struct.pack('>i', error))


@dataclass
class Round:
    players: tuple
    deadline: float | None
    phase: str = 'prepare'
    ready: set = field(default_factory=set)
    banker: int = 0
    wall: list = field(default_factory=list)
    hands: dict = field(default_factory=dict)
    choices: dict = field(default_factory=dict)
    lacks: dict = field(default_factory=dict)
    turn: int = 0
    current: int = 0
    discards: dict = field(default_factory=dict)
    melds: dict = field(default_factory=dict)
    drawn: int = 0
    draw_counts: Counter = field(default_factory=Counter)
    turn_kind: int = NORMAL_TURN
    claim_card: int = 0
    claims: dict = field(default_factory=dict)
    selected: dict = field(default_factory=dict)
    won: set = field(default_factory=set)
    win_tiles: list = field(default_factory=list)
    winning_cards: dict = field(default_factory=dict)
    concealed_gangs: set = field(default_factory=set)
    best_hu: dict = field(default_factory=dict)
    scores: Counter = field(default_factory=Counter)
    transfers: list = field(default_factory=list)
    automatic: set = field(default_factory=set)
    auto_at: float | None = None
    pure_wait_wins: list = field(default_factory=list)

    @property
    def wake_at(self):
        return self.deadline if self.auto_at is None else min(self.deadline, self.auto_at)

    def broadcast(self, out, packet, *, except_actor=0):
        for actor in self.players:
            if actor != except_actor:
                out[actor].append(packet)

    def update(self, mid, actor, body, now):
        out = self.advance(now, defer_auto=mid == AUTO)
        previous = self.phase, self.turn
        if mid == AUTO:
            self.set_auto(out, actor, body)
        elif mid == PREPARE:
            self.prepare(out, actor, body, now)
        elif actor in self.automatic:
            out[actor].append(reply(mid, actor, NO_ACTION if mid == ACTION else WRONG_PLAY_PHASE))
        elif mid == CHANGE:
            self.change(out, actor, body, now)
        elif mid == LACK:
            self.lack(out, actor, body, now)
        elif mid == DISCARD:
            card, = struct.unpack('>i', body)
            error = self.discard_error(actor, card)
            out[actor].append(reply(DISCARD, actor, error))
            if not error:
                self.discard(out, card, now)
        elif mid == ACTION:
            self.claim(out, actor, body, now)
        self.schedule_auto(now, previous)
        return out

    def set_auto(self, out, actor, body):
        value, = struct.unpack('>i', body)
        if value not in (0, 1):
            error = INVALID_ACTION
        elif value and self.phase == 'complete':
            error = WRONG_PLAY_PHASE
        else:
            error = 0
        out[actor].append(reply(AUTO, actor, error))
        if error or bool(value) == (actor in self.automatic):
            return
        if value:
            self.automatic.add(actor)
        else:
            self.automatic.remove(actor)
        self.broadcast(out, response(AUTO_CHANGED, struct.pack('>Qi', actor, value)))
        if value:
            return
        if actor in self.claims:
            self.prompt(out, actor, self.claims[actor])
        elif actor == self.current and self.phase == 'self_claim':
            gangs, actions = self.self_options()
            self.prompt(out, actor, actions, sorted(gangs))
        elif actor == self.current and self.phase == 'play':
            self.show_discard(out)

    def auto_targets(self):
        if self.phase == 'change':
            return tuple(actor for actor in self.players if actor in self.automatic and actor not in self.choices)
        if self.phase == 'lack':
            return tuple(actor for actor in self.players if actor in self.automatic and actor not in self.lacks)
        if self.phase in ('play', 'self_claim'):
            return (self.current,) if self.current in self.automatic else ()
        return tuple(actor for actor in self.claims if actor in self.automatic)

    def schedule_auto(self, now, previous):
        if not self.auto_targets():
            self.auto_at = None
        elif self.auto_at is None or previous != (self.phase, self.turn):
            self.auto_at = now + AUTO_SECONDS

    def run_auto(self, out, now):
        targets = self.auto_targets()
        if self.phase == 'change':
            self.default_change(out, now, targets)
        elif self.phase == 'lack':
            self.default_lack(out, now, targets)
        elif self.phase == 'play':
            self.default_discard(out, now)
        elif self.phase == 'self_claim':
            self.auto_self(out, now)
        else:
            for actor in targets:
                actions = self.claims.pop(actor)
                if HU in actions:
                    self.selected[actor] = HU
                elif OPEN_GANG in actions:
                    self.selected[actor] = OPEN_GANG
            if not self.claims:
                self.resolve_claims(out, now)

    def prepare(self, out, actor, body, now):
        value, = struct.unpack('>i', body)
        if value not in (0, 1):
            out[actor].append(reply(PREPARE, actor, BAD_PREPARE, ready=actor in self.ready))
            return
        if self.phase != 'prepare':
            out[actor].append(reply(PREPARE, actor, WRONG_PREPARE_PHASE, ready=actor in self.ready))
            return
        if self.deadline is None and value:
            self.deadline = now + PREPARE_SECONDS
            self.broadcast(out, prepare_deadline())
        was_ready = actor in self.ready
        if value:
            self.ready.add(actor)
        else:
            self.ready.discard(actor)
        out[actor].append(reply(PREPARE, actor, 0, ready=bool(value)))
        if bool(value) != was_ready:
            self.broadcast(out, response(PREPARED, struct.pack('>Qi', actor, value)), except_actor=actor)
        if len(self.ready) == len(self.players):
            self.deal(out, now)

    def deal(self, out, now):
        dice = RANDOM.randint(1, 6), RANDOM.randint(1, 6)
        self.wall = list(TILES) * 4
        RANDOM.shuffle(self.wall)
        self.broadcast(out, response(BEGIN, struct.pack('>i', self.banker)))
        self.broadcast(out, response(DICE, struct.pack('>ii', *dice)))
        for index, actor in enumerate(self.players):
            count = 14 if index == self.banker else 13
            cards = [self.wall.pop() for _ in range(count)]
            if index == self.banker:
                self.drawn = cards[-1]
            cards.sort()
            self.hands[actor] = cards
            out[actor].append(response(DEALT, struct.pack(f'>Qi{count}i', actor, count, *cards)))
        self.broadcast(out, response(CHANGE_START, struct.pack('>i', CHANGE_SECONDS)))
        self.phase = 'change'
        self.deadline = now + CHANGE_SECONDS

    def change(self, out, actor, body, now):
        if actor in self.choices:
            error = CHANGE_DONE
        elif self.phase != 'change':
            error = WRONG_CHANGE_PHASE
        else:
            count = struct.unpack_from('>i', body)[0]
            if count != 3 or len(body) != 16:
                error = BAD_CHANGE_COUNT
            else:
                cards = struct.unpack_from('>3i', body, 4)
                if Counter(cards) - Counter(self.hands[actor]):
                    error = INVALID_CARD
                elif len({card >> 4 for card in cards}) != 1:
                    error = CHANGE_SUIT_MISMATCH
                else:
                    self.choices[actor] = cards
                    out[actor].append(response(CHANGE_RESULT, struct.pack('>5i', 0, 3, *cards)))
                    if len(self.choices) == len(self.players):
                        self.exchange(out, now)
                    return
        out[actor].append(reply(CHANGE, actor, error))

    def exchange(self, out, now):
        # 四家顺序传递，每人只收到自己换出和收到的牌。
        for index, actor in enumerate(self.players):
            sent = self.choices[actor]
            received = self.choices[self.players[index - 1]]
            hand = self.hands[actor]
            for card in sent:
                hand.remove(card)
            hand.extend(received)
            hand.sort()
            out[actor].append(response(CHANGED, struct.pack('>7i', 0, *sent, *received)))
        self.broadcast(out, response(LACK_START, struct.pack('>i', LACK_SECONDS)))
        self.phase = 'lack'
        self.deadline = now + LACK_SECONDS

    def lack(self, out, actor, body, now):
        suit, = struct.unpack('>i', body)
        if actor in self.lacks:
            error = LACK_DONE
        elif self.phase != 'lack':
            error = WRONG_LACK_PHASE
        elif suit not in SUITS:
            error = BAD_LACK
        else:
            self.lacks[actor] = suit
            error = 0
        out[actor].append(reply(LACK, actor, error))
        if not error and len(self.lacks) == len(self.players):
            self.begin_turn(out, now)

    def begin_turn(self, out, now):
        body = struct.pack('>i', len(self.players))
        body += b''.join(struct.pack('>Qi', actor, self.lacks[actor]) for actor in self.players)
        self.broadcast(out, response(LACKS, body))
        self.current = self.players[self.banker]
        opening = self.hands[self.current]
        if self.drawn not in opening:
            self.drawn = opening[-1]
        self.discards = {actor: [] for actor in self.players}
        self.melds = {actor: [] for actor in self.players}
        self.winning_cards = {actor: [] for actor in self.players}
        self.open_turn(out, now)

    def open_turn(self, out, now, kind=NORMAL_TURN, source=0, card=0):
        self.turn += 1
        self.turn_kind = kind
        self.phase = 'play'
        self.deadline = now + DISCARD_SECONDS
        self.broadcast(out, response(TURN, struct.pack('>QiiQi', self.current, self.turn, kind, source, card)))
        if kind == PENG_TURN:
            self.drawn = 0
            return
        if self.current in self.won:
            self.phase = 'auto_play'
            self.deadline = now
            return
        gangs, actions = self.self_options()
        if actions:
            self.phase = 'self_claim'
            self.deadline = now + CLAIM_SECONDS
            if self.current not in self.automatic:
                self.prompt(out, self.current, actions, sorted(gangs))

    def self_options(self):
        gangs = self.self_gangs()
        actions = set(gangs.values())
        if self.win_shape(self.current) is not None:
            actions.add(HU)
        return gangs, actions

    def win_shape(self, actor, appended=0):
        hand = self.hands[actor]
        if appended:
            hand = [*hand, appended]
        return hu.shape(hand, self.melds[actor], self.lacks[actor])

    def self_gangs(self):
        if not self.wall:
            return {}
        actor = self.current
        lack = self.lacks[actor]
        counts = Counter(card for card in self.hands[actor] if card >> 4 != lack)
        gangs = {card: CONCEALED_GANG for card, count in counts.items() if count == 4}
        gangs.update((meld[0], ADD_GANG) for meld in self.melds[actor] if len(meld) == 3 and counts[meld[0]] == 1)
        if actor in self.won:
            gangs = {card: action for card, action in gangs.items()
                     if card == self.drawn and self.keeps_waits(actor, action, card)}
        return gangs

    def keeps_waits(self, actor, action, card):
        hand = self.hands[actor].copy()
        melds = self.melds[actor].copy()
        if action != OPEN_GANG:
            hand.remove(self.drawn)
        before = hu.waits(hand, melds, self.lacks[actor], TILES)
        if action == ADD_GANG:
            melds.remove((card,) * 3)
        else:
            for _ in range(3):
                hand.remove(card)
        melds.append((card,) * 4)
        return bool(before) and before == hu.waits(hand, melds, self.lacks[actor], TILES)

    def prompt(self, out, actor, actions, cards=()):
        mask = (1 << PASS) | sum(1 << action for action in actions)
        masks = [mask if player == actor else 0 for player in self.players]
        tiles = tuple(cards) + (0,) * (4 - len(cards))
        body = struct.pack('>6Q11i', *self.players, 0, 0, *masks, 0, 0, *tiles, len(cards))
        out[actor].append(response(ACTIONS, body))

    def resume_discard(self, out, now):
        self.phase = 'play'
        self.deadline = now + DISCARD_SECONDS
        if self.current not in self.automatic:
            self.show_discard(out)

    def show_discard(self, out):
        body = struct.pack('>QiiQi', self.current, self.turn, NORMAL_TURN, 0, 0)
        out[self.current].append(response(TURN, body))

    def discard_error(self, actor, card):
        if self.phase != 'play':
            return WRONG_PLAY_PHASE
        if actor != self.current:
            return NOT_YOUR_TURN
        hand = self.hands[actor]
        if card not in hand:
            return INVALID_CARD
        lack = self.lacks[actor]
        if card >> 4 != lack and any(tile >> 4 == lack for tile in hand):
            return MUST_DISCARD_LACK
        return 0

    def discard(self, out, card, now):
        source = self.current
        self.hands[source].remove(card)
        self.discards[source].append(card)
        self.broadcast(out, response(DISCARDED, struct.pack('>Qii', source, self.turn, card)))
        self.offer_claims(out, now, card, rob=False)

    def offer_claims(self, out, now, card, *, rob):
        self.claim_card = card
        self.phase = 'rob_claim' if rob else 'claim'
        self.deadline = now + CLAIM_SECONDS
        for actor in self.players:
            if actor == self.current or card >> 4 == self.lacks[actor]:
                continue
            actions = set()
            if self.win_shape(actor, card) is not None:
                actions.add(HU)
            if not rob:
                copies = self.hands[actor].count(card)
                if actor not in self.won and copies >= 2:
                    actions.add(PENG)
                if self.wall and copies == 3 and (actor not in self.won or self.keeps_waits(actor, OPEN_GANG, card)):
                    actions.add(OPEN_GANG)
            if actor in self.won:
                if actions:
                    self.selected[actor] = HU if HU in actions else OPEN_GANG
            elif actions:
                self.claims[actor] = actions
                if actor not in self.automatic:
                    self.prompt(out, actor, actions)
        if not self.claims:
            self.resolve_claims(out, now)

    def claim(self, out, actor, body, now):
        action, card = struct.unpack('>ii', body)
        if self.phase == 'self_claim' and actor == self.current:
            self.self_claim(out, actor, action, card, now)
            return
        if actor not in self.claims:
            error = NO_ACTION
        elif card or (action != PASS and action not in self.claims[actor]):
            error = INVALID_ACTION
        else:
            error = 0
        out[actor].append(reply(ACTION, actor, error))
        if error:
            return
        del self.claims[actor]
        if action != PASS:
            self.selected[actor] = action
        if not self.claims:
            self.resolve_claims(out, now)

    def resolve_claims(self, out, now):
        source = self.current
        card = self.claim_card
        rob = self.phase == 'rob_claim'
        self.claims.clear()
        selected, self.selected = self.selected, {}
        index = self.players.index(source)
        after_source = self.players[index + 1:] + self.players[:index]
        winners = tuple(actor for actor in after_source if selected.get(actor) == HU)
        if winners:
            patterns = tuple(self.win_shape(actor, card) for actor in winners)
            if rob:
                self.hands[source].remove(card)
            else:
                self.discards[source].pop()
            self.win(out, now, winners, patterns, source, card, ROB_GANG if rob else FROM_DISCARD)
            return
        if rob:
            self.gang(out, now, ADD_GANG, source, card, 1)
            return
        if not selected:
            self.draw_next(out, now)
            return
        actor, action = next(iter(selected.items()))
        self.discards[source].pop()
        self.current = actor
        if action == OPEN_GANG:
            self.gang(out, now, action, source, card, 3)
            return
        hand = self.hands[actor]
        hand.remove(card)
        hand.remove(card)
        self.melds[actor].append((card, card, card))
        self.open_turn(out, now, PENG_TURN, source, card)

    def self_claim(self, out, actor, action, card, now):
        if action == PASS and card == 0:
            out[actor].append(reply(ACTION, actor, 0))
            self.resume_discard(out, now)
        elif action == HU and card == 0 and (pattern := self.win_shape(actor)) is not None:
            out[actor].append(reply(ACTION, actor, 0))
            self.self_win(out, now, pattern)
        elif action in (CONCEALED_GANG, ADD_GANG) and self.self_gangs().get(card) == action:
            out[actor].append(reply(ACTION, actor, 0))
            self.declare_self_gang(out, now, action, card)
        else:
            out[actor].append(reply(ACTION, actor, INVALID_ACTION))

    def declare_self_gang(self, out, now, action, card):
        if action == ADD_GANG:
            self.offer_claims(out, now, card, rob=True)
        else:
            self.gang(out, now, CONCEALED_GANG, self.current, card, 4)

    def self_win(self, out, now, pattern):
        actor = self.current
        if self.turn == 1:
            kind = HEAVENLY_DRAW
        elif self.turn_kind in GANG_TURNS.values():
            kind = GANG_DRAW
        elif actor != self.players[self.banker] and self.draw_counts[actor] == 1:
            kind = EARTHLY_DRAW
        elif not self.wall:
            kind = LAST_DRAW
        else:
            kind = SELF_DRAW
        self.hands[actor].remove(self.drawn)
        self.win(out, now, (actor,), (pattern,), actor, self.drawn, kind)

    def win(self, out, now, winners, patterns, source, card, kind):
        self.won.update(winners)
        self.win_tiles.append(card)
        for actor, pattern in zip(winners, patterns, strict=True):
            self.winning_cards[actor].append(card)
            if score.CARD_TYPES[pattern] == 10:
                self.pure_wait_wins.append(actor)
        body = struct.pack('>i', len(winners))
        body += b''.join(struct.pack('>Qiii', actor, score.CARD_TYPES[pattern], kind, 0)
                         for actor, pattern in zip(winners, patterns, strict=True))
        body += struct.pack('>iQi', 0, source, card)
        self.broadcast(out, response(WON, body))
        for actor, pattern in zip(winners, patterns, strict=True):
            points = score.win_points(pattern, kind, self.hands[actor], self.melds[actor], card)
            if actor not in self.best_hu or points > self.best_hu[actor][0]:
                self.best_hu[actor] = (points, pattern, kind)
            if kind in (FROM_DISCARD, ROB_GANG):
                self.transfer(out, source, actor, points, score.FROM_DISCARD)
            else:
                for payer in self.players:
                    if payer != actor:
                        self.transfer(out, payer, actor, points, score.SELF_DRAW)
        self.draw_next(out, now)

    def transfer(self, out, payer, recipient, points, reason, *, debit_reason=None):
        debit_reason = reason if debit_reason is None else debit_reason
        self.transfers.append(score.Transfer(payer, recipient, points, reason))
        self.scores[payer] -= points
        self.scores[recipient] += points
        self.broadcast(out, response(POINTS, struct.pack('>QQii', payer, recipient, debit_reason, -points)))
        self.broadcast(out, response(POINTS, struct.pack('>QQii', recipient, payer, reason, points)))

    def gang(self, out, now, action, source, card, count):
        actor = self.current
        hand = self.hands[actor]
        melds = self.melds[actor]
        for _ in range(count):
            hand.remove(card)
        if action == ADD_GANG:
            melds[melds.index((card,) * 3)] = (card,) * 4
        else:
            melds.append((card,) * 4)
        if action == CONCEALED_GANG:
            self.concealed_gangs.add((actor, card))
        for player in self.players:
            face = 0 if action == CONCEALED_GANG and player != actor else card
            out[player].append(response(GANGED, struct.pack('>QQii', actor, source, action, face)))
        self.score_gang(out, actor, source, action)
        self.draw(out, now, GANG_TURNS[action], source, 0 if action == CONCEALED_GANG else card)

    def score_gang(self, out, actor, source, action):
        if action == OPEN_GANG:
            self.transfer(out, source, actor, score.FEED_GANG_POINTS, score.OPEN_GANG, debit_reason=score.FEED_GANG)
            for payer in self.players:
                if payer != actor:
                    self.transfer(out, payer, actor, score.HELP_GANG_POINTS, score.OPEN_GANG,
                                  debit_reason=score.HELP_GANG)
        else:
            reason, points = ((score.ADD_GANG, score.ADD_GANG_POINTS) if action == ADD_GANG
                              else (score.CONCEALED_GANG, score.CONCEALED_GANG_POINTS))
            for payer in self.players:
                if payer != actor:
                    self.transfer(out, payer, actor, points, reason)

    def draw_next(self, out, now):
        if not self.wall:
            self.finish(out)
            return
        self.current = self.players[(self.players.index(self.current) + 1) % len(self.players)]
        self.draw(out, now)

    def draw(self, out, now, kind=NORMAL_TURN, source=0, gang_card=0):
        card = self.wall.pop()
        self.hands[self.current].append(card)
        self.draw_counts[self.current] += 1
        self.drawn = card
        for actor in self.players:
            out[actor].append(response(DEALT, struct.pack('>Qii', self.current, 1, card if actor == self.current else 0)))
        self.open_turn(out, now, kind, source, gang_card)

    def finish(self, out):
        self.phase = 'complete'
        self.deadline = None
        self.ready.clear()
        for actor in self.players:
            if actor in self.automatic:
                self.broadcast(out, response(AUTO_CHANGED, struct.pack('>Qi', actor, 0)))
        self.automatic.clear()
        pigs = {actor for actor in self.players if any(card >> 4 == self.lacks[actor] for card in self.hands[actor])}
        waiting = {actor for actor in self.players if actor not in pigs and actor not in self.won
                   and hu.waits(self.hands[actor], self.melds[actor], self.lacks[actor], TILES)}
        unready = set(self.players) - pigs - waiting - self.won
        for payer in self.players:
            if payer in pigs:
                for recipient in self.players:
                    if recipient not in pigs:
                        self.transfer(out, payer, recipient, score.LACK_POINTS, score.LACK)
            elif payer in unready:
                for recipient in self.players:
                    if recipient in waiting:
                        self.transfer(out, payer, recipient, score.NOT_WAITING_POINTS, score.NOT_WAITING)
        refunding = pigs | unready
        for entry in tuple(self.transfers):
            if entry.recipient in refunding and entry.reason in (score.OPEN_GANG, score.CONCEALED_GANG, score.ADD_GANG):
                self.transfer(out, entry.recipient, entry.payer, entry.points, score.REFUND)
        body = struct.pack('>ii', 0, len(self.players))
        for actor in self.players:
            if actor in self.best_hu:
                _, pattern, kind = self.best_hu[actor]
                card_type = score.CARD_TYPES[pattern]
            else:
                card_type = int(actor in waiting)
                kind = FROM_DISCARD
            body += struct.pack('>Qiii', actor, kind, card_type, self.scores[actor])
        self.broadcast(out, response(END, body))

    def default_change(self, out, now, actors):
        for actor in actors:
            hand = self.hands[actor]
            counts = Counter(card >> 4 for card in hand)
            suit = max(SUITS, key=counts.__getitem__)
            self.choices[actor] = tuple(card for card in hand if card >> 4 == suit)[:3]
        if len(self.choices) == len(self.players):
            self.exchange(out, now)

    def default_lack(self, out, now, actors):
        for actor in actors:
            counts = Counter(card >> 4 for card in self.hands[actor])
            self.lacks[actor] = min(SUITS, key=counts.__getitem__)
        if len(self.lacks) == len(self.players):
            self.begin_turn(out, now)

    def default_discard(self, out, now):
        hand = self.hands[self.current]
        lack = self.lacks[self.current]
        fallback = self.drawn or hand[-1]
        card = fallback if fallback >> 4 == lack else next((tile for tile in hand if tile >> 4 == lack), fallback)
        self.discard(out, card, now)

    def auto_self(self, out, now):
        if (pattern := self.win_shape(self.current)) is not None:
            self.self_win(out, now, pattern)
        elif gangs := self.self_gangs():
            card = min(gangs)
            self.declare_self_gang(out, now, gangs[card], card)
        else:
            self.default_discard(out, now)

    def advance(self, now, *, defer_auto=False):
        out = {actor: [] for actor in self.players}
        previous = self.phase, self.turn
        if self.auto_at is not None and now >= self.wake_at and (not defer_auto or now >= self.deadline):
            self.auto_at = None
            self.run_auto(out, now)
            self.schedule_auto(now, previous)
            return out
        if self.deadline is None or now < self.deadline:
            return out
        if self.phase == 'prepare':
            for actor in self.players:
                if actor in self.ready:
                    self.broadcast(out, response(PREPARED, struct.pack('>Qi', actor, 0)))
            self.ready.clear()
            self.deadline = None
        elif self.phase == 'change':
            self.default_change(out, now, (actor for actor in self.players if actor not in self.choices))
        elif self.phase == 'lack':
            self.default_lack(out, now, (actor for actor in self.players if actor not in self.lacks))
        elif self.phase == 'play':
            self.default_discard(out, now)
        elif self.phase == 'auto_play':
            self.auto_self(out, now)
        elif self.phase in ('claim', 'rob_claim'):
            self.resolve_claims(out, now)
        elif self.phase == 'self_claim':
            self.resume_discard(out, now)
        self.schedule_auto(now, previous)
        return out
