"""Native 花赠送 with a single journal for both character saves."""

from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import struct

from actor_activity_state import day_start
from native_purchase_store import (FamilySavePending, Offer, PurchaseError, PurchaseStore,
                                   commit_family_saves, purchase_save_guard)
from native_role_store import load_roles
from native_system_chat import build_system_chat
from role_appearance_store import store_path
from skill_protocol import request_body, response
from weekly_calendar_state import week_start


SEND, SENT, QUERY, INFO = 0x69DD, 0x69DE, 0x69DF, 0x69E0
RANK, RANK_RESULT, SELF_RANK, SELF_RANK_RESULT = 0x69E1, 0x69E2, 0x69E3, 0x69E4
REQUESTS = frozenset((SEND, QUERY, RANK, SELF_RANK))
RECEIVED_EFFECT = 2500914
MAX_SCORE = 2**31 - 1
MAX_RECEIPTS = 4096
MAX_RANK_ROWS = 100
RANK_STAT = {
    0x3D: ('sent', 1), 0x3E: ('sent', 3), 0x4D: ('sent', 0),
    0x3F: ('received', 1), 0x40: ('received', 3), 0x4E: ('received', 0),
}
SOURCE = Path(__file__).resolve().parent / 'static/mall/cold_firework_original_flower_table_20261119.json'


@cache
def rules():
    rows = json.loads(SOURCE.read_bytes())['rows'][:2]
    if [(row['iId'], row['iItemId']) for row in rows] != [(1, 40103050), (2, 40103033)]:
        raise ValueError('献花原表与道具不符')
    return {row['iItemId']: row for row in rows}


def validate(state, actor):
    from social_state import _hex, _id_key, _integer

    if state == {}:
        return
    required = {'sent', 'received', 'affinity', 'tongxin', 'receipts', 'rewards', 'notice_until'}
    if type(state) is not dict or state.keys() not in (required, required | {'received_gifts'}):
        raise ValueError('无效献花存档')
    for direction in ('sent', 'received'):
        row = state[direction]
        if type(row) is not list or len(row) != 5:
            raise ValueError('无效献花人气统计')
        for amount in row:
            _integer(amount, 0, MAX_SCORE, 'flowers.stat')
        if not 0 <= row[3] <= row[1] <= row[0]:
            raise ValueError('献花人气统计超出总数')
    for key, label in (('affinity', '好感度'), ('tongxin', '同心经验')):
        records = state[key]
        if type(records) is not dict:
            raise ValueError(f'无效献花{label}')
        for target, amount in records.items():
            _id_key(target, f'flowers.{key}.id')
            _integer(amount, 1, MAX_SCORE, f'flowers.{key}.value')
            if key == 'affinity' and int(target, 16) == actor:
                raise ValueError('献花好感度目标须为不同角色')
    receipts = state['receipts']
    if type(receipts) is not list or len(receipts) > MAX_RECEIPTS or any(type(key) is not str for key in receipts):
        raise ValueError('无效献花回执')
    if len(receipts) != len(set(receipts)):
        raise ValueError('献花回执重复')
    for key in receipts:
        _hex(key, 64, 'flowers.receipt')
    if 'received_gifts' in state:
        _integer(state['received_gifts'], 0, MAX_SCORE, 'flowers.received_gifts')
    _integer(state['rewards'], 0, MAX_SCORE, 'flowers.rewards')
    _integer(state['notice_until'], 0, 2**32 - 1, 'flowers.notice_until')


def _stats(row, now, amount=0):
    total, weekly, week, daily, day = row
    today, this_week = day_start(now), week_start(now)
    return [_add_score(total, amount), (weekly if week == this_week else 0) + amount, this_week,
            (daily if day == today else 0) + amount, today]


def rank_score(flowers, kind, now):
    direction, stat = RANK_STAT[kind]
    return _stats(flowers.get(direction, [0] * 5), now)[stat]


def _add_score(previous, amount):
    score = previous + amount
    if score > MAX_SCORE:
        raise PurchaseError('献花累计数已达上限。')
    return score


def _result(mode, target, error=0):
    return response(SENT, struct.pack('>BiQ', mode, error, target))


