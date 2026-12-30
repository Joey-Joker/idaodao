"""Guild friendship state and original FamilyBattleViewNormal packets."""
import struct

from build_create_role_probe import cs
from skill_protocol import response

ADD_REQ, ADD_RSP, INQUIRY, ANSWER_REQ, INFO_NFY = range(0x2661, 0x2666)
REMOVE_REQ, REMOVE_RSP = 0x2666, 0x2667
INFO_REQ, INFO_RSP, RESULT_NFY = 0x266f, 0x2670, 0x2677
MUTATIONS = {ADD_REQ: 'friend_request', ANSWER_REQ: 'friend_answer', REMOVE_REQ: 'friend_remove'}
REPLIES = {ADD_REQ: ADD_RSP, REMOVE_REQ: REMOVE_RSP}
AUTH = 1 << 17
DUTIES = frozenset((1, 12))
LIMIT = 3
INQUIRY_SECONDS = 30  # Local lifetime for an unanswered guild inquiry.


def initial():
    return dict(links=[], pending={})


def links(actors, families, own):
    """Peer guild -> current holder of the single bidirectional relation."""
    leader = families[own]['leader']
    related = {peer: leader for peer in actors[leader]['family_friendship']['links'] if peer in families}
    for peer, family in families.items():
        if own in actors[family['leader']]['family_friendship']['links']:
            if peer in related:
                raise ValueError('重复的帮派友好关系')
            related[peer] = family['leader']
    if len(related) > LIMIT:
        raise ValueError('帮派友好关系列表超出原协议容量')
    return related


def active_inquiry(actors, sender, recipient, now):
    row = actors[sender['leader']]['family_friendship']['pending'].get(f'{recipient:016x}')
    return row if row is not None and row['at'] <= now < row['at'] + INQUIRY_SECONDS else None


def validate(data, family, outcomes):
    from social_state import _hex, _id_key, _integer

    if type(data) is not dict or data.keys() != {'links', 'pending'} or (family is None and data != initial()):
        raise ValueError('无效帮派友好关系存档')
    peers, pending = data['links'], data['pending']
    if type(peers) is not list or len(peers) > LIMIT or type(pending) is not dict or len(pending) > 4096:
        raise ValueError('无效帮派友好名单或待答邀请')
    for peer in peers:
        _integer(peer, 1, 2**64-1, 'friend.guild')
    if len(peers) != len(set(peers)) or (family is not None and family['id'] in peers):
        raise ValueError('帮派友好名单重复或含本帮')
    for target, row in pending.items():
        _id_key(target, 'friend.target')
        if int(target, 16) == family['id']:
            raise ValueError('不能邀请本帮成为友帮')
        if type(row) is not dict or row.keys() != {'actor', 'at', 'token'}:
            raise ValueError('无效友好帮派邀请')
        _integer(row['actor'], 1, 2**64-1, 'friend.actor')
        _integer(row['at'], family['created_at'], 2**31-1, 'friend.at')
        _hex(row['token'], 64, 'friend.token')
    if type(outcomes) is not dict or len(outcomes) > 4096:
        raise ValueError('无效友好帮派应答列表')
    for token, agreed in outcomes.items():
        _hex(token, 64, 'friend.result')
        if type(agreed) is not bool:
            raise ValueError('无效友好帮派应答')


def build_info(friends, aiding=(), aided=(), *, notify=False):
    from family_protocol import _family_record
    from family_free_war import build_info as build_wars

    body = (bytes((len(friends),)) + b''.join(_family_record(family) for family in friends)
            + bytes((len(aiding),))
            + b''.join(_family_record(family) + build_wars(*wars)[12:] for family, wars in aiding)
            + bytes((len(aided),)) + b''.join(_family_record(family) for family in aided))
    return response(INFO_NFY if notify else INFO_RSP, body)


def build_inquiry(guild, name):
    return response(INQUIRY, struct.pack('>Q', guild) + cs(name.encode('utf-8')))


def build_reply(mid, error=0):
    if mid == ANSWER_REQ:
        return response(RESULT_NFY, struct.pack('>Bi', not error, error))
    return response(REPLIES[mid], struct.pack('>i', error))
