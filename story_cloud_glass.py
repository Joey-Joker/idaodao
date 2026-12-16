"""琉璃之踪2901：原区域目标与留言机关，公共云城场景。"""
import copy
import hashlib
import json
import math
from pathlib import Path

import entity_protocol as entity
import quest_protocol as quest
from identity_fishing_regions import contains_row
from skill_protocol import request_body


SOURCE = json.loads((Path(__file__).parent / 'static/cloud_glass_sources.json').read_text('utf8'))
MAP, QUEST, DONE = 10046, 2901, 7
ENTITY = SOURCE['entity']['attributes']
SKILL = int(ENTITY['m_nSkillsn'])
DURATION_MS = int(ENTITY['m_nCollectTime'])
RADIUS = int(ENTITY['m_nMaxOpDistance'])


class CloudGlass:
    def __init__(self, quick):
        self.quick = quick
        self.scene = None
        self.entity = None
        self.collecting = None

    def valid(self, row):
        c, state = self.quick.c, self.quick.mall.store.state
        return (row.get('quest') == QUEST and c.scene_ready
                and c.npcs.map_id == c.travel.location['map_id'] == MAP
                and not state.travel['instance'] and not state.travel['pending']
                and state.powers[0][0] > 0)

    def credit(self, index):
        store = self.quick.mall.store
        state = copy.deepcopy(store.state)
        state.story_opening['bits'] |= 1 << index
        store._commit(state)
        return quest.build_events([(1, (QUEST, index, 1, None))])

    def near(self, sample):
        obj = self.entity
        return (sample is not None and sample['position'][3] == obj.layer
                and math.dist(sample['physical_position'], (obj.x, obj.y, obj.z)) <= RADIUS)

    def cancel_collect(self):
        if self.collecting is None:
            return []
        self.collecting = None
        return [entity.build_collect_phase(SKILL, self.quick.mall.actor, self.entity.actor, 0x200)]

    def cancel(self):
        packets = self.cancel_collect()
        if self.entity is not None:
            packets.append(entity.build_leave(self.entity.actor))
        self.scene, self.entity = None, None
        return packets

    def handle(self, mid, inner):
        if mid == 0x17c and self.collecting is not None:
            if int.from_bytes(inner[16:24], 'big') != self.quick.mall.actor or request_body(mid, inner) != b'\0':
                raise ValueError('琉璃留言调查取消请求无效')
            return self.cancel_collect()
        if mid != entity.ACTIVATE_REQ:
            return None
        selected = entity.decode_activate(inner, self.quick.mall.actor)
        if self.entity is None or self.entity.actor not in selected:
            return None
        row = self.quick.mall.store.state.story_opening
        rid = self.entity.actor
        if (selected != (rid,) or not self.valid(row) or self.scene != self.quick.c.npcs.scene
                or row['bits'] != 3 or self.quick.c.movement.moving
                or not self.near(self.quick.c.npcs._refresh_native_position())):
            return [entity.build_activate_notify(rid, self.quick.mall.actor, -1)]
        if self.collecting is not None:
            return []
        self.collecting = self.quick.clock() + DURATION_MS / 1000
        return [entity.build_collect_phase(SKILL, self.quick.mall.actor, rid, 2, DURATION_MS)]

    def poll(self, row):
        if not self.valid(row):
            return self.cancel()
        world = self.quick.c.npcs
        packets = []
        if self.scene is not None and self.scene != world.scene:
            packets.extend(self.cancel())
        bits = row['bits']
        if bits == DONE:
            return [*packets, *self.cancel()]
        self.scene = world.scene
        sample = world._refresh_native_position()
        # 原表没有蓝图时序；按原目标顺序引导，两个区域均不替代机关调查。
        for index, identity in enumerate(('80074', '80099')):
            if bits & (1 << index):
                continue
            a = SOURCE['areas'][identity]
            if (sample is not None and sample['position'][3] == int(a['AlignedLayer'])
                    and contains_row(dict(shape=a['AreaType'], x=int(a['PosX']),
                                          y=int(a['PosY']), radius=int(a['LRange'])), sample['physical_position'])):
                packets.append(self.credit(index))
            return packets
        if self.entity is None:
            a = SOURCE['placement']
            digest = hashlib.sha256(f'cloud-glass:{world.scene}:{self.quick.mall.actor}:{a["instance"]}'.encode()).digest()
            rid = (3 << 48) | int.from_bytes(digest[:6], 'big')
            self.entity = entity.InteractEntity(int(ENTITY['m_nID']), rid, a['instance'], *a['position'], 0,
                layer=a['layer'], direction=math.radians(a['direction']), name=ENTITY['m_szName'],
                owners=(self.quick.mall.actor,))
            packets.append(entity.build_enter(self.entity))
        if self.collecting is None:
            return packets
        if self.quick.c.movement.moving or not self.near(sample):
            return [*packets, *self.cancel_collect()]
        if self.quick.clock() < self.collecting:
            return packets
        rid = self.entity.actor
        # 先持久化计数；失败向上抛出，不能先发成功或抹去待完成事务。
        notice = self.credit(2)
        self.collecting = None
        return [*packets, entity.build_collect_phase(SKILL, self.quick.mall.actor, rid, 0x400),
                entity.build_activate_notify(rid, self.quick.mall.actor, 0), notice, *self.cancel()]
