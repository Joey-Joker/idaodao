"""多人互动的原配置、房间同步和查询。"""
from dataclasses import dataclass, replace
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import struct
from xml.etree import ElementTree

from fashion_dance_mat import ROOT as DANCE_MAT
from fashion_picnic import TABLE as TEA_TABLE, source as picnic_source
import fashion_small_ensemble as ensemble
import fashion_truth_feather as feather
import fashion_zengyou as zengyou
from skill_protocol import request_body, response

SWING = 20162040
OPERA = 20182790
BELLS = 20201287
DRUMS = 20200803
MOON_SPHERE = 20201284
STAR_SPHERE = 20201281
MOON_BOW = 20201466
MOON_PAVILION = 20201797
MAHJONG_TABLE = 20200918
CANDY = 20200961
TEETERBOARD_COMPETITIVE = 20182624
TEETERBOARD_LEISURE = 20182646
TEETERBOARD_MODES = frozenset((TEETERBOARD_COMPETITIVE, TEETERBOARD_LEISURE))
ROOTS = frozenset((SWING, OPERA, BELLS, DANCE_MAT, DRUMS, MOON_SPHERE, STAR_SPHERE, MOON_BOW, MOON_PAVILION, MAHJONG_TABLE, CANDY, TEA_TABLE, ensemble.ROOT, zengyou.ROOT, feather.ROOT)) | TEETERBOARD_MODES
INVITABLE_ROOTS = frozenset((SWING, OPERA, BELLS, TEA_TABLE, zengyou.ROOT)) | TEETERBOARD_MODES
APPLICABLE_ROOTS = frozenset((DANCE_MAT, DRUMS, MOON_SPHERE, STAR_SPHERE))
VISIBLE_ROOTS = APPLICABLE_ROOTS | {MOON_BOW, MOON_PAVILION, MAHJONG_TABLE, CANDY, ensemble.ROOT, feather.ROOT}
PEER_ROOTS = INVITABLE_ROOTS | VISIBLE_ROOTS
POLICY = 'original multi-interact host slot and lifetime'
INVITE = 0x7AA9
INVITE_REPLY = 0x7AAA
INVITE_NOTIFY = 0x7AAB
APPLY = 0x7AAC
APPLY_REPLY = 0x7AAD
APPLY_NOTIFY = 0x7AAE
AUTHORIZE = 0x7AAF
AUTHORIZE_REPLY = 0x7AB0
AUTHORIZE_NOTIFY = 0x7AB1
QUERY = 0x7AB2
QUERY_REPLY = 0x7AB3
INFO_SYNC = 0x7AB4
CLOSE_SYNC = 0x7AB5
SOURCE = Path(__file__).resolve().parent / 'static/mall/fashion_resources/fashion_multi_interact_rooms.json'
STAR_SOURCE = SOURCE.with_name('fashion_star_sphere_original_actions.json')
MOON_PAVILION_SOURCE = SOURCE.with_name('fashion_moon_pavilion_original.json')


@lru_cache(maxsize=1)
def star_source():
    raw = STAR_SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != 'ecd236fa7aca19ba4bcc899ec659c1da6619f0cccbf29a8617b891a1fb4dfa0f':
        raise ValueError('Original star sphere records changed')
    return json.loads(raw)


@lru_cache(maxsize=1)
def moon_pavilion_source():
    raw = MOON_PAVILION_SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != '0fb84dbe953f9baede705079531b906cef9cabb1633257f303db61a0b9d400dd':
        raise ValueError('Original moon pavilion records changed')
    return json.loads(raw)


@lru_cache(maxsize=1)
def slot_table():
    raw = SOURCE.with_name('MultiInteractSlotTable.xml').read_bytes()
    if hashlib.sha256(raw).hexdigest() != '0c18b51516307fd848a50634472929c455e51d691b526e9ac3aca568b7a66dc0':
        raise ValueError('Original multi-interact slot definitions changed')
    table = ElementTree.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
    return {(int(row.attrib['mInteractId']), int(row.attrib['mSlotId'])):
            (int(row.attrib['mJoinSkillId']), bool(row.get('mInvitationMsg')))
            for row in table.iter('mSlotItems') if row.get('mRoleType') == 'SRT_Player' and row.get('mJoinSkillId')}


@lru_cache(maxsize=1)
def seated_invitation_slots():
    raw = SOURCE.with_name('MultiInteractInvitationTable.xml').read_bytes()
    if hashlib.sha256(raw).hexdigest() != 'dc18753fa0f8cf51d663340b4cfc0169d40c12e071b17e1c0cc93bd06b6e446e':
        raise ValueError('Original multi-interact invitation definitions changed')
    table = ElementTree.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
    return {(int(row.attrib['mInteractId']), int(row.attrib['mHostSlotId'])):
            (int(row.attrib['mDestSlotId']), int(row.attrib['mInvitaitionSkillId']))
            for row in table.iter('mInvitationItems') if row.get('mHostSlotId') in ('1', '2')}


def free_slots(room, spell=None):
    occupied = room.occupants()
    return tuple(slot for (kind, slot), (skill, _) in slot_table().items()
                 if kind == room.kind and not occupied[slot] and (spell is None or spell == skill))


