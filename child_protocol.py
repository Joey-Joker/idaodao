"""师妹 Child 原生协议；布局来自原序列化器和解码器。"""
import struct

from build_create_role_probe import Reader, cs
from skill_protocol import request_body, response

ADOPT_REQ, ADOPT_RSP = 0x7b0d, 0x7b0e
ABANDON_REQ, ABANDON_RSP = 0x7b0f, 0x7b10
NAME_REQ, NAME_RSP = 0x7b11, 0x7b12
CHECK_NAME_REQ, CHECK_NAME_RSP = 0x7b13, 0x7b14
FASHION_COLLECT_REQ, FASHION_COLLECT_RSP = 0x7b15, 0x7b16
FASHION_CONFIG_REQ, FASHION_CONFIG_RSP = 0x7b17, 0x7b18
FASHION_SELECT_REQ, FASHION_SELECT_RSP = 0x7b19, 0x7b1a
FULL_REQ, FULL_SYNC = 0x7b1b, 0x7b1c
PRACTICE_REQ, PRACTICE_RSP = 0x7b1d, 0x7b1e
TREE_INFO_REQ, TREE_INFO_RSP = 0x7b1f, 0x7b20
TREE_SELECT_REQ, TREE_SELECT_RSP = 0x7b21, 0x7b22
TREE_GROUP_REQ, TREE_GROUP_RSP = 0x7b23, 0x7b24
SINGLE_REQ, SINGLE_SYNC = 0x7b25, 0x7b26
RESET_MODEL_REQ, RESET_MODEL_RSP, MODEL_SYNC = 0x7b27, 0x7b28, 0x7b29
LESSON_REQ, LESSON_RSP = 0x7b2b, 0x7b2c
CHAT_REQ, CHAT_RSP, CHAT_OPTION_REQ, CHAT_OPTION_RSP, CHAT_NOTIFY = range(0x7b2d, 0x7b32)
SKILL_LEARN_SYNC, SKILL_COLLECTION_SYNC = 0x7b32, 0x7b46
SKILL_LOAD_REQ, SKILL_LOAD_RSP = 0x7b33, 0x7b34
SKILL_UNLOAD_REQ, SKILL_UNLOAD_RSP = 0x7b35, 0x7b36
SKILL_PAGE_SELECT_REQ, SKILL_PAGE_SELECT_RSP = 0x7b37, 0x7b38
SKILL_PAGE_NAME_REQ, SKILL_PAGE_NAME_RSP = 0x7b39, 0x7b3a
TREND_REQ, TREND_RSP = 0x7b3d, 0x7b3e
SKILL_UPGRADE_REQ, SKILL_UPGRADE_RSP = 0x7b3b, 0x7b3c
SKILL_UNLOCK_REQ, SKILL_UNLOCK_RSP = 0x7b49, 0x7b4a
SKILL_BREAK_REQ, SKILL_BREAK_RSP = 0x7b4d, 0x7b4e
SKILL_UPGRADE_MAX = 10
RAISE_REQ, RAISE_RSP, POWER_CHANGE = 0x7b40, 0x7b41, 0x7b42
NICKNAME_REQ, NICKNAME_RSP = 0x7b47, 0x7b48
QUEST_REQ, QUEST_RSP = 0x7b51, 0x7b52
FEED_REQ, FEED_RSP = 0x7b4f, 0x7b50
TREE_AUTO_REQ, TREE_AUTO_RSP = 0x7b53, 0x7b54
CARD_COLLECT_NOTIFY, CARD_COLLECT_REQ, CARD_COLLECT_RSP = 0x7b43, 0x7b44, 0x7b45


def _fixed(values, count, fmt):
    if len(values) != count:
        raise ValueError('师妹固定数组长度错误')
    return struct.pack('>' + fmt * count, *values)


def _count(rows, maximum):
    if len(rows) > maximum:
        raise ValueError('师妹列表超过原生容量')
    return struct.pack('>i', len(rows))


def _text(value):
    data = value.encode('utf-8')
    if len(data) > 31 or b'\0' in data:
        raise ValueError('师妹名称超过原生容量或含终止符')
    return cs(data)


