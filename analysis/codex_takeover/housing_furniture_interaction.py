"""Native one-player interactions for placed furniture in the owner's room."""

from functools import cache
from hashlib import sha256
import json
from math import atan2, dist, isfinite, radians
import struct

from fashion_multi_interact import QUERY, Room, request_host
from housing_placement_protocol import INTERACT_CREATE, furniture_interact_reply, furniture_interact_sync
from housing_sumeru_placement import SOURCE, ENTITY_NOT_FOUND, NOT_LOADED, placed_entity, resources
from native_buff_protocol import BUFF_REMOVE_REQUEST, build_buff_add, build_buff_remove, decode_buff_remove_request
from native_purchase_store import PurchaseError, transaction_lock
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from skill_protocol import build_cast_visual_probe, decode_cast_request, request_body
from skill_support import build_cast_failure


INVALID_INTERACT_TYPE = -7811214
RESTRICTED = -120008
# The compiled OnLeaveAction and BornEvent supply these Buff IDs.
SLOT_BUFFS = {306: 310124, 307: 310124, 324: 310136, 325: 310137}
NPC_NAMES = {223726: '研星', 223727: '研月', 223751: '桃源踢球', 223752: '桃源吃瓜'}
NPC_BIRTH_BUFFS = (310051, 170417)
SPHERE_BIRTH_BUFF = 401386
DRESSER_SOURCE = SOURCE.with_name('sumeru_dresser_interaction_original_20261120.json')


@cache
def interactions():
    source = json.loads(SOURCE.read_bytes())
    result = {}
    for tid, data in source['native_interactions'].items():
        cfg = data['configuration']
        npc, player = data['slots']
        kind = int(cfg['mId'])
        tid = int(tid)
        entry_skill = int(source['placeables'][str(tid)]['original_attributes']['iEntrySkillId'])
        result[tid] = {
            'kind': kind, 'npc': int(npc['mSlotNpcId']), 'npc_heading': radians(int(npc['mSlotNpcDir'])),
            'entry_skill': entry_skill, 'request_skill': int(cfg['mClientJoinSkill']),
            'join_skill': int(player['mJoinSkillId']), 'seconds': int(cfg['mActiveTime']),
            'radius': int(cfg['mInteractSkillDis']), 'buff': SLOT_BUFFS[kind],
            'birth_buffs': NPC_BIRTH_BUFFS + ((SPHERE_BIRTH_BUFF,) if kind in (306,307) else ()),
            'npc_name': NPC_NAMES[int(npc['mSlotNpcId'])],
        }
    dresser = json.loads(DRESSER_SOURCE.read_bytes())
    seat = dresser['runtime']
    chair = dict(seat, npc_heading=radians(seat['npc_heading_degrees']), npc_name=dresser['npc']['szName'])
    for tid, placeable in resources()[1].items():
        if placeable['original_attributes'].get('iEntrySkillId') == str(seat['entry_skill']):
            result[tid] = chair
    return result


@cache
def action_skills():
    return {row[key]: key for row in interactions().values()
            for key in ('entry_skill','request_skill','leave_skill') if key in row}


