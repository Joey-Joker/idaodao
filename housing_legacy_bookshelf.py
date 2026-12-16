"""Original old-house book and Song-money shelf definitions."""

from functools import cache
from hashlib import sha256
from copy import deepcopy
import json
from pathlib import Path
import struct

from native_items import NormalItem
from skill_protocol import request_body, response


SONG_SHOP = 4103
SONG_COST_TYPE = 21
SONG_MONEY_SLOT = 11
SONG_WALLET = 'native_money_11'
SOURCE = Path(__file__).with_name('static') / 'mall/legacy_house_bookshelf_original_20261121.json'
SOURCE_SHA256 = 'e383a2e7f190a04dc93de4bb623134190718b71807325c4b086ab91c305349ae'

TEMPLATE = 221006
COLLECT, USE = 2, 3
FIRST_READ, START_STUDY, ACCELERATE, CLAIM_STUDY = range(1, 5)
BOOKS, BOOKS_REPLY = 0x6C53, 0x6C54
ATTRIBUTES, ATTRIBUTES_REPLY = 0x6C67, 0x6C68
EXEC, EXEC_REPLY, QUERY, QUERY_REPLY = range(0x6C99, 0x6C9D)
MISSING_FURNITURE = -190232
OUTSIDE_SCENE = -190221
BOOK_NOT_FOUND = -190272
INVALID_BOOK = -190273
ALREADY_COLLECTED = -190275
INVALID_USAGE = -190278
BOOK_OCCUPIED = -190280
ALREADY_STUDYING = -190281
NOT_STUDYING = -190282
NO_REWARD = -190284
ALREADY_READ = -190285
MAX_STUDY_STAGE = -190286
GUEST_CANNOT_COLLECT = -190290
INSUFFICIENT_POINTS = -190116
XIUWEI_FULL = -120008
_EXEC_HEADER = struct.Struct('>Qiii')
_EXEC_REPLY_HEADER = struct.Struct('>iQiii')
_COLLECT_REQUEST = struct.Struct('>BHi')
_USE_REQUEST = struct.Struct('>ii448x')
_BOOK_ROW = struct.Struct('>iiiiQi')
_ACCESSORY_ROW = struct.Struct('>iQii')
_ATTR_FIELDS = ('fLiDao', 'fGenGu', 'fYuanQi', 'fShenFa', 'fDongCha', 'fRenJin')


@cache
def original():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('原书柜和宋钱书籍货架配置发生变化')
    return json.loads(raw)


@cache
def exchange_shelves():
    return {shelf: (int(book), price)
            for book, (shelf, price) in original()['original_shop']['shelf_and_amount_by_book'].items()}


@cache
def book_sets():
    groups = {}
    for key, book in original()['books'].items():
        if book['group']:
            groups.setdefault(book['group'], set()).add(int(key))
    return groups