def lesson_result(row):
    return (struct.pack('>i', row['id']) + _count(row['prime_get'], 8)
            + struct.pack('>' + 'i' * len(row['prime_get']), *row['prime_get'])
            + _count(row['power_get'], 11)
            + struct.pack('>' + 'i' * len(row['power_get']), *row['power_get']))


def lesson_record(lesson):
    body = struct.pack('>i', lesson['start']) + _count(lesson['cy'], 3)
    body += b''.join(lesson_result(row) for row in lesson['cy'])
    body += _count(lesson['wy'], 3)
    body += b''.join(lesson_result(row) for row in lesson['wy'])
    return body + struct.pack('>ii', lesson['cy_master'], lesson['wy_master'])


def child_record(row):
    # 3aae1e0/3aae490；固定 11 项 power、8 项 prime、30 套时装。
    body = struct.pack('>Qii', row['rid'], row['index'], row['created'])
    body += _text(row['name']) + _text(row['nickname'])
    body += struct.pack('>ii', row['trend'], row['trend_changed'])
    if len(row['powers']) != 11:
        raise ValueError('师妹必须包含十一项状态')
    body += b''.join(_fixed(power, 2, 'i') for power in row['powers'])
    body += _fixed(row['prime'], 8, 'i')
    fashion = row['fashion']
    body += struct.pack('>iB', fashion['changed'], fashion['selected'])
    if len(fashion['sets']) != 30:
        raise ValueError('师妹必须包含三十套时装栏')
    body += b''.join(_fixed(values, 35, 'i') for values in fashion['sets'])
    model = bytes.fromhex(row['model'])
    reader = Reader(model)
    reader.model()
    reader.end()
    body += model
    body += _fixed(row['growth'], 4, 'i') + lesson_record(row['lesson'])
    body += _fixed(row['tour'], 2, 'i')
    body += _fixed(row['combine_slots'], 2, 'B') + _fixed(row['passive_slots'], 5, 'B')
    body += _count(row['limits'], 20)
    body += b''.join(_fixed(limit, 3, 'i') for limit in row['limits'])
    body += struct.pack('>iQ', row['level'], row['exp'])
    body += _fixed(row['flavor'], 4, 'i')
    quest = row['quest']
    body += struct.pack('>i', quest['updated']) + _count(quest['entries'], 3)
    body += b''.join(struct.pack('>iiQB', *entry) for entry in quest['entries'])
    return body + struct.pack('>i', quest['exclusive_count'])


def skill_page(row):
    body = _text(row['name'])
    if len(row['children']) != 3:
        raise ValueError('师妹技能页必须包含三条记录')
    for child in row['children']:
        body += struct.pack('>i', child['index'])
        body += _fixed(child['combine'], 2, 'i') + _fixed(child['passive'], 5, 'i')
    return body + struct.pack('>i', row['practice'])


def full_data(info):
    children = info['children']
    if len(children) > 3:
        raise ValueError('师妹数超过三名')
    body = struct.pack('>BB', info['unlocked'], len(children))
    body += b''.join(child_record(row) for row in children)
    body += struct.pack('>i', info['practice'])
    wardrobe = bytes.fromhex(info['wardrobe'])
    if len(wardrobe) != 1250:
        raise ValueError('师妹衣柜必须包含1250字节')
    body += wardrobe
    skills = info['skills']
    body += struct.pack('>i', skills['collect_value']) + _count(skills['entries'], 100)
    body += b''.join(struct.pack('>iiB', *entry) for entry in skills['entries'])
    body += struct.pack('>B', skills['selected'])
    if len(skills['pages']) != 10:
        raise ValueError('师妹技能配置必须包含十页')
    body += b''.join(skill_page(row) for row in skills['pages'])
    cards = info['cards']
    body += _count(cards['entries'], 100)
    for row in cards['entries']:
        body += struct.pack('>i', row['id']) + _count(row['sources'], 3)
        body += b''.join(_fixed(pair, 2, 'i') for pair in row['sources'])
    body += struct.pack('>ii', cards['collect_value'], info['last_abandon'])
    body += _count(info['exclusive_quests'], 10)
    return body + b''.join(_fixed(pair, 2, 'i') for pair in info['exclusive_quests'])


