"""State shared by the local legacy-estate auction, wallets and refund mail."""

from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import struct

import housing_land_directory as directory
from skill_protocol import response


WORLD_FILE = 'offline_legacy_land_auction.json'
MAX_WORLD_BYTES = 2 * 1024 * 1024
SOURCE = Path(__file__).with_name('static') / 'mall/legacy_land_auction_terms_original_20261121.json'
SOURCE_HASH = '4e08d157b6bdacce1152deb0495f8609e4be9dc92852ba5abf3bb54d8672d864'
WAITING, OPEN, OWNED = range(3)
WINDOW_EXTENSION = 300
MAX_EXTENSION = 6 * 3600
MAX_TIME = 2**31 - 1
MAIL_PREFIX = 0x7f << 48
SILVER = 0
BAD_LAND = -190004
SAVE_FAILED = -190005
UNAVAILABLE = -190020
NOT_OPEN = -190022
BAD_WALLET = -190024
BID_LIMIT = -190025
BAD_PRICE = -190026
LEVEL_LOW = -190027
ALREADY_LEADS = -190028
_OWNED = struct.Struct('>QQBQiiiQ')
_BID = struct.Struct('>QBqQQ')


@cache
def terms():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_HASH:
        raise ValueError('旧地皮竞拍原规则发生变化')
    data = json.loads(raw)
    earliest = min(delay for _, _, delay, _ in data['ground'])
    lots = {parcel: (price, delay - earliest, duration) for parcel, price, delay, duration in data['ground']}
    cycle = max(delay + duration for _, delay, duration in lots.values())
    return lots, cycle, data['min_level'], data['max_land'], data['increments']


def _read(root):
    from native_inventory_store import no_duplicate_keys
    from native_purchase_store import PurchaseError, _recover_family_save

    _recover_family_save(root)
    try:
        with (root / WORLD_FILE).open('rb') as stream:
            raw = stream.read(MAX_WORLD_BYTES + 1)
    except FileNotFoundError:
        return None
    if len(raw) > MAX_WORLD_BYTES:
        raise PurchaseError('旧地皮竞拍存档超出容量')
    state = json.loads(raw, object_pairs_hook=no_duplicate_keys)
    if type(state) is dict and state.keys() == {'epoch', 'lots', 'refunds'}:
        state['houses'] = {}
    _validate(state)
    return state


def _validate(state):
    from housing_deed_placement import validate_world_houses
    from housing_legacy_furnishings import validate_saved
    from housing_legacy_permissions import validate_saved as validate_sharing
    from native_purchase_store import MAX_MONEY, PurchaseError, integer

    if type(state) is not dict or state.keys() - {'furnishings', 'sharing'} != {'epoch', 'lots', 'refunds', 'houses'}:
        raise PurchaseError('旧地皮竞拍存档结构无效')
    epoch = integer(state['epoch'], 1, MAX_TIME, '旧竞拍开盘时间')
    if type(state['lots']) is not dict or type(state['refunds']) is not dict:
        raise PurchaseError('旧地皮成交记录无效')
    schedule = terms()[0]
    for key, entry in state['lots'].items():
        parcel = int(key)
        if str(parcel) != key or parcel not in schedule or type(entry) is not list or len(entry) != 5:
            raise PurchaseError('旧地皮出价记录无效')
        actor, price, begin, end, won = entry
        minimum, _, duration = schedule[parcel]
        integer(actor, 1, 2**64 - 1, '旧地皮竞价人')
        integer(price, minimum, MAX_MONEY, '旧地皮成交价')
        integer(begin, epoch, MAX_TIME, '旧地皮开盘时间')
        integer(end, begin + duration, min(MAX_TIME, begin + duration + MAX_EXTENSION), '旧地皮结束时间')
        if type(won) is not bool:
            raise PurchaseError('旧地皮成交状态无效')
    for key, record in state['refunds'].items():
        if type(record) is not list or len(record) != 5:
            raise PurchaseError('旧地皮退款记录无效')
        mail_id = int(key)
        integer(mail_id, MAIL_PREFIX + 1, MAIL_PREFIX + len(state['refunds']), '旧地皮退款邮件')
        if str(mail_id) != key:
            raise PurchaseError('旧地皮退款邮件编号无效')
        owner, amount, sent, read, claimed = record
        integer(owner, 1, 2**64 - 1, '旧地皮退款收件人')
        integer(amount, 1, MAX_MONEY, '旧地皮退款金额')
        integer(sent, epoch, MAX_TIME, '旧地皮退款时间')
        if read:
            integer(read, sent, MAX_TIME, '旧地皮退款读取时间')
        if type(claimed) is not bool or claimed and not read:
            raise PurchaseError('旧地皮退款状态无效')
    validate_world_houses(state)
    if 'furnishings' in state:
        validate_saved(state['furnishings'], state)
    if 'sharing' in state:
        validate_sharing(state['sharing'], state)


def encode_world(state):
    from native_purchase_store import PurchaseError

    _validate(state)
    data = json.dumps(state, separators=(',', ':')).encode('utf-8')
    if len(data) > MAX_WORLD_BYTES:
        raise PurchaseError('旧地皮竞拍存档超出容量')
    return data