def record_delivery(draft, destination, actor, target, now, *, gift_counts, popularity, affinity, tongxin_exp):
    left, right = draft.social['tongxin'], destination.social['tongxin']
    shared_tongxin = (left is not None and right is not None
                      and (left['partner'], right['partner'], left['id']) == (target, actor, right['id']))
    if shared_tongxin:
        from achievement_events import record_tongxin_gift
        for item, quantity in gift_counts.items():
            record_tongxin_gift(draft, item, quantity)
    for side, other, direction in ((draft, target, 'sent'), (destination, actor, 'received')):
        flow = side.social['flowers']
        if not flow:
            flow.update(sent=[0] * 5, received=[0] * 5, affinity={}, tongxin={}, receipts=[],
                        rewards=0, notice_until=0)
        if direction == 'received':
            progress = side.achievements.get('counters', {}).get('364', 0)
            flow['received_gifts'] = max(flow.get('received_gifts', 0), progress)
        flow[direction] = _stats(flow[direction], now, popularity)
        key = f'{other:016x}'
        flow['affinity'][key] = _add_score(flow['affinity'].get(key, 0), affinity)
        friends = side.social['personal_friends']
        if key in friends:
            friends[key] = _add_score(friends[key], affinity)
        if shared_tongxin:
            relation = f"{left['id']:016x}"
            flow['tongxin'][relation] = _add_score(flow['tongxin'].get(relation, 0), tongxin_exp)


