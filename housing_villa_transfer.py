"""别业公开转让、定向转让和成交事务。"""
from copy import deepcopy
import struct

import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_directory as directory
import housing_villa_protocol as wire
from native_purchase_store import purchase_save_guard, transaction_lock


REQUESTS = frozenset((wire.TRANSFER_STATE, wire.TRANSFER_LIST,
                      wire.TRANSFER_BUY, wire.TRANSFER_CANCEL))
INTERVAL_INVALID = -7812548
PRICE_INVALID = -7812549
PRIVATE_BUYER = -7812550
TRANSFER_TO_SELF = -7812551


def _persist(store, state, changes=()):
    from native_purchase_store import (FamilySavePending, PurchaseError,
                                       commit_family_saves, purchase_save_guard)

    try:
        with purchase_save_guard:
            commit_family_saves(store.path.parent, changes, villa_state=state)
    except FamilySavePending:
        return 0
    except (OSError, PurchaseError):
        return auction.SAVE_FAILED
    return 0


def _list(mall, land, target, price, state, now):
    from native_purchase_store import MAX_MONEY

    store = mall.store
    key = str(land)
    if land not in catalog.local_lands():
        return auction.LAND_NOT_FOUND
    if not 1 <= price <= MAX_MONEY:
        return auction.BAD_MONEY
    current = state['transfers'].get(key)
    if current is not None:
        return 0 if current[:3] == [store.actor, price, target] else auction.NOT_OPEN
    lot = state['lots'].get(key)
    if lot is None or lot[0] != store.actor or not lot[4]:
        return auction.NO_LAND
    if target == mall.role['name']:
        return TRANSFER_TO_SELF
    terms = catalog.transfer_terms()
    last_sale = next((row[4] for row in reversed(state['sales']) if row[1] == store.actor), None)
    if last_sale is not None and now < last_sale+terms['iTransferInterval']*86400:
        return INTERVAL_INVALID
    basis = next((row[3] for row in reversed(state['sales']) if row[0] == land), lot[1])
    tax = max(terms['iTransferTaxMin']*10_000, price*terms['iTransferTaxRatio']//100)
    if (not basis*terms['iTransferPriceMinRate'] <= price*100 <= basis*terms['iTransferPriceMaxRate']
            or price <= tax):
        return PRICE_INVALID
    fee = terms['ullTransferFee']
    if store.state.wallets.get('bound_silver', 0) < fee:
        return auction.BAD_MONEY
    draft = deepcopy(store.state)
    draft.wallets['bound_silver'] -= fee
    state['transfers'][key] = [store.actor, price, target, now]
    return _persist(store, state, [(store, draft)])


def _cancel(store, land, state):
    key = str(land)
    if land not in catalog.local_lands():
        return auction.LAND_NOT_FOUND
    transfer = state['transfers'].get(key)
    if transfer is None or transfer[0] != store.actor:
        return auction.NO_LAND
    del state['transfers'][key]
    return _persist(store, state)


def _buy(mall, land, state, now):
    from native_purchase_store import (FamilySavePending, PurchaseError,
                                       PurchaseStore, commit_family_saves, purchase_save_guard)
    from housing_villa_placement import entities, recycle
    from role_appearance_store import store_path

    store = mall.store
    key = str(land)
    if land not in catalog.local_lands():
        return auction.LAND_NOT_FOUND, False
    transfer = state['transfers'].get(key)
    if transfer is None:
        lot = state['lots'].get(key)
        return (0, False) if lot is not None and lot[0] == store.actor and lot[4] else (auction.NOT_OPEN, False)
    seller, price, target, _ = transfer
    if seller == store.actor:
        return TRANSFER_TO_SELF, False
    if target and target != mall.role['name']:
        return PRIVATE_BUYER, False
    if any(entry[0] == store.actor and entry[4] for entry in state['lots'].values()):
        return auction.LAND_LIMIT, False
    if any(entry[0] == store.actor and not entry[4] for entry in state['lots'].values()):
        return auction.BID_LIMIT, False
    if store.state.wallets.get('silver', 0) < price:
        return auction.BAD_MONEY, False

    try:
        with purchase_save_guard:
            seller_store = PurchaseStore(store_path(store.path.parent, seller), seller, store.policies,
                                         wall_clock=store.wall_clock, mono_clock=store.mono_clock)
            if seller_store.persisted_sha256 is None:
                raise PurchaseError('别业转让卖家存档缺失')
            changes = [(store, deepcopy(store.state)), (seller_store, deepcopy(seller_store.state))]
            for participant, draft in changes:
                recycle(participant, draft, entities(draft.villa_furniture))
                draft.villa_furniture = {}
            changes[0][1].wallets['silver'] -= price
            from housing_villa_union_state import detach, membership
            from housing_villa_union_mail import stage as stage_union_mail
            buyer_group = membership(state, store.actor)
            if buyer_group is not None:
                remaining = detach(state, store.actor, formal=False)
                stage_union_mail(state, buyer_group['members'], store.actor, mall.role['name'],
                                 now, dissolved=not remaining)
            seller_group = membership(state, seller, formal=True)
            if seller_group is not None:
                from native_role_store import load_roles

                try:
                    roles = load_roles(store.path.parent / 'offline_roles.json')
                except ValueError as error:
                    raise PurchaseError('别业转让卖家身份存档无效') from error
                seller_role = next((role for role in roles or () if role['actor_id'] == seller), None)
                if seller_role is None:
                    raise PurchaseError('别业转让卖家身份缺失')
                remaining = detach(state, seller, formal=True)
                stage_union_mail(state, seller_group['members'], seller, seller_role['name'],
                                 now, dissolved=not remaining, kind=1)
            state['lots'][key][0] = store.actor
            del state['transfers'][key]
            state['sales'].append([land, seller, store.actor, price, now])
            terms = catalog.transfer_terms()
            tax = max(terms['iTransferTaxMin']*10_000, price*terms['iTransferTaxRatio']//100)
            mail = auction.MAIL_PREFIX + len(state['refunds']) + 1
            state['refunds'][str(mail)] = [seller, price-tax, now, 0, False, 'transfer_sale']
            commit_family_saves(store.path.parent, changes, villa_state=state)
    except FamilySavePending:
        return 0, True
    except (OSError, PurchaseError):
        return auction.SAVE_FAILED, False
    return 0, True


def handle(housing, mid, packet):
    store = housing.store
    try:
        if mid == wire.TRANSFER_STATE:
            _, biz = wire.decode_transfer_state(store.actor, packet)
        elif mid == wire.TRANSFER_LIST:
            land, target, price = wire.decode_transfer_listing(store.actor, packet)
        else:
            land = wire.decode_transfer_land(mid, store.actor, packet)
    except (ValueError, struct.error):
        return []

    with transaction_lock(store), purchase_save_guard:
        previous_items = store.state.items
        now = int(store.wall_clock())
        state = auction.world_state(store)
        if mid == wire.TRANSFER_STATE:
            rows = []
            if state is not None:
                for key, lot in state['lots'].items():
                    if lot[0] == store.actor and lot[4]:
                        rows.append(directory.land_row(state, int(key), now, store.actor))
            return [wire.transfer_state_reply(biz, rows)]
        if state is None:
            result = auction.NOT_OPEN
            purchased = False
        elif mid == wire.TRANSFER_LIST:
            result = _list(housing.mall, land, target, price, state, now)
            purchased = False
        elif mid == wire.TRANSFER_CANCEL:
            result = _cancel(store, land, state)
            purchased = False
        else:
            result, purchased = _buy(housing.mall, land, state, now)
        reply_mid = {wire.TRANSFER_LIST: wire.TRANSFER_LIST_REPLY,
                     wire.TRANSFER_BUY: wire.TRANSFER_BUY_REPLY,
                     wire.TRANSFER_CANCEL: wire.TRANSFER_CANCEL_REPLY}[mid]
        packets = [wire.transfer_result(reply_mid, land, result)]
        if (mid == wire.TRANSFER_BUY and purchased) or (mid == wire.TRANSFER_LIST and result == 0):
            packets.append(housing.mall.money())
        if store.state.items != previous_items:
            housing.mall._restore()
            packets.extend(housing.mall.snapshot_packets())
        return packets
