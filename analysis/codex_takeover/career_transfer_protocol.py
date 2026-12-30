"""Original permanent career transfer packets (0x78B5 through 0x78BA)."""
from dataclasses import dataclass
import struct

from build_create_role_probe import Reader
from role_appearance_protocol import decode_avatar
from skill_protocol import request_body, response

START_REQ, START_RSP, INFO_QUERY, INFO_SYNC, CHECK_REQ, CHECK_RSP = range(0x78B5, 0x78BB)
REQUESTS = (START_REQ, INFO_QUERY, CHECK_REQ)
UNLOCK_LIMIT = 10
DUAL_CAREER_REQUESTS = {
    0x78BB: ('>QB', 0x78BC),  # Secondary school selection or reset
    0x78BE: ('>QB', 0x78BF),  # Switch active school
    0x78C1: ('>Q', 0x78C2),   # Unlock another secondary school slot
}


@dataclass(frozen=True)
class TransferRequest:
    uid: int
    actor_id: int
    career: int
    model: bytes
    unlock_ids: tuple[int, ...]


def decode_request(mid, packet):
    body = request_body(mid, packet)
    if mid in (CHECK_REQ, INFO_QUERY):
        if body != bytes(1):
            raise ValueError('Invalid transfer query body')
        return None
    if mid != START_REQ:
        raise ValueError('Unknown career transfer request')
    reader = Reader(body)
    uid, actor, career = (reader.number(t) for t in ('I', 'Q', 'B'))
    model, _ = reader.model()
    count = reader.number('i')
    if not 0 <= count <= UNLOCK_LIMIT:
        raise ValueError('Invalid career transfer unlock count')
    unlocks = tuple(reader.number('i') for _ in range(count))
    reader.end()
    if not actor or not 0 <= career <= 13:
        raise ValueError('Invalid career transfer target')
    return TransferRequest(uid, actor, career, model, unlocks)


def check_result(actor_id, result):
    return response(CHECK_RSP, struct.pack('>iQ', result, actor_id))


def transfer_info(previous_career, last_transfer_time, previous_gender):
    return response(INFO_SYNC, struct.pack('>iii', previous_career, last_transfer_time, previous_gender))


def start_result(actor_id, career, avatar, result):
    decode_avatar(avatar)
    return response(START_RSP, struct.pack('>iQB', result, actor_id, career) + avatar)


def decode_dual_career_request(mid, packet):
    fmt, _ = DUAL_CAREER_REQUESTS[mid]
    body = request_body(mid, packet)
    if len(body) != struct.calcsize(fmt):
        raise ValueError('Invalid dual career request length')
    return struct.unpack(fmt, body)


def dual_career_result(mid, error):
    _, reply = DUAL_CAREER_REQUESTS[mid]
    return response(reply, struct.pack('>i', error))