def build_full(info):
    return response(FULL_SYNC, full_data(info))


def build_skill_learn(skill_id):
    return response(SKILL_LEARN_SYNC, struct.pack('>i', skill_id))


def build_skill_collection(value):
    return response(SKILL_COLLECTION_SYNC, struct.pack('>i', value))


def build_skill_load(result, index, kind, slot, skill):
    return response(SKILL_LOAD_RSP, struct.pack('>5i', result, index, kind, slot, skill))


def build_skill_unload(result, index, kind, slot):
    return response(SKILL_UNLOAD_RSP, struct.pack('>4i', result, index, kind, slot))


def build_skill_unlock(result, index, kind, slot):
    return response(SKILL_UNLOCK_RSP, struct.pack('>4i', result, index, kind, slot))


def build_skill_page_select(result, page):
    return response(SKILL_PAGE_SELECT_RSP, struct.pack('>iB', result, page))


def build_skill_upgrade(result, outcomes=()):
    body = struct.pack('>i', result) + _count(outcomes, SKILL_UPGRADE_MAX)
    return response(SKILL_UPGRADE_RSP, body + b''.join(struct.pack('>5i', *row) for row in outcomes))


def build_skill_break(result, skill):
    return response(SKILL_BREAK_RSP, struct.pack('>2i', result, skill))


def build_single(result, row):
    return response(SINGLE_SYNC, struct.pack('>i', result) + child_record(row))


def build_reset_model(index, result):
    return response(RESET_MODEL_RSP, struct.pack('>ii', index, result))


def build_model_sync(row):
    return response(MODEL_SYNC, struct.pack('>i', row['index']) + bytes.fromhex(row['model']))


def build_adopt(result):
    return response(ADOPT_RSP, struct.pack('>i', result))


def build_abandon(result):
    return response(ABANDON_RSP, struct.pack('>i', result))


def build_tree_info(index, active, tree=0, node=0):
    return response(TREE_INFO_RSP, struct.pack('>5i', index, active, index, tree, node))


def build_tree_group(result, index, group, tree=0, node=0):
    return response(TREE_GROUP_RSP, struct.pack('>6i', index, group, result, index, tree, node))


def build_tree_select(result, index, tree, node, choice, current_tree, current_node):
    return response(TREE_SELECT_RSP, struct.pack('>8i', index, tree, node, choice, result, index, current_tree, current_node))


def build_quest(result, index, quest):
    body = struct.pack('>iii', result, index, quest['updated']) + _count(quest['entries'], 3)
    body += b''.join(struct.pack('>iiQB', *entry) for entry in quest['entries'])
    return response(QUEST_RSP, body + struct.pack('>i', quest['exclusive_count']))


def build_tree_auto(result, index, journey):
    route = journey.get('route', [])
    body = struct.pack('>3i', index, journey.get('group', 0), journey.get('tree', 0)) + _count(route, 50)
    body += struct.pack('>' + 'i' * len(route), *route)
    return response(TREE_AUTO_RSP, body + struct.pack('>4i', result, index, journey.get('tree', 0), journey.get('node', 0)))


def build_chat(index, chat, *, notify=False):
    return response(CHAT_NOTIFY if notify else CHAT_RSP, struct.pack('>2i', index, chat))


def build_chat_option(result, index, chat, option):
    return response(CHAT_OPTION_RSP, struct.pack('>4i', index, chat, option, result))


def build_card_collect(value, *, notify=False):
    return response(CARD_COLLECT_NOTIFY if notify else CARD_COLLECT_RSP, struct.pack('>i', value))


def build_check_name(result, name):
    return response(CHECK_NAME_RSP, struct.pack('>i', result) + _text(name))


def build_name(result, index, name, *, nickname=False):
    return response(NICKNAME_RSP if nickname else NAME_RSP,
                    struct.pack('>ii', result, index) + _text(name))


def build_practice(result, index):
    return response(PRACTICE_RSP, struct.pack('>ii', result, index))


def build_lesson(result, index, lesson):
    return response(LESSON_RSP, struct.pack('>ii', result, index)
                    + lesson_record(lesson))


