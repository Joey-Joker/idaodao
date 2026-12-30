"""唤莲 20200716 的原载具配置、场景消息和登乘同步。"""

import math
import struct
from functools import lru_cache

from common_motion_protocol import append_events, build_create_air_event
from skill_protocol import build_cast_visual_probe, response

ROOT = 20200716
NAME = '唤莲'
POLICY = 'original-lotus-aircraft-scene'
AIR_ENTER = 0x77ED
AIR_LEAVE = 0x77EE
TAKE_SEAT_REQUEST = 0x77F3
TAKE_SEAT_RESULT = 0x77F4
GETIN_REQUEST = 0x77F5
GETIN_RESULT = 0x77F6
GETIN_ASK = 0x77F7
GETIN_ANSWER = 0x77F8
GETIN_ANSWER_RESULT = 0x77F9
INVITE_REQUEST = 0x77FA
INVITE_RESULT = 0x77FB
INVITE_ASK = 0x77FC
INVITE_ANSWER = 0x77FD
INVITE_ANSWER_RESULT = 0x77FE
FIREWORK_REQUEST = 0x77FF
FIREWORK_RESULT = 0x7800
FIREWORK_NOTIFY = 0x7801
ENERGY_NOTIFY = 0x7802
ACTION_REQUEST = 0x7803
ACTION_RESULT = 0x7804
SLOT_ACTION_NOTIFY = 0x7805
LEAVE_SEAT_REQUEST = 0x6F7F
LEAVE_SEAT_RESULT = 0x6F80
SHIP_SEAT_NOTIFY = 0x6F81
GETON_REQUEST = 0x780D
GETON_RESULT = 0x780E
BLAST_SYNC = 0x780F
GETOFF_REQUEST = 0x6534
SYNC_GETON = 0x6536
SYNC_GETOFF = 0x6537
SYNC_SEAT = 0x6548

# AircraftConfigTable / m_iID=8
CONFIG = 8
VEHICLE_TYPE_ID = 12
BIRTH_HEIGHT = 500
ENERGY = 100_000_000
HALF_WIDTH = 1150
HEIGHT = 1000
GETOFF_SKILL = 20164120

# Config8 slots 1/2 use the actor-only 1123571 action table, with two action skills.
SOLO_SEATS = frozenset((1, 2))
SOLO_ACTIONS = frozenset((1, 2))
# Slot 3 declares 1123572, which has one instant action, 20200732.
NPC_SEAT_ACTION = (3, 1)
DUET_SEAT = 5
RELEASE_SEAT = -1


@lru_cache(maxsize=1)
def material():
    from literal_skill_books import material as book_material

    return dict(root=book_material()['rows'][ROOT], name=NAME, policy=POLICY)


def birth_position(sample, height=BIRTH_HEIGHT):
    x, y, _, layer = sample['position']
    z = math.trunc((sample['physical_position'][2] + height) / sample['z_factor'])
    if not -2**31 <= z < 2**31:
        raise ValueError('载具的出生高度超出场景范围')
    return x, y, z, layer


def near(group, sample):
    x, y, z, layer = group['position']
    px, py, pz = sample['physical_position']
    return (sample['position'][3] == layer and math.hypot(px-x, py-y) <= group.get('half_width', HALF_WIDTH)
            and abs(pz-z*group['z_factor']) <= HEIGHT)


def enter(aircraft, creator, position, direction, *, config=CONFIG, energy=ENERGY):
    """3BD59E0 读取基础资料、移动快照和空成员分支。"""
    basic = struct.pack('>QIQQIii', aircraft, config, creator, 0, energy, 0, 0)
    move = struct.pack('>iiiBifiiifffffQ', *position, 0, 0., 0, 0, 0,
                       direction, 0., 0., 0., 0., 0)
    return response(AIR_ENTER, basic + move + b'\x00\x00')


def leave(aircraft):
    return response(AIR_LEAVE, struct.pack('>Q', aircraft))


def energy_notify(aircraft, energy):
    return response(ENERGY_NOTIFY, struct.pack('>Qi', aircraft, energy))


