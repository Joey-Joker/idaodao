"""金兰谱的原 0x552a 至 0x5545 消息。"""

import struct

from skill_protocol import response


DATA_SYNC = 0x552A
QUERY_FRIENDS = 0x552B
QUERY_RESULT = 0x552C
CREATE = 0x552D
INVITED = 0x552E
ANSWER = 0x552F
ANSWER_RESULT = 0x5530
ANSWERED = 0x5531
CREATE_RESULT = 0x5532
CREATED = 0x5545
MAX_CANDIDATES = 200
MAX_GROUPS = 3
MIN_MEMBERS = 3
MAX_MEMBERS = 15
NAME_BYTES = 21
EMPTY_CSTRING = b'\0\0\0\1\0'


def _cstring(name):
    raw = name.encode('utf-8') + b'\0'
    return struct.pack('>I', len(raw)) + raw


def decode_query(body):
    if len(body) < 12:
        raise ValueError('金兰好友查询长度无效')
    target, count = struct.unpack_from('>Qi', body)
    if not 0 <= count <= MAX_CANDIDATES or len(body) != 12 + count * 8:
        raise ValueError('金兰好友查询人数无效')
    return target, struct.unpack_from(f'>{count}Q', body, 12)


def query_result(target, actors, *, error=0):
    return response(QUERY_RESULT, struct.pack('>Qii', target, error, len(actors)) +
                    struct.pack(f'>{len(actors)}Q', *actors))


def decode_create(body):
    if len(body) < 26:
        raise ValueError('金兰谱名称缺失')
    first, second, icon, size = struct.unpack_from('>QQiI', body)
    name = body[24:]
    if not 2 <= size <= NAME_BYTES + 1 or len(name) != size or name[-1] or b'\0' in name[:-1] or icon < 0:
        raise ValueError('金兰谱名称或图标无效')
    return first, second, icon, name[:-1].decode('utf-8')


def invited(inviter, first, second, icon, name):
    return response(INVITED, struct.pack('>QQQi', inviter, first, second, icon) + _cstring(name))


def answer_result(inviter, accepted, *, error=0):
    return response(ANSWER_RESULT, struct.pack('>QBi', inviter, accepted, error))


def answered(inviter, name, actor, accepted):
    return response(ANSWERED, struct.pack('>Q', inviter) + _cstring(name) + struct.pack('>QB', actor, accepted))


def create_result(inviter, first, second, icon, name, *, error=0):
    return response(CREATE_RESULT, struct.pack('>QQQi', inviter, first, second, icon) + _cstring(name) + struct.pack('>i', error))


def _group(gid, group):
    # stJinlan: ullRid, iIcon, szSlogan, szName, iLv, ullExp, iMb_count.
    body = struct.pack('>Qi', int(gid, 16), group['icon']) + EMPTY_CSTRING + _cstring(group['name'])
    body += struct.pack('>iQi', group['level'], 0, len(group['members']))
    body += b''.join(struct.pack('>Qii', actor, 0, 0) + EMPTY_CSTRING * 7 + bytes(4) for actor in group['members'])
    return body + bytes(24)  # Six remaining stJinlan integers.


def created(gid, group):
    return response(CREATED, _group(gid, group))


def data_sync(groups):
    rows = b''.join(_group(gid, group) + EMPTY_CSTRING for gid, group in sorted(groups.items()))
    return response(DATA_SYNC, struct.pack('>i', len(groups)) + rows + bytes(4))  # iQuest_count