def world_state(store, *, open_today=False):
    from native_purchase_store import (
        _replace_purchase_bytes, commit_family_saves, purchase_save_guard, transaction_lock,
    )

    root = store.path.parent
    now = int(store.wall_clock())
    with transaction_lock(store), purchase_save_guard:
        state = _read(root)
        due = []
        if state is None:
            if not open_today:
                return None
            state = dict(epoch=now, lots={}, refunds={}, houses={})
            _replace_purchase_bytes(root / WORLD_FILE, encode_world(state))
        else:
            due = [entry for entry in state['lots'].values() if not entry[4] and entry[3] <= now]
            if due:
                for entry in due:
                    entry[4] = True
        from achievement_catalog import event_requirements, referenced_requirement_ids
        from achievement_events import record
        proposed = deepcopy(store.state)
        counters = proposed.achievements.get('counters', {})
        requirement_ids = referenced_requirement_ids()
        if any(state['lots'][parcel][0] == store.actor for parcel in state['houses']):
            for row in event_requirements().get(206, ()):
                key = str(row['dwAchvReqId'])
                if (row['dwAchvReqId'] in requirement_ids and row['iAchvReqParam1'] == 0
                        and not counters.get(key, 0)):
                    record(proposed, 206, requirement_ids={row['dwAchvReqId']})
        requirement_by_size = {
            row['iAchvReqParam1']: row['dwAchvReqId']
            for row in event_requirements().get(409, ())
            if row['dwAchvReqId'] in requirement_ids
        }
        owned_sizes = {
            directory.parcels()[int(parcel)][2]
            for parcel, entry in state['lots'].items()
            if entry[0] == store.actor and entry[4]
        }
        for size in owned_sizes:
            requirement_id = requirement_by_size.get(size)
            if requirement_id is not None and counters.get(str(requirement_id), 0) == 0:
                record(proposed, 409, (size,))
        if state.get('furnishings'):
            from housing_legacy_furnishings import original_templates
            templates = original_templates()
            furniture_threshold_counts = {
                row['iAchvReqParam1']: 0
                for row in event_requirements().get(207, ())
                if row['dwAchvReqId'] in requirement_ids
            }
            used_kinds = {
                templates[tid]['kind']
                for parcel, furnishings in state['furnishings'].items()
                if state['lots'][parcel][0] == store.actor and state['lots'][parcel][4]
                for tid, _, _ in furnishings.values()
            }
            for parcel, furnishings in state['furnishings'].items():
                if state['lots'][parcel][0] != store.actor or not state['lots'][parcel][4]:
                    continue
                for tid, _, _ in furnishings.values():
                    fengshui = templates[tid]['deterministic_legacy_item_feng_shui']
                    for threshold in furniture_threshold_counts:
                        furniture_threshold_counts[threshold] += fengshui > threshold
            for row in event_requirements().get(226, ()):
                if (row['dwAchvReqId'] in requirement_ids and row['iAchvReqParam1'] in used_kinds
                        and not counters.get(str(row['dwAchvReqId']), 0)):
                    record(proposed, 226, (row['iAchvReqParam1'],))
            from housing_sumeru_placement import _decode_layout, fengshui_count
            sumeru_placed = tuple(_decode_layout(proposed.sumeru_furniture).values())
            for row in event_requirements().get(207, ()):
                if row['dwAchvReqId'] not in requirement_ids:
                    continue
                key = str(row['dwAchvReqId'])
                current = proposed.achievements.get('counters', {}).get(key, 0)
                threshold = row['iAchvReqParam1']
                recovered = furniture_threshold_counts[threshold] + fengshui_count(sumeru_placed, threshold)
                if recovered > current:
                    record(proposed, 207, (row['iAchvReqParam1'],),
                           amount=recovered - current, requirement_ids={row['dwAchvReqId']})
        if proposed != store.state:
            commit_family_saves(root, [(store, proposed)], estate_state=state)
        elif state['lots'] and due:
            _replace_purchase_bytes(root / WORLD_FILE, encode_world(state))
        return state


def nearby(world):
    from native_world_npcs import npc_actor_id

    resource = directory.original()
    point = resource['points'].get(str(world.map_id))
    if point is None:
        return False
    npc = world.interaction_point(npc_actor_id(world.map_id, point['instance_id']))
    return npc is not None and npc['template_id'] == resource['npc']['id']


def view(state, parcel, now):
    """Current native status, opening timestamp and any paid bid or title."""
    if state is None:
        return WAITING, 0, None
    entry = state['lots'].get(str(parcel))
    if entry is not None:
        return (OWNED if entry[4] else OPEN), entry[2], entry
    lots, cycle, *_ = terms()
    if parcel not in lots:
        return WAITING, 0, None
    _, delay, duration = lots[parcel]
    begin = state['epoch'] + delay
    if begin <= now:
        begin += (now - begin) // cycle * cycle
        if now < begin + duration:
            return OPEN, begin, None
        begin += cycle
    return WAITING, begin, None


