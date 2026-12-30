"""师妹服装复用已拥有衣橱；独立的三十套搭配按原Child消息保存。"""
import copy
from dataclasses import asdict, replace
from functools import cache
import hashlib
import json
import struct

import child_protocol as protocol
from native_child_catalog import common, RESOURCE_DIR
from native_items import NormalItem
from native_purchase_store import MAX_RECEIPTS, Offer, PurchaseError
from native_system_chat import build_system_chat

REQUESTS = (protocol.FASHION_COLLECT_REQ, protocol.FASHION_CONFIG_REQ, protocol.FASHION_SELECT_REQ)


@cache
def definitions():
    catalog = RESOURCE_DIR.parent / 'mall/fashion_resources/fashion_catalog.json'
    return {int(key): row for key, row in json.loads(catalog.read_text(encoding='utf-8'))['fashions'].items()
            if row['for_child']}


def project_child(child, owned, now):
    expired = {fid for fid, deadline in owned.items() if 0 < deadline <= now}
    fashion = child['fashion']
    if not any(fid in expired for outfit in fashion['sets'] for fid in outfit):
        return child
    return dict(child, fashion=dict(fashion,
        sets=[[0 if fid in expired else fid for fid in outfit] for outfit in fashion['sets']]))


def project(state, now):
    children = copy.deepcopy(state.children)
    wardrobe = bytearray.fromhex(children['wardrobe'])
    for fid in definitions():
        enabled = fid in state.fashion_owned and (state.fashion_owned[fid] == 0 or state.fashion_owned[fid] > now)
        if enabled:
            wardrobe[fid // 8] |= 1 << (fid % 8)
        else:
            wardrobe[fid // 8] &= ~(1 << (fid % 8))
    children['wardrobe'] = wardrobe.hex()
    children['children'] = [project_child(row, state.fashion_owned, now) for row in children['children']]
    return children


def handle(service, mid, command, inner):
    store = service.mall.store
    token = 'child.fashion.' + hashlib.sha256(inner).hexdigest()
    fid = 0
    def reply(result):
        if mid == protocol.FASHION_COLLECT_REQ:
            return protocol.response(protocol.FASHION_COLLECT_RSP, struct.pack('>ii', result, fid))
        body = struct.pack('>iQB', result, command['rid'], command['selected'])
        if mid == protocol.FASHION_CONFIG_REQ:
            body += struct.pack('>35i', *command['fashions'])
        return protocol.response(mid + 1, body)
    with service.lock:
        try:
            service._current_save()
            receipt = store.state.receipts.get(token)
            if receipt is not None:
                if mid != protocol.FASHION_COLLECT_REQ:
                    child = next((row for row in store.state.children['children'] if row['rid'] == command['rid']), None)
                    if child is None:
                        raise PurchaseError('该师妹未领养。')
                    fashion = project_child(child, store.state.fashion_owned, int(store.wall_clock()))['fashion']
                    if mid == protocol.FASHION_CONFIG_REQ:
                        command['fashions'] = fashion['sets'][command['selected']]
                    else:
                        command['selected'] = fashion['selected']
                fid = int(store._receipt_lines(receipt)[0]['product_id'].rsplit('.', 1)[1])
                return [*service.mall.snapshot_packets(), service.initial(), reply(0)]
            if len(store.state.receipts) >= MAX_RECEIPTS:
                raise PurchaseError('师妹操作记录已满。')
            proposed = copy.deepcopy(store.state)
            now = int(store.wall_clock())
            if mid == protocol.FASHION_COLLECT_REQ:
                source = next((item for item in proposed.items if (item.container, item.position) ==
                               (command['container'], command['position'])), None)
                rule = next((row for row in definitions().values() if source is not None and row['item_id'] == source.template_id), None)
                if command['container'] != 2 or type(source) is not NormalItem or rule is None:
                    raise PurchaseError('请选择背包中的师妹服装。')
                fid = rule['fashion_id']
                if source.subtype or source.expire_time or source.expire_duration:
                    raise PurchaseError('该师妹服装含有尚未支持的时效或附加数据。')
                if fid in proposed.fashion_owned and (proposed.fashion_owned[fid] == 0 or proposed.fashion_owned[fid] > now):
                    raise PurchaseError('已收藏该师妹服装。')
                index = proposed.items.index(source)
                if source.count == 1:
                    del proposed.items[index]
                else:
                    proposed.items[index] = replace(source, count=source.count - 1)
                proposed.fashion_owned[fid] = 0
                marker_tid = source.template_id
            else:
                child = next((row for row in proposed.children['children'] if row['rid'] == command['rid']), None)
                if child is None or not 0 <= command['selected'] < 30:
                    raise PurchaseError('师妹或服装搭配编号无效。')
                fashions = command.get('fashions', child['fashion']['sets'][command['selected']])
                for slot, value in enumerate(fashions):
                    if not value:
                        continue
                    rule = definitions().get(value)
                    if (rule is None or slot not in rule['allowed_set_slots'] or value not in proposed.fashion_owned
                            or proposed.fashion_owned[value] != 0 and proposed.fashion_owned[value] <= now):
                        raise PurchaseError('搭配包含未收藏、已到期或位置不符的师妹服装。')
                if mid == protocol.FASHION_CONFIG_REQ:
                    child['fashion']['sets'][command['selected']] = fashions
                else:
                    child['fashion']['selected'] = command['selected']
                if any(fashions) and child['fashion']['selected'] == command['selected'] and not child['fashion']['changed']:
                    child['fashion']['changed'] = now
                    proposed.children.setdefault('pending_chats', {})[str(child['rid'])] = int(common()['iFirstHuanZhuangChatId'])
                marker_tid = int(common()['iAdoptItemId'])
            proposed.receipts[token] = dict(lines=[dict(asdict(Offer('child.fashion.' + str(fid), marker_tid, 1, 'points', 0)), quantity=1)])
            packet = reply(0)
            full = protocol.build_full(project(proposed, now))
            store._commit(proposed)
        except (PurchaseError, OSError) as error:
            service.emit('child_fashion_rejected', actor=service.actor, reason=str(error))
            return [reply(-120008), build_system_chat(str(error), server_time=int(store.wall_clock()))]
        service.mall._restore()
        notifications = []
        if mid != protocol.FASHION_COLLECT_REQ:
            chat = proposed.children.get('pending_chats', {}).get(str(child['rid']))
            if chat:
                notifications.append(protocol.build_chat(child['index'], chat, notify=True))
        return [*service.mall.snapshot_packets(), packet, full, *notifications]
