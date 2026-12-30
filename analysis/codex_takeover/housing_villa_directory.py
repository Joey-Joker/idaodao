"""别业竞拍目录、地块详情和出价的原协议入口。"""

import struct

import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_protocol as wire
from native_purchase_store import transaction_lock
from skill_protocol import response


REQUESTS = frozenset((wire.BROWSE, wire.RECOMMEND_QUERY, wire.PLANE_QUERY, wire.DETAIL, wire.BID))
# 原HomeLandAuction.lua与native UI映射：Publicity=1、Auction=3、Hold=4。
STATUS = {'closed': 0, 'show': 1, 'bid': 3, 'owned': 4,
          'public_transfer': 5, 'private_transfer': 6}


def land_row(state, rid, now, actor):
    from housing_villa_progression import view as progression

    address = catalog.local_lands().get(rid)
    if address is None:
        return wire.auction_row(rid=rid, owner=0, grand=0, sub=0, server=0, land=0,
                                status=0, begin=0, end=0, price=0, bidder=0)
    grand, sub, tid = address
    attention = rid in (state.get('attentions', {}).get(str(actor), ()) if state else ())
    phase, begin, end, entry = auction.view(state, rid, now)
    level, _ = progression(state, rid) if state else (1, 0)
    if phase in ('public_transfer', 'private_transfer'):
        seller, price, target, _ = entry
        return wire.auction_row(rid=rid, owner=seller, grand=grand, sub=sub, server=0, land=tid,
            status=STATUS[phase], begin=begin, end=end, price=price, bidder=0, transfer=target,
            attention=attention, level=level)
    owner = entry[0] if phase == 'owned' else 0
    bidder = entry[0] if entry else 0
    return wire.auction_row(rid=rid, owner=owner, grand=grand, sub=sub, server=0, land=tid,
        status=STATUS[phase], begin=begin, end=end, price=entry[1] if entry else auction.starting_price(state, rid, begin),
        bidder=bidder, self_highest=bool(entry and bidder == actor and phase == 'bid'),
        attention=attention, level=level)


def handle(housing, mid, packet):
    store = housing.store
    try:
        body = wire.body(mid, store.actor, packet)
        if mid == wire.BROWSE:
            query = wire.decode_browse(store.actor, packet)
        elif mid == wire.RECOMMEND_QUERY:
            struct.unpack('>i', body)
        elif mid == wire.PLANE_QUERY:
            purpose, grand, sub, server = struct.unpack('>Biii', body)
        elif mid == wire.DETAIL:
            purpose, land = struct.unpack('>BQ', body)
        else:
            land, price = struct.unpack('>QQ', body)
    except (ValueError, struct.error):
        return []
    with transaction_lock(store):
        now = int(store.wall_clock())
        if mid == wire.BID:
            result = auction.bid(housing.mall, land, price, level=housing.mall.role['level'])
            state = auction.world_state(store)
            row = land_row(state, land, now, store.actor)
            return [wire.bid_reply(land, store.actor, result, row),
                    *([housing.mall.money(), response(wire.BID_NOTICE, row)] if result == 0 else [])]
        state = auction.world_state(store, open_today=mid != wire.DETAIL)
        if mid == wire.DETAIL:
            return [wire.detail_reply(purpose, 0 if land in catalog.local_lands() else auction.LAND_NOT_FOUND,
                                      land_row(state, land, now, store.actor))]
        directory = catalog.local_lands()
        if mid == wire.PLANE_QUERY:
            valid = grand in range(4) and sub == 1 and server == 0
            rows = [land_row(state, rid, now, store.actor) for rid, address in directory.items()
                    if valid and address[:2] == (grand, sub)]
            return [wire.plane_reply(purpose, rows, error=0 if valid else auction.LAND_NOT_FOUND)]
        candidates = []
        prices = {}
        from housing_villa_union_state import bid_districts, district
        union_districts = bid_districts(state, store.actor) if mid == wire.BROWSE and query.union_only else set()
        for rid, (grand, sub, tid) in directory.items():
            attributes = catalog.lands()[tid]
            phase, begin, _, entry = auction.view(state, rid, now)
            if mid == wire.BROWSE:
                values = (grand, sub, int(attributes['iHouseCount']), int(attributes['iDistrictID']),
                          int(attributes['iSlotID']), STATUS[phase])
                if (query.union_only and district(rid) not in union_districts) or any(enabled and value != actual
                        for (enabled, value), actual in zip(query.filters, values)):
                    continue
            elif phase == 'owned':
                continue
            candidates.append(rid)
            prices[rid] = entry[1] if entry else auction.starting_price(state, rid, begin)
        if mid == wire.RECOMMEND_QUERY:
            return [wire.recommend([land_row(state, rid, now, store.actor) for rid in candidates[:10]])]
        # 原价格表头发送0/1/2；本地约定1升序、2降序，同价沿用土地顺序。
        if query.order:
            candidates.sort(key=prices.__getitem__, reverse=query.order == 2)
        # 原HomeAuction.swf页码从1起，先排序再分页。
        start = (query.page-1)*wire.PAGE_SIZE
        rows = [land_row(state, rid, now, store.actor) for rid in candidates[start:start+wire.PAGE_SIZE]]
        return [wire.browse_reply(len(candidates), query.page, rows)]