def validate(saved):
    books = original()['books']
    if type(saved) is not dict or saved.keys() - {'studied', 'active_study', 'accelerations'} != {'collected', 'first_read'}:
        raise ValueError('旧家园书柜存档结构无效')
    for rows in (saved['collected'], saved['first_read']):
        if (type(rows) is not list or any(type(book) is not int or str(book) not in books for book in rows)
                or rows != sorted(set(rows))):
            raise ValueError('旧家园书柜记录无效')
    studied = saved.get('studied', {})
    if type(studied) is not dict or any(
            code not in books or type(value) is not int or not 1 <= value <= len(books[code]['study'])
            for code, value in studied.items()):
        raise ValueError('旧家园书籍研习进度无效')
    if 'active_study' in saved:
        active = saved['active_study']
        if (type(active) is not dict or active.keys() != {'book', 'shelf', 'owner', 'started', 'ready'}
                or any(type(value) is not int for value in active.values())
                or str(active['book']) not in books or active['shelf'] >> 48 != 0x6e
                or not 0 < active['owner'] < 2**64 or not 0 < active['started'] <= active['ready'] < 2**31):
            raise ValueError('旧家园研习计时存档无效')
        code = str(active['book'])
        stages = books[code]['study']
        stage = studied.get(code, 0)
        if stage >= len(stages) or active['ready'] - active['started'] > stages[stage][0]:
            raise ValueError('旧家园研习阶段存档无效')
    receipts = saved.get('accelerations', [])
    maximum = sum((seconds + 7199)//7200 for row in books.values() for seconds, _ in row['study'])
    if (type(receipts) is not list or len(receipts) > maximum
            or any(type(token) is not str or len(token) != 64 or any(c not in '0123456789abcdef' for c in token)
                   for token in receipts)
            or len(set(receipts)) != len(receipts)):
        raise ValueError('旧家园研习加速记录无效')


def _progress(state):
    return state.legacy_house.get('bookshelf', {'collected': [], 'first_read': []})


def collection_attributes(collected, studied=None):
    source = original()
    earned = set(collected)
    rewards = [source['books'][str(book)]['collect'] for book in collected]
    rewards.extend(source['groups'][str(group)] for group, members in book_sets().items() if members <= earned)
    for book, stage in (studied or {}).items():
        rewards.extend(reward for _, reward in source['books'][book]['study'][:stage])
    values = [0]*len(_ATTR_FIELDS)
    for reward in rewards:
        reference = source['rewards'][str(reward)]['iRewardRefId1']
        attributes = source['attributes'][reference]
        for i, name in enumerate(_ATTR_FIELDS):
            if name in attributes:
                values[i] += int(attributes[name])
    return values


def _study_started(active, progress):
    code = str(active['book'])
    stage = progress.get('studied', {}).get(code, 0)
    return active['ready'] - original()['books'][code]['study'][stage][0]


def _book_rows(available, progress, owner):
    active = progress.get('active_study')
    first_read = progress['first_read']
    studied = progress.get('studied', {})
    rows = []
    for book in available:
        current = active and active['book'] == book
        claimed = studied.get(str(book), 0)
        rows.append(_BOOK_ROW.pack(book, int(book in first_read), claimed + int(bool(current)),
                                   _study_started(active, progress) if current else 0,
                                   active['owner'] if current else owner, claimed))
    return struct.pack('>i', len(rows)) + b''.join(rows) + struct.pack('>i', active['book'] if active else 0)


def _books_reply(store):
    progress = _progress(store.state)
    available = set(progress['collected'])
    active = progress.get('active_study')
    if active:
        available.add(active['book'])
    return response(BOOKS_REPLY, bytes(4) + _book_rows(sorted(available), progress, store.actor) + bytes(4))


def _attributes_reply(progress):
    values = collection_attributes(progress['collected'], progress.get('studied'))
    return response(ATTRIBUTES_REPLY, struct.pack('>6f', *values) + bytes(171*4))


def _query_reply(rid, error=0, *, grade=0, available=(), progress=None, owner=0, occupants=()):
    header = struct.pack('>iQiiiii', error, rid, TEMPLATE, grade, 0, 0, len(occupants))
    accessories = b''.join(_ACCESSORY_ROW.pack(*row) for row in occupants)
    rows = _book_rows(available, progress or {'first_read': []}, owner)
    return response(QUERY_REPLY, header + accessories + struct.pack('>i', 1) + rows)


def _execute_reply(rid, kind, error=0, *, book=0, usage=0, grade=0, owner=False, size=0, group_done=False,
                   started=0, stage=0):
    body = _EXEC_REPLY_HEADER.pack(error, rid, TEMPLATE, kind, kind)
    if kind == COLLECT:
        body += struct.pack('>BiBiB', group_done, grade, owner, size, int(not error))
    else:
        body += struct.pack('>iiiBiBii', book, usage, grade, owner, size, int(not error), started, stage)
    return response(EXEC_REPLY, body)


def _find_bookshelf(world, rid):
    from housing_legacy_furnishings import furniture_rid

    if world is None:
        return None
    for parcel, furnished in world.get('furnishings', {}).items():
        house = world['houses'][parcel]
        if any(tid == TEMPLATE and furniture_rid(house[0], guid) == rid for tid, guid, _ in furnished.values()):
            return int(parcel), house[2], world['lots'][parcel][0]
    return None


def _shelf_occupants(session, store, rid, now):
    from native_role_store import load_roles
    from role_appearance_store import load_state

    rows = []
    roles = load_roles(store.path.parent / 'offline_roles.json')
    if roles is None:
        roles = session.roles.roles
    for role in roles:
        actor = role['actor_id']
        state = store.state if actor == store.actor else load_state(store.path.parent, role, policies=store.policies)
        if state is None:
            continue
        progress = _progress(state)
        active = progress.get('active_study')
        if active and active['shelf'] == rid and active['ready'] > now:
            stage = progress.get('studied', {}).get(str(active['book']), 0) + 1
            rows.append((active['book'], actor, _study_started(active, progress), stage))
    return rows


def _study(draft, progress, book, usage, rid, owner, now, token, occupants, item, level):
    from family_salary_rewards import xiuwei_max

    completed = progress.get('studied', {}).get(str(book), 0)
    active = progress.get('active_study')
    if usage == START_STUDY:
        if completed >= len(item['study']):
            return MAX_STUDY_STAGE
        if active:
            return ALREADY_STUDYING
        if any(row[0] == book for row in occupants):
            return BOOK_OCCUPIED
        ready = now + item['study'][completed][0]
        progress['active_study'] = dict(book=book, shelf=rid, owner=owner, started=now, ready=ready)
        return 0
    if active is None or active['book'] != book:
        return NOT_STUDYING
    if usage == ACCELERATE:
        if active['ready'] <= now or rid != active['shelf']:
            return NOT_STUDYING
        cost = original()['study_cost']['accelerate']
        if draft.wallets['bound_points'] < cost['dianquan']:
            return INSUFFICIENT_POINTS
        draft.wallets['bound_points'] -= cost['dianquan']
        active['ready'] = max(now, active['started'], active['ready']-cost['seconds'])
        progress.setdefault('accelerations', []).append(token)
        return 0
    if active['ready'] > now:
        return NO_REWARD
    reward_id = item['study'][completed][1]
    reward = original()['rewards'][str(reward_id)]
    if 'iAmount2' in reward:
        balance = draft.wallets.get('xiuwei', 0) + int(reward['iAmount2'])
        if balance > xiuwei_max(level):
            return XIUWEI_FULL
        draft.wallets['xiuwei'] = balance
    del progress['active_study']
    progress.setdefault('studied', {})[str(book)] = completed + 1
    return 0


def handle(session, mid, inner):
    from housing_land_auction import SAVE_FAILED, world_state
    from housing_land_directory import parcels
    from housing_legacy_permissions import FURNITURE, NO_PERMISSION, grant_token
    from housing_legacy_scene import public_map
    from native_purchase_store import PurchaseError, purchase_save_guard, transaction_lock
    from role_appearance_store import load_state

    mall = session.active[2]
    store = mall.store
    if int.from_bytes(inner[16:24], 'big') != store.actor:
        return []
    try:
        body = request_body(mid, inner)
    except ValueError:
        return []
    if mid == BOOKS:
        return [_books_reply(store)] if body == bytes(1) else []
    if mid == ATTRIBUTES:
        return [_attributes_reply(_progress(store.state))] if body == bytes(4) else []
    if mid == QUERY:
        if len(body) != 8:
            return None
        rid, = struct.unpack('>Q', body)
    else:
        if len(body) < _EXEC_HEADER.size:
            return None
        rid, template, function, kind = _EXEC_HEADER.unpack_from(body)
        if template != TEMPLATE:
            return None
        payload = body[_EXEC_HEADER.size:]
        if function == kind == COLLECT and len(payload) == _COLLECT_REQUEST.size:
            container, position, book = _COLLECT_REQUEST.unpack(payload)
            usage = 0
        elif function == kind == USE and len(payload) == _USE_REQUEST.size:
            book, usage = _USE_REQUEST.unpack(payload)
            if usage not in (FIRST_READ, START_STUDY, ACCELERATE, CLAIM_STUDY):
                return [_execute_reply(rid, kind, INVALID_USAGE, book=book, usage=usage)]
        else:
            return []

    def fail(error):
        if mid == QUERY:
            return [_query_reply(rid, error)]
        return [_execute_reply(rid, kind, error, book=book, usage=usage)]

    profile = None
    with transaction_lock(store), purchase_save_guard:
        try:
            world = world_state(store)
            target = _find_bookshelf(world, rid)
            if target is None:
                return None if mid == QUERY else fail(MISSING_FURNITURE)
            parcel, grade, owner = target
            ground, plane, size = parcels()[parcel]
            if plane or ground != public_map(session):
                return fail(OUTSIDE_SCENE)
            own_house = owner == store.actor
            if mid == EXEC and kind == COLLECT and not own_house:
                return fail(GUEST_CANNOT_COLLECT)
            if not own_house and grant_token(world, parcel, FURNITURE, store.actor) is None:
                return fail(NO_PERMISSION)
            progress = _progress(store.state)
            if own_house:
                available = progress['collected']
            else:
                host = load_state(store.path.parent, {'actor_id': owner}, policies=store.policies)
                available = _progress(host)['collected'] if host is not None else ()
            now = int(store.wall_clock())
            occupants = _shelf_occupants(session, store, rid, now)
            if mid == QUERY:
                return [_query_reply(rid, grade=grade, available=available, progress=progress, owner=owner,
                                     occupants=occupants)]
            catalog = original()
            if str(book) not in catalog['books']:
                return fail(INVALID_BOOK)
            draft = deepcopy(store.state)
            new_progress = draft.legacy_house.setdefault('bookshelf', {'collected': [], 'first_read': []})
            item = catalog['books'][str(book)]
            if kind == COLLECT:
                if book in available:
                    return fail(ALREADY_COLLECTED)
                carried = next((row for row in draft.items if row.container == container and row.position == position), None)
                if (container != 2 or type(carried) is not NormalItem or carried.template_id != book or carried.count != 1
                        or carried.subtype != 0):
                    return fail(INVALID_BOOK)
                draft.items.remove(carried)
                new_progress['collected'] = sorted([*available, book])
                available = new_progress['collected']
                group_done = bool(item['group'] and book_sets()[item['group']] <= set(new_progress['collected']))
                replies = [_execute_reply(rid, kind, grade=grade, owner=True, size=size, group_done=group_done),
                           *mall.snapshot_packets(draft)]
            elif usage == FIRST_READ:
                if book not in available:
                    return fail(BOOK_NOT_FOUND)
                if book in progress['first_read']:
                    return fail(ALREADY_READ)
                from family_salary_rewards import xiuwei_max
                from jingmai_protocol import build_xiuwei_sync

                reward = int(catalog['rewards'][str(item['first_read'])]['iAmount2'])
                balance = draft.wallets.get('xiuwei', 0) + reward
                if balance > xiuwei_max(mall.role['level']):
                    return fail(XIUWEI_FULL)
                draft.wallets['xiuwei'] = balance
                new_progress['first_read'] = sorted([*progress['first_read'], book])
                replies = [_execute_reply(rid, kind, book=book, usage=usage, grade=grade, owner=own_house, size=size),
                           build_xiuwei_sync(balance)]
            else:
                if book not in available:
                    return fail(BOOK_NOT_FOUND)
                token = sha256(mall.nonce.encode() + inner).hexdigest()
                if usage == ACCELERATE and token in progress.get('accelerations', ()):
                    return [_execute_reply(rid, kind, book=book, usage=usage, grade=grade, owner=own_house, size=size),
                            mall.money(), _books_reply(store),
                            _query_reply(rid, grade=grade, available=available, progress=progress, owner=owner,
                                         occupants=occupants)]
                error = _study(draft, new_progress, book, usage, rid, owner, now, token, occupants, item,
                               mall.role['level'])
                if error:
                    return fail(error)
                active = new_progress.get('active_study')
                stage = new_progress.get('studied', {}).get(str(book), 0)
                started = _study_started(active, new_progress) if active else 0
                replies = [_execute_reply(rid, kind, book=book, usage=usage, grade=grade, owner=own_house, size=size,
                                          started=started, stage=stage + int(bool(active)))]
                if usage == CLAIM_STUDY and draft.wallets.get('xiuwei') != store.state.wallets.get('xiuwei'):
                    from jingmai_protocol import build_xiuwei_sync

                    replies.append(build_xiuwei_sync(draft.wallets['xiuwei']))

            if kind == COLLECT or usage == CLAIM_STUDY:
                from progression_state import clamped_powers

                profile = session.compose_live_profile(draft)
                draft.powers = clamped_powers(draft.powers, profile)
                replies.append(_attributes_reply(new_progress))

            store.assert_current_save()
            store._commit(draft)
        except (OSError, PurchaseError) as error:
            mall.emit('legacy_bookshelf_save_failed', actor=store.actor, furniture=rid, reason=str(error))
            return fail(SAVE_FAILED)

        mall._restore()
        if profile is not None:
            session.active[1].profile = profile
            replies.extend(session.sync_shenbing_profile(profile))
        if usage == ACCELERATE:
            replies.append(mall.money())
        if usage in (START_STUDY, ACCELERATE, CLAIM_STUDY):
            occupants = [row for row in occupants if row[1] != store.actor]
            if active and active['ready'] > now:
                occupants.append((active['book'], store.actor, started, stage+1))
        replies.extend((_books_reply(store), _query_reply(rid, grade=grade, available=available,
                                                          progress=new_progress, owner=owner, occupants=occupants)))
        return replies
