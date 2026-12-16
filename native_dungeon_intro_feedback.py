"""Strict original native ESC camera-skip uplink, no gameplay mutation.

Sender: client 0x2560350..0x2560418, codec 0x3A2C9F0 (5*i32,2*u64).
This is not dungeon exit or boss completion. The owner must also have an active
intro lease in the exact native actor/instance/scene before accepting it.
"""
import struct


def decode_camera_skip(data, actor, logic_id, *, skip_id=0):
    if type(actor) is not int or not 0 < actor < 2**64:
        raise ValueError('Exact current actor required')
    if type(logic_id) is not int or not 0 < logic_id < 2**31:
        raise ValueError('Exact current original event identity required')
    if type(skip_id) is not int or not 0 <= skip_id < 2**31:
        raise ValueError('Bound original camera skip identity required')
    if type(data) is not bytes or len(data) != 64:
        raise ValueError('Original camera skip request length')
    length, outer, zero, tick, rid, selector = struct.unpack_from('>IIIIQI', data)
    if (length, outer, zero, rid, selector) != (64, 0x138e, 0, actor, 0x138e):
        raise ValueError('Original camera skip identity/selector')
    fields = struct.unpack_from('>5i2Q', data, 28)
    if fields != (1, logic_id, 0, 0x400, skip_id, 0, 0):
        raise ValueError('Unsupported designer event; not the bound camera skip')
    return dict(logic_type=1, logic_id=logic_id, request=0,
                event_type=0x400, skip_id=skip_id, big_param1=0, big_param2=0,
                tick=tick, source='native_ESC_camera_skip_2560350')