@lru_cache(maxsize=1)
def teeterboard_source():
    raw = SOURCE.with_name('teeterboard_placement_original.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != '67047101243f9d1b2e8fd20ce83c097c0463ec83c16d507c3fc63624b22d2ec8':
        raise ValueError('Original teeterboard placement changed')
    return {int(sid): row for sid, row in json.loads(raw)['rooms'].items()}


@lru_cache(maxsize=1)
def source():
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != '82d4d03ff427e50d06cd15caf5513cdbccae8099ba1d1de920c1ddcf3074d1b1':
        raise ValueError('Original multi-interact room definitions changed')
    return ({int(sid): row for sid, row in json.loads(raw)['rooms'].items()}
            | teeterboard_source() | {STAR_SPHERE: star_source()['room'], MOON_PAVILION: moon_pavilion_source()['room'],
                                      ensemble.ROOT: ensemble.source()['room'], zengyou.ROOT: zengyou.source()['room'],
                                      feather.ROOT: feather.source()['room']})


@lru_cache(maxsize=len(ROOTS))
def material(spell):
    from literal_skill_books import material as books

    data = source()[spell]
    if spell in TEETERBOARD_MODES:
        row = data['root']
        children = (data['panda'],)
    else:
        row = picnic_source()['rows'][str(spell)] if spell == TEA_TABLE else books()['rows'][spell]
        graph = {key: row[key] for key in ('functions', 'selection', 'cdLength', 'behaviorID', 'costMP')}
        encoded = json.dumps(graph, sort_keys=True, separators=(',', ':')).encode()
        if hashlib.sha256(encoded).hexdigest() != data['root_sha256']:
            raise ValueError('Original multi-interact spell changed')
        children = ()
    templates = {}
    for npc in (data['host'], *children):
        births = {int(bid): ms for bid, ms in npc['births'].items()}
        templates[npc['id']] = dict(npc['template'], direction=math.radians(npc['direction_degrees']),
                                    buffs=tuple(births), buff_lifetimes=births,
                                    permanent_buffs=tuple(bid for bid, ms in births.items() if ms == 0))
    return dict(root=row, name=data['name'], parents=(data['host']['id'],), children=tuple(npc['id'] for npc in children),
                lease_ms=data['lease_ms'], templates=templates,
                remove_birth_on_leave=True, policy=POLICY)


@dataclass(frozen=True)
class Room:
    kind: int
    host: int
    master: int
    created: int
    expires: int
    owner_slot: int = 0
    guests: tuple = ()
    npcs: tuple = ()

    @classmethod
    def create(cls, spell, host, master, wall_time):
        data = source()[spell]
        return cls(data['room_type'], host, master, wall_time, wall_time + data['lease_ms'] // 1000)

    def occupants(self):
        slots = [self.host, *([0] * 24)]
        if self.owner_slot:
            slots[self.owner_slot] = self.master
        for actor, slot in self.guests:
            slots[slot] = actor
        for actor, slot in self.npcs:
            slots[slot] = actor
        return slots

    def slot_of(self, actor):
        return self.owner_slot if actor == self.master else dict(self.guests).get(actor, 0)

    def seat(self, actor, slot):
        if actor == self.master:
            return replace(self, owner_slot=slot)
        guests = {other: occupied for other, occupied in self.guests if other != actor}
        if slot:
            guests[actor] = slot
        return replace(self, guests=tuple(guests.items()))

    def body(self):
        # 3947820 / 3947AA0: type, host, master, fixed 25 slots, expire/join/start, 4 flags.
        slots = self.occupants()
        return struct.pack('>I27Q3i4B', self.kind, self.host, self.master, *slots,
                           self.expires, sum(bool(actor) for actor in slots[1:]), self.created, 0, 0, 0, 0)

    def sync(self):
        return response(INFO_SYNC, self.body())

    def query_reply(self):
        return response(QUERY_REPLY, struct.pack('>i', 0) + self.body())

    def close(self):
        # 3973610 / 1D36000: the host RID is the room key consumed by 2839040.
        return response(CLOSE_SYNC, struct.pack('>IQQ', self.kind, self.host, self.master))


def request_host(mid, packet):
    payload = request_body(mid, packet)
    if len(payload) != 8:
        raise ValueError('Original multi-interact query host RID required')
    return int.from_bytes(payload, 'big')


def query_host(packet):
    return request_host(QUERY, packet)


def invite_fields(packet):
    # 38EE8B0 / 3CB1240: host RID, invitee RID, slot ID.
    body = request_body(INVITE, packet)
    if len(body) != 20:
        raise ValueError('Original multi-interact invite requires host, invitee and slot')
    return struct.unpack('>QQi', body)


def invite_reply(invitee, *, result):
    # 3B59EB0: iRet precedes ullInvitee_rid.
    return response(INVITE_REPLY, struct.pack('>iQ', result, invitee))


def invite_notify(room, slot, map_id, position, *, inviter):
    # 3CB1370 / 3CB1480: inviter RID, slot, room, map and native position.
    return response(INVITE_NOTIFY, struct.pack('>QI', inviter, slot) + room.body()
                    + struct.pack('>IiiiB', map_id, *position))


def authorization_fields(packet):
    # 3CB1AB0: ullHost_rid, ullInvitee_rid.
    body = request_body(AUTHORIZE, packet)
    if len(body) != 16:
        raise ValueError('Original authorization requires host and applicant')
    return struct.unpack('>QQ', body)


def apply_reply(result):
    return response(APPLY_REPLY, struct.pack('>i', result))


def apply_notify(host, applicant):
    # 3CB1A20: ullHost_rid, ullApplyer_rid.
    return response(APPLY_NOTIFY, struct.pack('>QQ', host, applicant))


def authorize_reply(applicant, result):
    return response(AUTHORIZE_REPLY, struct.pack('>iQ', result, applicant))


def authorize_notify(room):
    # 3CB1B40 / 1D35F40: ullInviter_rid followed by native room info.
    return response(AUTHORIZE_NOTIFY, struct.pack('>Q', room.master) + room.body())
