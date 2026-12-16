"""别业关注按角色持久保存，查询返回当前土地状态。"""
import struct

import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_directory as directory
import housing_villa_protocol as wire
from native_purchase_store import PurchaseError, _replace_purchase_bytes, purchase_save_guard, transaction_lock

REQUESTS = frozenset((wire.ATTENTION_QUERY, wire.ATTENTION_ADD, wire.ATTENTION_REMOVE))


def handle(housing, mid, packet):
    store = housing.store
    try:
        payload = wire.body(mid, store.actor, packet)
        value, = struct.unpack('>i' if mid == wire.ATTENTION_QUERY else '>Q', payload)
        if mid == wire.ATTENTION_QUERY and value < 1:
            return []
    except (ValueError, struct.error):
        return []
    with transaction_lock(store), purchase_save_guard:
        reply = wire.ATTENTION_ADD_REPLY if mid == wire.ATTENTION_ADD else wire.ATTENTION_REMOVE_REPLY
        try:
            state = auction.world_state(store, open_today=True)
            key = str(store.actor)
            lands = state['attentions'].get(key, [])
            if mid == wire.ATTENTION_QUERY:
                start = (value-1) * wire.ATTENTION_PAGE_SIZE
                now = int(store.wall_clock())
                return [wire.attention_reply(len(lands), value,
                    [directory.land_row(state, land, now, store.actor)
                     for land in lands[start:start+wire.ATTENTION_PAGE_SIZE]])]
            if value not in catalog.local_lands():
                return [wire.transfer_result(reply, value, auction.LAND_NOT_FOUND)]
            if mid == wire.ATTENTION_ADD and value not in lands:
                state['attentions'][key] = [*lands, value]
            elif mid == wire.ATTENTION_REMOVE and value in lands:
                remaining = [land for land in lands if land != value]
                if remaining:
                    state['attentions'][key] = remaining
                else:
                    del state['attentions'][key]
            else:
                return [wire.transfer_result(reply, value, 0)]
            _replace_purchase_bytes(store.path.parent / auction.WORLD_FILE, auction.encode_world(state))
        except (OSError, PurchaseError) as error:
            housing.mall.emit('villa_attention_failed', actor=store.actor, mid=mid, reason=str(error))
            if mid == wire.ATTENTION_QUERY:
                from native_system_chat import build_system_chat
                return [build_system_chat('别业关注读取失败，请稍后重试。', server_time=int(store.wall_clock()))]
            return [wire.transfer_result(reply, value, auction.SAVE_FAILED)]
        return [wire.transfer_result(reply, value, 0)]
