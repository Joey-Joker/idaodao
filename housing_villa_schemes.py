"""将原方案槽位保存为当前别业真实布局；不生成默认模板布局。"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import re
import struct

import housing_villa_catalog as catalog
from housing_villa_protocol import body
from skill_protocol import response

SAVE_VERSION = 260
APPLY_SAVE_VERSION = 261
SURFACE_SAVE_VERSION = 262
MULTI_SAVE_VERSION = 263
MERGE_SAVE_VERSION = 264
CROSS_MERGE_SAVE_VERSION = 265
PUBLIC_TERRAIN_SAVE_VERSION = 271
PUBLIC_FURNITURE_SAVE_VERSION = 277
RENAME, RENAME_REPLY = 0x728B, 0x728C
DETAIL, DETAIL_REPLY = 0x728D, 0x728E
SAVE, SAVE_REPLY = 0x728F, 0x7290
SLOTS = 9  # 原VillaMainConfig.lua明确最多保存9套方案。
HISTORY = 128
MAX_PHOTO = 122800  # 原stPhoto解码器0x391e695。
REQUESTS = (RENAME, DETAIL, SAVE)
MAX_LANDS = 11


def record_layouts(record):
    return record['layouts'] if 'layouts' in record else [record['layout']]


def pattern_type(lands):
    if len(lands) == 1:
        return 0
    if len({catalog.local_lands()[land][:2] for land in lands}) != 1:
        return None
    slots = tuple(sorted(int(catalog.lands()[catalog.local_lands()[land][2]]['iSlotID']) for land in lands))
    return catalog.union_patterns().get(slots)


def valid_surface(value):
    return type(value) in (int, float) and -3.4028234663852886e38 <= value <= 3.4028234663852886e38


def client_info(payload):
    if len(payload) < 17:
        raise ValueError('别业方案描述被截断')
    photo_size, = struct.unpack_from('>I', payload)
    at = 4 + photo_size
    if photo_size > MAX_PHOTO or at + 4 > len(payload):
        raise ValueError('别业方案照片长度无效')
    desc_size, = struct.unpack_from('>I', payload, at)
    at += 4
    if not 1 <= desc_size <= 32 or at + desc_size + 8 != len(payload):
        raise ValueError('别业方案名称长度无效')
    desc = payload[at:at+desc_size]
    if desc[-1] or b'\0' in desc[:-1]:
        raise ValueError('别业方案名称结尾无效')
    timestamp, public = struct.unpack_from('>ii', payload, at+desc_size)
    if timestamp < 0 or public != 0:
        raise ValueError('别业方案时间或公开标志无效')
    return payload[4:4+photo_size], desc, timestamp


def validate(state):
    if state == {}:
        return
    if type(state) is not dict or state.keys()-{'blueprints'} not in (
            {'slots', 'receipts'}, {'slots', 'receipts', 'applications'}):
        raise ValueError('别业方案存档结构无效')
    slots, receipts = state['slots'], state['receipts']
    if type(slots) is not dict or len(slots) > SLOTS:
        raise ValueError('别业方案槽位无效')
    from housing_villa_placement import validate as validate_layout

    for slot, record in slots.items():
        if (type(slot) is not str or slot not in tuple(map(str, range(SLOTS)))
                or type(record) is not dict or record.keys()-{'public_terrain'} not in (
                    {'client', 'layout'}, {'client', 'layout', 'surface_z'},
                    {'client', 'layouts', 'owners', 'pattern_type'},
                    {'client', 'layouts', 'owners', 'pattern_type', 'surfaces'})
                or type(record['client']) is not str
                or re.fullmatch('[0-9a-f]+', record['client']) is None
                or len(record['client']) % 2 or len(record['client']) > 2*(MAX_PHOTO+48)):
            raise ValueError('别业方案记录无效')
        if 'surface_z' in record and not valid_surface(record['surface_z']):
            raise ValueError('别业方案地表高度无效')
        client_info(bytes.fromhex(record['client']))
        layouts = record_layouts(record)
        if type(layouts) is not list or not 1 <= len(layouts) <= 5:
            raise ValueError('别业方案地块数量无效')
        for layout in layouts:
            if (type(layout) is not dict
                    or not {'land', 'version', 'entities', 'receipts'} <= layout.keys()
                    or not layout.keys() <= {'land', 'version', 'entities', 'receipts', 'bag_sources', 'warehouse_sources', 'merged', 'statuses', 'water', 'grass', 'ground', 'voxels'}):
                raise ValueError('别业方案布局无效')
            if layout['receipts'] != {}:
                raise ValueError('别业方案不能携带现场编辑回执')
            # 材料来自已保存实体，不要求当前库存仍拥有这些材料。
            validate_layout(layout, catalog.furniture())
        if 'layouts' in record:
            lands = [layout['land'] for layout in layouts]
            owners = record['owners']
            if (len(lands) < 2 or len(set(lands)) != len(lands)
                    or type(record['pattern_type']) is not int
                    or record['pattern_type'] != pattern_type(lands)
                    or type(owners) is not list or len(owners) != len(lands)
                    or any(type(actor) is not int or not 1 <= actor < 2**64 for actor in owners)
                    or len(set(owners)) != len(owners)):
                raise ValueError('别业共建方案形状或所有者无效')
            surfaces = record.get('surfaces', {})
            if (type(surfaces) is not dict or not surfaces.keys() <= {str(land) for land in lands}
                    or any(not valid_surface(value) for value in surfaces.values())):
                raise ValueError('别业共建方案地表高度无效')
        if 'public_terrain' in record:
            from housing_villa_scheme_terrain import validate as validate_public

            if 'layouts' not in record:
                raise ValueError('单地块方案不能携带公摊地形')
            validate_public(record['public_terrain'], [layout['land'] for layout in layouts])
    if type(receipts) is not dict or len(receipts) > HISTORY:
        raise ValueError('别业方案回执数量无效')
    for token, encoded in receipts.items():
        if (type(token) is not str or re.fullmatch('[0-9a-f]{64}', token) is None
                or type(encoded) is not str or re.fullmatch('[0-9a-f]+', encoded) is None
                or len(encoded) != 56 and len(encoded) not in range(88, 249, 16)):
            raise ValueError('别业方案回执无效')
        packet = bytes.fromhex(encoded)
        size, mid, selector, error, ptype = struct.unpack_from('>IIIii', packet)
        if size != len(packet) or mid != selector or error or ptype:
            raise ValueError('别业方案回执字段无效')
        if mid == RENAME_REPLY and len(packet) == 28:
            pid, = struct.unpack_from('>Q', packet, 20)
        elif mid == SAVE_REPLY and len(packet) >= 44:
            pid, count = struct.unpack_from('>ii', packet, 20)
            if not 1 <= count <= MAX_LANDS or len(packet) != 36+count*8:
                raise ValueError('别业方案保存回执无效')
            lands = struct.unpack_from(f'>{count}Q', packet, 28)
            final_pid, = struct.unpack_from('>Q', packet, 28+count*8)
            if len(set(lands)) != count or any(land not in catalog.local_lands() for land in lands) or final_pid != pid:
                raise ValueError('别业方案保存回执无效')
        else:
            raise ValueError('别业方案回执类型无效')
        if not 1 <= pid <= SLOTS or str(pid-1) not in slots:
            raise ValueError('别业方案回执槽位无效')
    applications = state.get('applications', {})
    if type(applications) is not dict or len(applications) > HISTORY:
        raise ValueError('别业方案应用回执数量无效')
    for token, applied in applications.items():
        if (type(token) is not str or re.fullmatch('[0-9a-f]{64}', token) is None
                or type(applied) is not list or len(applied) != 3
                or any(type(value) is not int for value in applied[:2])
                or applied[0] not in catalog.local_lands() or not 1 <= applied[1] < 2**31
                or type(applied[2]) is not str or re.fullmatch('[0-9a-f]{64}', applied[2]) is None):
            raise ValueError('别业方案应用回执无效')
    if 'blueprints' in state:
        from housing_villa_blueprints import validate_entries

        validate_entries(state['blueprints'])


def ids(state):
    slots = state.villa_schemes.get('slots', {})
    # 空槽返回0，保留保存请求的原iIdx；PID在本地按角色、ptype0、槽位索引。
    return [index+1 if str(index) in slots else 0
            for index in range(max(map(int, slots), default=-1)+1)]


def detail(actor, pid, record, *, ptype=0):
    from housing_villa_placement import entities

    layouts = record_layouts(record)
    counts = Counter(row.template for layout in layouts for row in entities(layout).values())
    counts.update(row.template for layout in record.get('public_terrain', {}).values()
                  for row in entities(layout).values())
    lands = [layout['land'] for layout in layouts]
    # detail_array在本地引用所捕获的实际地块，几何单独保存在各布局中。
    base = struct.pack('>iQiii', 0, actor, catalog.MAP, record.get('pattern_type', 0), len(lands))
    base += struct.pack(f'>{len(lands)}Q', *lands)
    rows = [(tid, min(65535, count-at)) for tid, count in sorted(counts.items()) for at in range(0, count, 65535)]
    summary = struct.pack('>i', len(rows))+b''.join(struct.pack('>HH', tid, count) for tid, count in rows)
    return response(DETAIL_REPLY, struct.pack('>iiQ', 0, ptype, pid)
                    + base + bytes.fromhex(record['client']) + summary)


def handle(housing, mid, packet):
    if mid not in REQUESTS:
        return None
    store = housing.store
    try:
        payload = body(mid, store.actor, packet)
        if mid == DETAIL:
            if len(payload) < 8:
                return []
            ptype, count = struct.unpack_from('>ii', payload)
            if ptype != 0:
                return None
            if not 1 <= count <= 10 or len(payload) != 8+count*8:
                return []
            pids = struct.unpack_from(f'>{count}Q', payload, 8)
        elif mid == SAVE:
            if len(payload) < 12:
                return []
            ptype, index, count = struct.unpack_from('>iii', payload)
            if ptype != 0:
                return None
            if not 1 <= count <= MAX_LANDS or len(payload) < 29+count*8 or not 0 <= index < SLOTS:
                return []
            lands = struct.unpack_from(f'>{count}Q', payload, 12)
            if len(set(lands)) != count:
                return []
            client = payload[12+count*8:]
            client_info(client)
            pid = index+1
        else:
            if len(payload) < 29:
                return []
            ptype, pid = struct.unpack_from('>iQ', payload)
            if ptype != 0:
                return None
            client = payload[12:]
            client_info(client)
    except ValueError:
        return []

    from housing_villa_auction import SAVE_FAILED
    from housing_villa_placement import NOT_LOADED
    from housing_villa_scene import visitable
    from native_purchase_store import PurchaseError, purchase_save_guard, transaction_lock
    from native_system_chat import build_system_chat

    def failure(message, error=SAVE_FAILED):
        if mid == DETAIL:
            empty_pattern = bytes(36)+struct.pack('>I', 1)+b'\0'+bytes(12)
            reply = response(DETAIL_REPLY, struct.pack('>ii', error, 0)+empty_pattern)
        elif mid == SAVE:
            reply = response(SAVE_REPLY, struct.pack('>iiii', error, 0, pid, len(lands))
                +struct.pack(f'>{len(lands)}Q', *lands)+struct.pack('>Q', pid))
        else:
            reply = response(RENAME_REPLY, struct.pack('>iiQ', error, 0, pid))
        return [reply, build_system_chat(message, server_time=int(store.wall_clock()))]

    with transaction_lock(store), purchase_save_guard:
        try:
            store.assert_current_save()
            schemes = store.state.villa_schemes
            slots = schemes.get('slots', {})
            if mid == DETAIL:
                replies = []
                for requested in pids:
                    if not requested:  # 列表中的空槽没有方案详情。
                        continue
                    record = slots.get(str(requested-1))
                    replies.extend([detail(store.actor, requested, record)] if record is not None
                                   else failure('该别业方案尚未保存。'))
                return replies
            token = sha256(housing.nonce.encode()+packet).hexdigest()
            if token in schemes.get('receipts', {}):
                return [bytes.fromhex(schemes['receipts'][token])]
            if mid == SAVE:
                owners = visitable(store)
                context = store.state.travel['instance']
                if (context is None or owners.get(context['id']) != store.actor
                        or context['phase'] != 'active' or store.state.travel['pending']
                        or (context['plane_id'], context['map_id']) != (catalog.PLANE, catalog.MAP)
                        or context['id'] not in lands or any(land not in owners for land in lands)):
                    return failure('请进入本人别业后保存方案。', NOT_LOADED)
                shape = pattern_type(lands)
                if shape is None or len(lands) > 5:
                    return failure('所选地块未组成原共建形状。')
                from native_purchase_store import PurchaseStore
                from role_appearance_store import store_path

                layouts = []
                for land in lands:
                    owner = owners[land]
                    source = store if owner == store.actor else PurchaseStore(
                        store_path(store.path.parent, owner), owner, store.policies,
                        wall_clock=store.wall_clock, mono_clock=store.mono_clock)
                    if source.persisted_sha256 is None:
                        raise PurchaseError('共建地皮所有者存档缺失')
                    layout = source.state.villa_furniture
                    if layout and layout['land'] != land:
                        raise PurchaseError('别业家具布局与所选土地不一致')
                    layout = deepcopy(layout) if layout else dict(land=land, version=0, entities=[], receipts={})
                    layout['receipts'] = {}
                    layouts.append(layout)
                record = (dict(client=client.hex(), layout=layouts[0]) if len(lands) == 1 else
                          dict(client=client.hex(), layouts=layouts, owners=[owners[land] for land in lands], pattern_type=shape))
                if len(lands) > 1:
                    from housing_villa_scheme_terrain import capture

                    record['public_terrain'] = capture(store, lands, surfaces=housing.villa.surfaces)
                if (housing.villa.ready is not None and housing.villa.ready[0] == context['id']
                        and housing.villa.surface_z is not None):
                    if len(lands) == 1:
                        record['surface_z'] = housing.villa.surface_z
                    else:
                        record['surfaces'] = {str(land): height for land, height in housing.villa.surfaces.items()
                                              if land in lands}
                        record['surfaces'][str(context['id'])] = housing.villa.surface_z
                reply = response(SAVE_REPLY, struct.pack('>iiii', 0, 0, pid, len(lands))
                    +struct.pack(f'>{len(lands)}Q', *lands)+struct.pack('>Q', pid))
            else:
                if not 1 <= pid <= SLOTS or str(pid-1) not in slots:
                    return failure('该别业方案尚未保存。')
                photo, _, timestamp = client_info(bytes.fromhex(slots[str(pid-1)]['client']))
                _, desc, _ = client_info(client)
                client = struct.pack('>I', len(photo))+photo+struct.pack('>I', len(desc))+desc+struct.pack('>ii', timestamp, 0)
                record = dict(slots[str(pid-1)], client=client.hex())
                reply = response(RENAME_REPLY, struct.pack('>iiQ', 0, 0, pid))
            draft = deepcopy(store.state)
            if not draft.villa_schemes:
                draft.villa_schemes = dict(slots={}, receipts={})
            draft.villa_schemes['slots'][str(pid-1)] = record
            receipts = draft.villa_schemes['receipts']
            receipts[token] = reply.hex()
            while len(receipts) > HISTORY:
                del receipts[next(iter(receipts))]
            store._commit(draft)
        except (PurchaseError, OSError) as error:
            return failure(str(error))
        from housing_template_books import snapshot

        return [reply, snapshot(store.state), detail(store.actor, pid, draft.villa_schemes['slots'][str(pid-1)])]
