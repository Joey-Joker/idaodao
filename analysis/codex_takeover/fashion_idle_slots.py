"""普通雅姿的三格待机动作栏。"""
from copy import deepcopy
from functools import cache
import struct

from skill_protocol import request_body, response


SET, RESULT, SYNC = 0x6e2b, 0x6e2c, 0x6e2d
QUERY, QUERY_RESULT = 0x6e29, 0x6e2a
MAX_SLOTS = 3
SAVE_KEY = 'fashion_idle'


@cache
def selectable():
    from literal_skill_books import material

    data = material()
    learned_by_book = {skill for book in data['books'].values() for skill in book['learns']}
    # stSkillElement::m_eSkillShowType 位于 0x1C8，SST_IDLEACTION 为 5。
    return frozenset(skill for skill in learned_by_book
                     if bytes.fromhex(data['rows'][skill]['raw_hex'])[0x1c8:0x1cc] == b'\x05\x00\x00\x00')


def validate(slots):
    if (type(slots) is not list or len(slots) > MAX_SLOTS
            or any(type(skill) is not int or (skill != 0 and skill not in selectable()) for skill in slots)):
        raise ValueError('普通雅姿待机栏数据无效')


def _encode_slots(slots):
    return struct.pack(f'>{len(slots) + 1}I', len(slots), *slots)


def build_sync(actor, slots):
    # 原 6E2D 消费端忽略零项，使用一个空槽覆盖旧配置。
    return response(SYNC, struct.pack('>Q', actor) + _encode_slots(slots or (0,)))


def sync(store, actor):
    return build_sync(actor, store.state.skill_books.get(SAVE_KEY, ()))


def initial(store, actor):
    return [sync(store, actor)] if SAVE_KEY in store.state.skill_books else []


def query(store, actor, packet):
    if len(packet) < 28 or int.from_bytes(packet[16:24], 'big') != actor:
        return []
    try:
        if len(request_body(QUERY, packet)) != 4:
            raise ValueError('普通雅姿待机栏查询长度无效')
    except ValueError:
        return [response(QUERY_RESULT, struct.pack('>iI', -1, 0))]
    saved = store.state.skill_books
    # 原客户端仅在没有保存项时用空列表选择默认动作。
    slots = (saved[SAVE_KEY] or [0]) if SAVE_KEY in saved else []
    return [response(QUERY_RESULT, struct.pack('>i', 0) + _encode_slots(slots))]


def set_slots(store, actor, packet):
    from literal_skill_books import unlocked
    from native_purchase_store import transaction_lock

    if len(packet) < 28 or int.from_bytes(packet[16:24], 'big') != actor:
        return []
    try:
        body = request_body(SET, packet)
        if len(body) < 4:
            raise ValueError('普通雅姿待机栏缺少数量')
        count, = struct.unpack_from('>I', body)
        if count > MAX_SLOTS or len(body) != 4 + count * 4:
            raise ValueError('普通雅姿待机栏数量无效')
        slots = list(struct.unpack_from(f'>{count}I', body, 4))
        validate(slots)
        with transaction_lock(store):
            store.assert_current_save()
            if set(slots) - {0} - set(unlocked(store.state.skill_books)):
                raise ValueError('普通雅姿待机栏包含未学习的动作')
            if slots != store.state.skill_books.get(SAVE_KEY):
                draft = deepcopy(store.state)
                draft.skill_books[SAVE_KEY] = slots
                store._commit(draft)
    except (ValueError, OSError):
        return [response(RESULT, struct.pack('>i', -1)), sync(store, actor)]

    return [response(RESULT, struct.pack('>i', 0)), sync(store, actor)]