class FlowerGifts:
    def __init__(self, coordinator, mall):
        self.c = coordinator
        self.mall = mall
        self.store = mall.store
        self.reward_count = self.store.state.social['flowers'].get('rewards', 0)

    def sync_inventory(self):
        with purchase_save_guard:
            count = self.store.state.social['flowers'].get('rewards', 0)
            if count == self.reward_count:
                return []
            self.mall._restore()
            self.reward_count = count
            return self.mall.snapshot_packets()

    def handle(self, mid, inner):
        actor = int.from_bytes(inner[16:24], 'big')
        if actor != self.store.actor:
            return []
        try:
            body = request_body(mid, inner)
        except ValueError:
            return []
        now = int(self.store.wall_clock())
        if mid in (RANK, SELF_RANK):
            return self.rank(mid, body, now)
        if mid == QUERY:
            if body != bytes(1):
                return []
            record = self.store.state.social['flowers']
            sent, received = (_stats(record.get(key, [0] * 5), now) for key in ('sent', 'received'))
            return [response(INFO, struct.pack('>11i', 0, *sent, *received))]
        if len(body) < 13:
            return []
        mode, target, size = struct.unpack_from('>BQi', body)
        if mode not in (0, 1) or not 1 <= size <= 5 or len(body) != 13 + size * 8:
            return []
        fields = struct.unpack_from(f'>{2 * size}I', body, 13)
        amounts = dict(zip(fields[:size], fields[size:], strict=True))
        try:
            if len(amounts) != size or not all(amounts.values()) or not amounts.keys() <= rules().keys():
                raise PurchaseError('献花数量或道具无效。')
            if not self.c.scene_ready or not target or target == self.store.actor:
                raise PurchaseError('请选择其他角色后献花。')
            return self.send(mode, target, amounts, inner, now)
        except PurchaseError as error:
            message = str(error)
        except OSError as error:
            self.c.social.emit('flower_save_failed', actor=self.store.actor, reason=str(error))
            message = '献花暂时无法保存。'
        return [_result(mode, target, -120008), build_system_chat(message, server_time=now)]

    def rank(self, mid, body, now):
        from native_ranking_catalog import catalog
        from native_social import _read

        listing = mid == RANK
        if len(body) != (24 if listing else 8):
            return []
        kind, edition = struct.unpack_from('>II', body)
        if kind not in RANK_STAT or edition not in (0, 1, 2):
            return []
        if listing:
            start, size, callback = struct.unpack_from('>IIQ', body, 8)
            if not start or not 1 <= size <= MAX_RANK_ROWS:
                return []
        root = self.store.path.parent
        with self.c.social.lock, purchase_save_guard:
            if edition == 2:
                build = self.c.ranking.settled(kind, now)
                ranks = ([] if build is None else
                         [(row[0], row[1]) for row in build['boards'][str(kind)]])
            else:
                roles = load_roles(root / 'offline_roles.json') or ()
                ranks = []
                for role in roles:
                    actor = role['actor_id']
                    state = _read(root, actor)['flowers']
                    score = rank_score(state, kind, now)
                    if score:
                        ranks.append((actor, score))
                ranks = sorted(ranks, key=lambda row: (-row[1], row[0]))[:int(catalog()[kind]['iMaxCount'])]
        if listing:
            page = ranks[start - 1:start - 1 + size]
            header = struct.pack('>iIiIIII', 0, kind, now, edition, len(ranks), start, len(page))
            # stActor_info is RID and previous rank; the flower union adds one i32 score.
            rows = b''.join(struct.pack('>QHi', actor, 0, score) for actor, score in page)
            return [response(RANK_RESULT, header + rows + struct.pack('>iQ', now, callback))]
        rank, score = next(((index, score) for index, (actor, score) in enumerate(ranks, 1)
                            if actor == self.store.actor), (0, 0))
        return [response(SELF_RANK_RESULT, struct.pack('>IIiHQHi', kind, edition, 0, rank,
                                                       self.store.actor, 0, score))]

    def send(self, mode, target, amounts, inner, now):
        store = self.store
        root = store.path.parent
        token = sha256(self.mall.nonce.encode() + inner).hexdigest()
        with self.c.social.lock, purchase_save_guard:
            store.assert_current_save()
            record = store.state.social['flowers']
            if token in record.get('receipts', ()):
                return [_result(mode, target), *self.mall.snapshot_packets()]
            if len(record.get('receipts', ())) >= MAX_RECEIPTS:
                raise PurchaseError('献花记录已满。')
            receiver = next((role for role in (load_roles(root / 'offline_roles.json') or ())
                             if role['actor_id'] == target), None)
            path = store_path(root, target)
            if receiver is None or not path.is_file():
                raise PurchaseError('收花人没有可用的角色存档。')
            items = [(rules()[tid], quantity) for tid, quantity in amounts.items()]
            if any(self.c.role['level'] < row['iSenderLevelMin'] or receiver['level'] < row['iReceiverLevelMin']
                   for row, _ in items):
                raise PurchaseError('献花需要角色达到61级。')
            peer = PurchaseStore(path, target, store.policies, wall_clock=store.wall_clock, mono_clock=store.mono_clock)
            draft, destination = deepcopy(store.state), deepcopy(peer.state)
            popularity = sum(row['iValue'] * quantity for row, quantity in items)
            affinity = sum(row['iFriendValue'] * quantity for row, quantity in items)
            tongxin_exp = sum(row['iTongXinExp'] * quantity for row, quantity in items)
            for tid, quantity in amounts.items():
                if sum(item.count for item in store._exchange_candidates(draft, tid)) < quantity:
                    raise PurchaseError('背包内的鲜花不足。')
                store._consume_exchange_items(draft, tid, quantity)
            from achievement_events import record
            record(draft, 75)
            record(destination, 76)
            now = int(store.wall_clock())
            self.c.advance_ranking(now=now)
            record_delivery(draft, destination, store.actor, target, now, gift_counts=amounts, popularity=popularity,
                            affinity=affinity, tongxin_exp=tongxin_exp)
            for row, quantity in items:
                for tid, count in zip(row['iRewardItemIdArray'], row['iItemCountArray'], strict=True):
                    peer._deliver(destination, Offer(f'flower.{tid}', tid, count, 'points', 0, 1), quantity)
                    flow = destination.social['flowers']
                    flow['rewards'] = _add_score(flow['rewards'], count * quantity)
                if row['iBuffId'] == RECEIVED_EFFECT:
                    destination.social['flowers']['notice_until'] = now + row['iBuffSec']
            draft.social['flowers']['receipts'].append(token)
            packets = self.mall.snapshot_packets(draft)
            try:
                commit_family_saves(root, [(store, draft), (peer, destination)])
            except FamilySavePending:
                # The journal is durable and both live stores already see the committed transfer.
                self.c.social.emit('flower_save_recovery_pending', actor=store.actor, target=target)
            self.mall._restore()
            return [_result(mode, target), *packets]
