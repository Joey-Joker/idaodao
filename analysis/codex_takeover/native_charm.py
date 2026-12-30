"""原魅力面板领奖与置顶；奖励和标记使用背包同一事务。"""
from copy import deepcopy
import time

import charm_protocol as wire
import charm_snapshots
import charm_shop
import charm_images
import rare_collection_protocol
from rare_collection_state import collected
import rare_merchant_protocol
import rare_exchange_protocol
from charm_catalog import ACHIEVEMENT_TYPES, catalog, level, values
from charm_state import ensure
from native_purchase_store import Offer, PurchaseError, transaction_lock

REJECTED = -120008


class Charm:
    def __init__(self, coordinator, emit):
        self.c, self.emit = coordinator, emit
        self.last_info = None
        self.last_snapshots = None
        self.last_plot = None
        self.last_collection = None
        self.last_state = None
        self.last_exchange = None
        self.next_sync = 0

    def sync(self, *, force=False):
        if not self.c.scene_ready or not self.c.cultivation._condition_state_sent:
            return []
        now = time.monotonic()
        if not force and now < self.next_sync:
            return []
        self.next_sync = now + 1
        state = self.c.active[2].store.state
        if not force and self.last_state is state:
            return []
        packet = wire.info(state)
        self.last_state = state
        changed = force or self.last_info != packet
        self.last_info = packet
        snapshots = charm_snapshots.initial(state)
        changed_snapshots = force or self.last_snapshots != snapshots
        self.last_snapshots = snapshots
        plot = charm_shop.plot_update(state)
        changed_plot = force or self.last_plot != plot
        self.last_plot = plot
        collection = rare_collection_protocol.sync(collected(state), state.rare_cond_rewards)
        changed_collection = force or self.last_collection != collection
        self.last_collection = collection
        from rare_exchange_state import view
        from native_rare_bag import snapshot
        exchange = view(state.rare_exchange,int(self.c.active[2].store.wall_clock()))
        exchange_packets = []
        if force or self.last_exchange != exchange:
            if self.last_exchange is not None:
                old = self.last_exchange['received'] if self.last_exchange['week']==exchange['week'] else []
                added = [row for row in exchange['received'] if row not in old]
                if added:
                    exchange_packets.extend(snapshot(state))
                    exchange_packets.extend(rare_exchange_protocol.received(*row) for row in added)
            exchange_packets.append(rare_merchant_protocol.info(state,int(self.c.active[2].store.wall_clock())))
            self.last_exchange = exchange
        return [*([packet] if changed else []), *([snapshots] if changed_snapshots else []),
                *([plot] if changed_plot else []), *(collection if changed_collection else []),*exchange_packets]

    def handle(self, mid, inner):
        if mid == 0x536c:
            from native_rare_peer import handle
            return handle(self,inner)
        if mid in rare_exchange_protocol.REQUESTS:
            from native_rare_exchange import handle
            return handle(self,mid,inner)
        if mid == 0x35a6:
            from native_rare_wishes import handle
            return handle(self,inner)
        if mid in rare_merchant_protocol.REQUESTS:
            from native_rare_merchants import handle
            return handle(self,mid,inner)
        if mid in rare_collection_protocol.REQUESTS:
            from native_rare_collection import handle
            return handle(self, mid, inner)
        if mid == charm_images.SIGN:
            return charm_images.handle(self, inner)
        if mid in charm_snapshots.REQUESTS:
            return charm_snapshots.handle(self,mid,inner)
        if mid not in wire.REQUESTS:
            return None
        mall = self.c.active[2]
        store = mall.store
        try:
            args = wire.decode(mid, inner, mall.actor)
        except ValueError as error:
            self.emit('charm_rejected', actor=mall.actor, reason=str(error))
            return []
        added = False
        try:
            with transaction_lock(store):
                store.assert_current_save()
                draft = deepcopy(store.state)
                data = ensure(draft)
                if mid == wire.PROGRESS:
                    from wardrobe_achievements import role_charm
                    rules = catalog()[0]
                    total = role_charm(draft)
                    for rid in dict.fromkeys(args):
                        if rid not in rules or total < rules[rid]['nNeedCharmValue']:
                            raise PurchaseError('魅力值尚未达到奖励要求')
                        if rid in data['progress']:
                            continue
                        row = rules[rid]
                        self.deliver(store, draft, row['nRewardItemId'], row['nRewardItemNum'], 1, f'progress.{rid}')
                        data['progress'].append(rid)
                        added = True
                    reply = wire.progress_result(0, args)
                elif mid == wire.LEVEL:
                    kind, = args
                    if kind not in range(5):
                        raise PurchaseError('魅力分类错误')
                    main, series = values(draft)
                    row = level(kind, main, series)
                    claimed = data['levels'].get(str(kind), 0)
                    if not row['nRewardId']:
                        raise PurchaseError('魅力分类尚未达到领奖等级')
                    if claimed < row['nLevel']:
                        reward = catalog()[2][row['nRewardId']]
                        for tid, count, flags in zip(reward['m_nItemIdArray'], reward['m_nItemNumArray'], reward['m_nItemBindArray'], strict=True):
                            self.deliver(store, draft, tid, count, flags, f'level.{kind}.{row["nLevel"]}')
                        data['levels'][str(kind)] = row['nLevel']
                        added = True
                    reply = wire.level_result(0, kind, data['levels'][str(kind)])
                else:
                    from achievement_catalog import catalog as achievements
                    from achievement_progress import completed
                    aid, flag = args
                    row = achievements()['definitions'].get(str(aid))
                    if (aid not in completed(draft) or row is None
                            or row['eAchvType'] not in ACHIEVEMENT_TYPES
                            or not any(k == 10 for k, a, b in row['rewards'])):
                        raise PurchaseError('只能置顶已激活的魅力成就')
                    kind = str(ACHIEVEMENT_TYPES[row['eAchvType']])
                    pins = data['pins'].setdefault(kind, [])
                    if flag and aid not in pins:
                        if len(pins) == 10:
                            raise PurchaseError('当前魅力分类最多置顶十项')
                        pins.append(aid)
                        added = True
                    elif not flag and aid in pins:
                        pins.remove(aid)
                        added = True
                    reply = wire.pin_result(0, aid, flag)
                if added:
                    store._commit(draft)
                    mall._restore()
            packets = [reply]
            if added and mid != wire.PIN:
                packets.extend(mall.snapshot_packets())
            packets.extend(self.sync(force=True))
            return packets
        except (ValueError, OSError) as error:
            self.emit('charm_rejected', actor=mall.actor, reason=str(error))
            if mid == wire.PROGRESS:
                return [wire.progress_result(REJECTED, ())]
            if mid == wire.LEVEL:
                return [wire.level_result(REJECTED, args[0], store.state.charm.get('levels', {}).get(str(args[0]), 0))]
            return [wire.pin_result(REJECTED, *args)]

    @staticmethod
    def deliver(store, draft, tid, count, flags, key):
        offer = Offer('charm.' + key, tid, count, 'points', 0, flags)
        store._offer(offer)
        store._deliver(draft, offer, 1)