def bid_info(state, parcel, now):
    status, begin, entry = view(state, parcel, now)
    if entry is not None:
        return _BID.pack(parcel, status, entry[1], entry[0], entry[3])
    finish = begin + terms()[0][parcel][2] if status == OPEN else 0
    return _BID.pack(parcel, status, 0, 0, finish)


def account_bids(store, state, now):
    bids = [bid_info(state, int(key), now) for key, entry in (state['lots'].items() if state else ())
            if entry[0] == store.actor and not entry[4]]
    return struct.pack('>i', len(bids)) + b''.join(bids)


def owned_info(store):
    state = world_state(store)
    held = [_OWNED.pack(int(key), state['houses'][key][0] if key in state['houses'] else 0,
                        OWNED, entry[1], entry[3], 0, 0, 0)
            for key, entry in (state['lots'].items() if state else ()) if entry[0] == store.actor and entry[4]]
    return response(0x6C38, struct.pack('>i', len(held)) + b''.join(held))


def bid(mall, parcel, price, *, level):
    from native_purchase_store import FamilySavePending, PurchaseError, commit_family_saves, purchase_save_guard, transaction_lock

    store = mall.store
    now = int(store.wall_clock())
    with transaction_lock(store), purchase_save_guard:
        try:
            state = world_state(store)
            if state is None:
                return UNAVAILABLE
            lots, _, min_level, limit, increments = terms()
            if parcel not in directory.parcels():
                return BAD_LAND
            if level < min_level:
                return LEVEL_LOW
            status, begin, previous = view(state, parcel, now)
            if previous and previous[0] == store.actor and previous[1] == price:
                return 0
            if status != OPEN:
                return NOT_OPEN
            if previous and previous[0] == store.actor:
                return ALREADY_LEADS
            if sum(row[0] == store.actor for row in state['lots'].values()) >= limit:
                return BID_LIMIT
            minimum, _, duration = lots[parcel]
            if previous:
                increase = next(amount for lo, hi, amount in increments
                                if previous[1] >= lo and (not hi or previous[1] <= hi))
                minimum = previous[1] + increase
            if price < minimum:
                return BAD_PRICE
            if store.state.wallets.get('silver', 0) < price:
                return BAD_WALLET
            end = previous[3] if previous else begin + duration
            if previous and end - WINDOW_EXTENSION <= now:
                end = min(begin + duration + MAX_EXTENSION, end + WINDOW_EXTENSION)
            proposed = deepcopy(store.state)
            proposed.wallets['silver'] -= price
            if previous:
                mail_id = MAIL_PREFIX + len(state['refunds']) + 1
                state['refunds'][str(mail_id)] = [previous[0], previous[1], now, 0, False]
            state['lots'][str(parcel)] = [store.actor, price, begin, end, False]
            commit_family_saves(store.path.parent, [(store, proposed)], estate_state=state)
        except FamilySavePending:
            mall.emit('legacy_land_bid_journal_pending', actor=store.actor, land=parcel)
        except (OSError, PurchaseError) as error:
            mall.emit('legacy_land_bid_rejected', actor=store.actor, land=parcel, reason=str(error))
            return SAVE_FAILED
        return 0


def refund_rows(store):
    state = world_state(store)
    if state is None:
        return
    for key, (actor, amount, sent, read, claimed) in state['refunds'].items():
        if actor == store.actor:
            yield dict(id=int(key), sent=sent, read_at=read, claimed=claimed, expires=MAX_TIME,
                       sender='工部承议郎', title='地皮竞拍退款',
                       text='您的出价已被超越，请领取退还的银两。', attachments=(),
                       money_attachments=((SILVER, amount),), legacy_land_refund=True)


def update_refund(mailbox, row, now, *, claim):
    import family_drunk_mail_protocol as wire
    from native_purchase_store import (
        FamilySavePending, MAX_MONEY, PurchaseError, _replace_purchase_bytes,
        commit_family_saves, purchase_save_guard, transaction_lock,
    )

    store = mailbox.store
    with transaction_lock(store), purchase_save_guard:
        state = world_state(store)
        record = state['refunds'][str(row['id'])]
        actor, amount, sent, read, claimed = record
        if actor != store.actor:
            raise PurchaseError('退款邮件不属于当前角色')
        granted = claim and not claimed
        record[3] = read or max(now, sent)
        if granted:
            proposed = deepcopy(store.state)
            balance = proposed.wallets.get('silver', 0) + amount
            if balance > MAX_MONEY:
                raise PurchaseError('银两余额已满，竞拍退款仍在邮件中。')
            proposed.wallets['silver'] = balance
            record[4] = True
            try:
                commit_family_saves(store.path.parent, [(store, proposed)], estate_state=state)
            except FamilySavePending:
                mailbox.emit('legacy_land_refund_journal_pending', actor=store.actor, mail=row['id'])
        elif not read:
            _replace_purchase_bytes(store.path.parent / WORLD_FILE, encode_world(state))
    if claim:
        return [*([mailbox.mall.money()] if granted else []), wire.claim_result(row['id'])]
    return [wire.read_mail(store.actor, mailbox.role['name'], dict(row, read_at=record[3], claimed=record[4]))]