def build_raise(result, index, container, position, template):
    return response(RAISE_RSP, struct.pack('>5i', result, index, container, position, template))


def build_power_change(index, power_type, previous, current):
    return response(POWER_CHANGE, struct.pack('>iB3i', index, 1, power_type, previous, current))


def build_tour_change(index, previous, current):
    return response(POWER_CHANGE, struct.pack('>iB2i', index, 0, previous, current))


def decode_request(mid, inner, actor):
    body = request_body(mid, inner)
    if struct.unpack_from('>Q', inner, 16)[0] != actor:
        raise ValueError('师妹请求角色不符')
    reader = Reader(body)
    if mid == FASHION_COLLECT_REQ:
        command = dict(container=reader.number('B'), position=reader.number('H'))
    elif mid in (FASHION_CONFIG_REQ, FASHION_SELECT_REQ):
        command = dict(rid=reader.number('Q'), selected=reader.number('B'))
        if mid == FASHION_CONFIG_REQ:
            command['fashions'] = [reader.number('i') for _ in range(35)]
    elif mid == FULL_REQ:
        command = dict(reserved=reader.number('B'))
    elif mid == ADOPT_REQ:
        command = dict(name=reader.string().decode('utf-8'),
                       nickname=reader.string().decode('utf-8'),
                       trend=reader.number('i'), powers=[reader.number('i') for _ in range(2)])
    elif mid in (NAME_REQ, NICKNAME_REQ):
        command = dict(index=reader.number('i'), name=reader.string().decode('utf-8'))
    elif mid == CHECK_NAME_REQ:
        command = dict(name=reader.string().decode('utf-8'))
    elif mid in (SINGLE_REQ, PRACTICE_REQ, ABANDON_REQ, TREE_INFO_REQ, TREE_AUTO_REQ, CHAT_REQ):
        command = dict(index=reader.number('i'))
    elif mid == CHAT_OPTION_REQ:
        command = dict(index=reader.number('i'), chat=reader.number('i'), option=reader.number('i'))
    elif mid == CARD_COLLECT_REQ:
        command = dict(count=reader.number('i'))
    elif mid == TREND_REQ:
        command = dict(index=reader.number('i'), trend=reader.number('i'))
    elif mid == SKILL_PAGE_NAME_REQ:
        command = dict(page=reader.number('B'), name=reader.string().decode('utf-8'))
        _text(command['name'])
    elif mid == TREE_GROUP_REQ:
        command = dict(index=reader.number('i'), group=reader.number('i'))
    elif mid == TREE_SELECT_REQ:
        command = dict(index=reader.number('i'), tree=reader.number('i'), node=reader.number('i'), choice=reader.number('i'))
    elif mid == QUEST_REQ:
        command = dict(index=reader.number('i'), quests=[reader.number('i') for _ in range(3)])
    elif mid == RESET_MODEL_REQ:
        index = reader.number('i')
        model, _ = reader.model()
        command = dict(index=index, model=model, item=reader.number('i'))
    elif mid in (SKILL_LOAD_REQ, SKILL_UNLOAD_REQ, SKILL_UNLOCK_REQ):
        command = dict(index=reader.number('i'), kind=reader.number('i'), slot=reader.number('i'))
        if mid == SKILL_LOAD_REQ:
            command['skill'] = reader.number('i')
    elif mid == SKILL_PAGE_SELECT_REQ:
        command = dict(page=reader.number('B'))
    elif mid == SKILL_UPGRADE_REQ:
        command = dict(skill=reader.number('i'), attempts=reader.number('i'))
    elif mid == SKILL_BREAK_REQ:
        command = dict(skill=reader.number('i'))
    elif mid == LESSON_REQ:
        command = dict(index=reader.number('i'), cy=[reader.number('i') for _ in range(3)],
                       wy=[reader.number('i') for _ in range(3)])
    elif mid in (RAISE_REQ, FEED_REQ):
        command = dict(index=reader.number('i'), container=reader.number('i'), position=reader.number('i'))
    else:
        raise ValueError('未知师妹请求')
    reader.end()
    return command