class FurnitureInteraction:
    def __init__(self, housing):
        self.housing = housing
        self.store = housing.store
        self.actor = housing.mall.actor
        self.room = None
        self.entity = None
        self.serial = 0

    def _usable(self, travel, placement, definition):
        if (not self.housing._owned_room_is_loaded() or self.store.state.travel['pending']
                or self.store.state.powers[0][0] <= 0):
            return False
        if 'body_types' in definition and int(travel.role['model'][:8],16) not in definition['body_types']:
            return False
        pos = travel.current_location()
        return dist((pos['x'],pos['y'],pos['z']), placement.position) <= definition['radius']

    def clear(self, *, flow=0, direction=None):
        if self.room is None:
            return []
        room, data = self.room, self.definition
        packets = [room.close(), furniture_interact_sync(self.entity,0)]
        if room.owner_slot:
            if 'leave_skill' in data:
                packets.insert(0,build_cast_visual_probe(data['leave_skill'],self.actor,flow,routine=0x101,
                                                         caster_direction=direction,target=self.actor))
            packets.append(build_buff_remove(self.actor,data['buff'],self.buff_serial))
        packets.extend(build_buff_remove(room.host,buff,index)
                       for index,buff in enumerate(data['birth_buffs'],1))
        packets.append(build_npc_leave(room.host))
        self.room = self.entity = None
        return packets

    def poll(self, travel):
        if self.room is None:
            return []
        placement = placed_entity(self.store.state,self.entity)
        if (self.store.mono_clock() >= self.until or placement is None
                or not self._usable(travel,placement,self.definition)):
            return self.clear()
        return []

    @property
    def protected_entity(self):
        return self.entity if self.room is not None and self.store.mono_clock() < self.until else None

    def _start(self, entity, travel):
        prefix = self.poll(travel)
        with transaction_lock(self.store):
            try:
                self.store.assert_current_save()
            except PurchaseError:
                return [*prefix,furniture_interact_reply(entity,error=NOT_LOADED)]
            placement = placed_entity(self.store.state,entity)
            if not self.housing._owned_room_is_loaded():
                return [*prefix,furniture_interact_reply(entity,error=NOT_LOADED)]
            if placement is None:
                return [*prefix,furniture_interact_reply(entity,error=ENTITY_NOT_FOUND)]
            definition = interactions().get(placement.template)
            if definition is None:
                return [*prefix,furniture_interact_reply(entity,error=INVALID_INTERACT_TYPE)]
            if not self._usable(travel,placement,definition):
                return [*prefix,furniture_interact_reply(entity,error=RESTRICTED)]
            if entity == self.entity:
                return [*prefix,furniture_interact_reply(entity)]
            serial = self.serial + 1
            key = f'furniture:{self.housing.nonce}:{entity}:{serial}'.encode()
            host = (2 << 48) | int.from_bytes(sha256(key).digest()[:6],'big')
            npc = definition['npc']
            x,y,z,w = placement.rotation
            yaw = atan2(2*(w*z+x*y),1-2*(y*y+z*z))
            point = tuple(round(v) for v in placement.position)
            spawn = build_npc_spawn(NpcSpawn(host,npc,*point,name=definition['npc_name'],
                    direction=yaw+definition['npc_heading'],level=100,hp=(2000,2000),
                    camp=10,nature=3,lord_rid=self.actor))
            now = int(self.store.wall_clock())
            room = Room(definition['kind'],host,self.actor,now,now+definition['seconds'])
            births = [build_buff_add(host,buff,host,index,0,run_forever=True)
                      for index,buff in enumerate(definition['birth_buffs'],1)]
            prefix.extend(self.clear())
            self.serial, self.entity, self.room, self.definition = serial, entity, room, definition
            self.until = self.store.mono_clock()+definition['seconds']
            self.buff_serial = 0x53000000 | (serial & 0x00ffffff)
            return [*prefix,spawn,*births,furniture_interact_sync(entity,host),room.sync(),
                    furniture_interact_reply(entity)]

    def _cast(self, inner, travel, spell):
        if int.from_bytes(inner[16:24],'big') != self.actor:
            return []
        try:
            req = decode_cast_request(inner)
        except ValueError:
            return []
        prefix = self.poll(travel)
        target = int(req['target_raw'],16) if req['target_type'] in (1,5) else 0
        target = target or req['selected_target_id']
        flow = req['request_flow']
        action = action_skills()[spell]
        direction = req['caster_direction']
        if not isfinite(direction):
            return [*prefix,build_cast_failure(spell,flow)]
        if action == 'entry_skill':
            placement = placed_entity(self.store.state,target)
            definition = interactions().get(placement.template) if placement is not None else None
            if definition is not None and definition['entry_skill'] == spell and self._usable(travel,placement,definition):
                return [*prefix,build_cast_visual_probe(spell,self.actor,flow,routine=0x101,
                                                       caster_direction=direction,target=target)]
            return [*prefix,build_cast_failure(spell,flow)]
        room = self.room
        if (room is None or spell != self.definition.get(action)
                or target not in (0,self.entity,room.host,self.actor)):
            return [*prefix,build_cast_failure(spell,flow)]
        if action == 'leave_skill':
            if not room.owner_slot:
                return [*prefix,build_cast_failure(spell,flow)]
            return [*prefix,*self.clear(flow=flow,direction=direction)]
        if room.owner_slot:
            return [*prefix,room.sync()]
        remaining = max(1, round((self.until-self.store.mono_clock())*1000))
        data = self.definition
        visual = build_cast_visual_probe(data['join_skill'],self.actor,flow,routine=0x101,
                                         caster_direction=direction,target=room.host)
        if 'statuses' in data:
            buff = build_buff_add(self.actor,data['buff'],room.host,self.buff_serial,0,
                                  statuses=data['statuses'],run_forever=True)
        else:
            buff = build_buff_add(self.actor,data['buff'],self.actor,self.buff_serial,remaining)
        self.room = room.seat(self.actor,1)
        return [*prefix,visual,buff,self.room.sync()]

    def handle_request(self, mid, inner, travel):
        if mid == 0x172 and len(inner) >= 39:
            spell = int.from_bytes(inner[32:36],'big')
            if spell in action_skills():
                return self._cast(inner,travel,spell)
        if mid not in (INTERACT_CREATE, QUERY, BUFF_REMOVE_REQUEST):
            return None
        if mid != INTERACT_CREATE and self.room is None:
            return None
        if int.from_bytes(inner[16:24],'big') != self.actor:
            return []
        try:
            if mid == BUFF_REMOVE_REQUEST:
                buff, instance, _ = decode_buff_remove_request(inner)
                if self.room.owner_slot and (buff,instance) == (self.definition['buff'],self.buff_serial):
                    return self.clear()
                return None
            rid = request_host(mid,inner)
        except ValueError:
            return []
        if mid == INTERACT_CREATE:
            return self._start(rid,travel)
        if rid != self.room.host:
            return None
        prefix = self.poll(travel)
        return [*prefix,*([self.room.query_reply()] if self.room else [])]