def blast_sync(aircraft, enabled):
    """3BD83CF -> 38F6BB0，载具RID及原加速档位。"""
    return response(BLAST_SYNC,struct.pack('>Qi',aircraft,int(enabled)))


def cast_result(creator, flow, *, spell=ROOT, direction=None):
    packet = build_cast_visual_probe(spell, creator, flow, routine=1, caster_direction=direction)
    return append_events(packet, [build_create_air_event(creator, 0)])


def geton_result(aircraft, result):
    return response(GETON_RESULT, struct.pack('>QI', aircraft, result & 0xffffffff))


def getin_result(aircraft, result):
    return response(GETIN_RESULT, struct.pack('>QI', aircraft, result & 0xffffffff))


def getin_ask(applicant):
    return response(GETIN_ASK, struct.pack('>Q', applicant))


def getin_answer_result(owner, agreed, result):
    return response(GETIN_ANSWER_RESULT, struct.pack('>QII', owner, agreed, result & 0xffffffff))


def invite_result(guest, result):
    return response(INVITE_RESULT, struct.pack('>QI', guest, result & 0xffffffff))


def invite_ask(owner):
    return response(INVITE_ASK, struct.pack('>Q', owner))


def invite_answer_result(guest, agreed, result):
    return response(INVITE_ANSWER_RESULT, struct.pack('>QII', guest, agreed, result & 0xffffffff))


def seat_result(aircraft, seat, action, result):
    """stTake_seat_rsp: 原载具RID、座位、动作槽和状态。"""
    return response(TAKE_SEAT_RESULT, struct.pack('>QiiI', aircraft, seat, action, result & 0xffffffff))


def leave_seat_result(result):
    return response(LEAVE_SEAT_RESULT, struct.pack('>I', result & 0xffffffff))


def ship_seat_notify(aircraft, actor, seat):
    # stShip_op_bc: tag 0 takes the seat, tag 1 releases the actor.
    if seat is None:
        return response(SHIP_SEAT_NOTIFY, struct.pack('>BQQ', 1, aircraft, actor))
    return response(SHIP_SEAT_NOTIFY, struct.pack('>BQQii', 0, aircraft, actor, *seat))

def seat_sync(aircraft, actor, previous, current, *, vehicle=VEHICLE_TYPE_ID):
    """6536 binds a rider, while the 6548 delta updates that rider's attached slot."""
    return response(SYNC_SEAT, struct.pack('>IQBQiiii', vehicle, aircraft, 1, actor,
                    *(previous or (RELEASE_SEAT, 0)), *(current or (RELEASE_SEAT, 0))))


def action_result(fields, result):
    return response(ACTION_RESULT, struct.pack('>iiiiQiiI', *fields, result & 0xffffffff))


def firework_result(position, slot, result):
    return response(FIREWORK_RESULT, struct.pack('>iiI', position, slot, result & 0xffffffff))


def firework_notify(aircraft, actor, position, slot):
    return response(FIREWORK_NOTIFY, struct.pack('>QQii', aircraft, actor, position, slot))


def action_notify(aircraft, actor, fields):
    return response(SLOT_ACTION_NOTIFY, struct.pack('>QQiiiiQii', aircraft, actor, *fields))


def npc_seat_action(aircraft, actor):
    """1DC730A selects the authored action and NPCs by aircraft and slot."""
    seat, action = NPC_SEAT_ACTION
    return action_notify(aircraft, actor, (action, 2, 0, seat, 0, 0, 0))


def board(aircraft, actor, *, vehicle=VEHICLE_TYPE_ID, seat=-1):
    # 3755CCE handles the free boarding branch when no seat index is selected.
    return response(SYNC_GETON, struct.pack('>IQBQii', vehicle, aircraft, 1, actor, seat, 0))


def getoff(aircraft, actor, *, vehicle=VEHICLE_TYPE_ID):
    return response(SYNC_GETOFF, struct.pack('>IQBQ', vehicle, aircraft, 1, actor))
