"""Original item-call packets for guild and guild-union summon orders."""

import struct

from static.dungeons.team_protocol import response

TRANSPORT_REQ = 0x4F11
TRANSPORT_RSP = 0x4F12
ITEM_USE_RSP = 0x4F13
INVITATION = 0x4F14
INVITATION_COUNT = 0x4F15
ACTOR_INFO = 0x4F16
COOLDOWN_INFO = 0x4F2A

GUILD = 1
GUILD_UNION = 2
ITEMS_BY_TYPE = {GUILD: 9554041, GUILD_UNION: 2490081}
TRANSPORT_BODY = struct.Struct(">BQIQi")
COOLDOWN_ROWS = struct.Struct(">10i")


def decode_transport_request(packet, actor):
    if type(packet) is not bytes or len(packet) != 28 + TRANSPORT_BODY.size:
        raise ValueError("原召集传送请求长度")
    length, outer, reserved, _, owner, selector = struct.unpack_from(">IIIIQI", packet)
    if (length, outer, reserved, owner, selector) != (len(packet), TRANSPORT_REQ, 0, actor, TRANSPORT_REQ):
        raise ValueError("原召集传送请求身份")
    call_type, group, item, caller, map_id = TRANSPORT_BODY.unpack_from(packet, 28)
    if ITEMS_BY_TYPE.get(call_type) != item or not group or not caller or map_id <= 0:
        raise ValueError("原召集传送请求目标")
    return dict(call_type=call_type, group=group, item=item, caller=caller, map_id=map_id)


def transport_result(error, call_type, group, item):
    return response(TRANSPORT_RSP, struct.pack(">iBQI", error, call_type, group, item))


def item_use_result(error, item, call_type, maximum, duration):
    return response(ITEM_USE_RSP, struct.pack(">iIBii", error, item, call_type, maximum, duration))


def invitation(call_type, group, item, caller, name, map_id, *,
               sub_type, sub_data, reject_reply_in_battle):
    raw_name = name.encode("utf-8") + b"\0"
    if len(raw_name) > 32 or b"\0" in raw_name[:-1]:
        raise ValueError("原召集邀请角色名长度或终止符")
    if sub_type not in (0, 1, 2):
        raise ValueError("原召集邀请子类型")
    body = struct.pack(">BQIQI", call_type, group, item, caller, len(raw_name)) + raw_name
    body += struct.pack(">Biii", sub_type, sub_data, map_id, reject_reply_in_battle)
    return response(INVITATION, body)


def invitation_count(call_type, group, item, count, ended):
    return response(INVITATION_COUNT, struct.pack(">BQIiB", call_type, group, item, count, ended))


def _pack_cooldowns(rows):
    return COOLDOWN_ROWS.pack(*(value for on_call, duration in rows for value in (on_call, duration)))


def cooldown_info(rows):
    return response(COOLDOWN_INFO, _pack_cooldowns(rows))


def actor_info(call_type, group, last_transfer, transfer_forbid, cooldown_rows):
    body = struct.pack(">BQii", call_type, group, last_transfer, transfer_forbid)
    return response(ACTOR_INFO, body + _pack_cooldowns(cooldown_rows))
