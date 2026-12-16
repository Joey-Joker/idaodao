"""原势力机关与非采集装饰：原点/条件，真实范围内按原读条时长完成目标。

计时/中断为明确离线服务端策略；不假设客户端BCE已读条，也不自造finish请求。
"""
import hashlib
import json
from pathlib import Path
import time

import entity_protocol as wire
from native_system_chat import build_system_chat
from skill_protocol import request_body

ENTITY_TASKS = {'117': (2430014,), '120': (2430015,), '241': (30502130,),
                '236': (30502124,), '224': (30120268, 30120269), '225': (30120271, 30120270),
                '250': (30120260, 30120261), '257': (30502117, 30502118),
                '239': (30502111, 30502129), '218': (30120253, 30120254, 30120255),
                '229': (30502112, 30502113), '230': (30502114, 30502115),
                '209': (30120216, 30120214), '121': (2430013,),
                '116': (2430003, 2430004), '119': (2430008, 2430009), '122': (2430011, 2430012),
                '115': (2430007,), '118': (2430010,),
                '231': (30502128, 30502121), '232': (30502110, 30502138),
                '227': (30120273, 30120272, 30120274), '258': (30120240, 30502102, 30502105),
                '222': (30120278, 30120280), '265': (30120276, 30120265, 30120266),
                '256': (30502123,), '263': (30502133, 30502134)}
DECORATION_TASKS = {'232': (30502139,), '227': (30120275,), '258': (30502103, 30502104),
                    '263': (30502131, 30502132, 30502142, 30502143)}
VIEW_RADIUS = 20000
# 本地拒绝激活值，非官方取消枚举；原BD7任意非0分支不演成功效果、匹配后清待收标记。
LOCAL_DECLINED_ACTIVATION = -1


def build_services(ordinary):
    services = {}
    for key, entity_ids in (*ENTITY_TASKS.items(), *DECORATION_TASKS.items()):
        single_template = len(ENTITY_TASKS.get(key, ())) + len(DECORATION_TASKS.get(key, ())) == 1
        for entity_id in entity_ids:
            data = json.loads((Path(__file__).resolve().parent / f'static/calendar/resources_force_entity_{entity_id}_catalog.json').read_text('utf-8'))
            places = data['points'] if 'points' in data else (data['point'],)
            for place in places:
                identity = key if single_template and len(places) == 1 else f'{key}.{place["instance_id"]}'
                services[identity] = ForceEntities(ordinary, key, data, place)
    return services


class ForceEntities:
    def __init__(self, ordinary, key, data, place, *, monotonic=time.monotonic):
        self.o, self.mono = ordinary, monotonic
        self.c, self.mall = ordinary.c, ordinary.mall
        self.key = key
        self.data = data
        self.ground_key = f'calendar.entity.{place["instance_id"]}'
        self.cfg, self.place = self.data['entity_raw'], place
        self.collectable = self.cfg['m_bCollectable'] == 'TRUE'
        if self.collectable:
            self.child = self.data['conditions']['referenced_qiaoduan_id']
            self.source_index, = [g['index'] for g in ordinary.tasks[key]['goals']
                                  if g['kind'] == 'QRT_TRIG_ENTITY' and g['target'] == data['entity_id']]
            visible_condition = self.cfg.get('m_szVisibleCondition', '')
            if (self.cfg['m_szCondition'] != f'return IsQuestAccepted({self.child})'
                    or visible_condition not in ('', self.cfg['m_szCondition'])):
                raise ValueError('势力采集机关原条件变化')
            self.requires_accepted_view = bool(visible_condition)
        else:
            self.child = self.source_index = None
            self.requires_accepted_view = False
            # 原空串条件跳过Lua；名称ALWAYS_HIDE不隐藏实体模型。
            if self.cfg['m_bCollectable'] != 'FALSE' or any(
                    self.cfg.get(field, '') for field in ('m_szCondition', 'm_szVisibleCondition')):
                raise ValueError('势力装饰机关原条件变化')
        if self.cfg.get('m_szPreAction', '') or self.cfg.get('m_szPostAction', ''):
            raise ValueError('势力机关原配置条件或事件变化')
        self.duration = int(self.cfg['m_nCollectTime'])
        self.skill = int(self.cfg['m_nSkillsn'])
        self.radius = int(self.cfg['m_nMaxOpDistance'])
        self.context = self.point = self.ground_request = self.pending = None
        self.visible = False
        self.retry_at = 0

    def _scope(self, *, collection=False):
        state = self.mall.store.state
        if (not self.c.scene_ready or state.travel['pending'] is not None or state.travel['instance'] is not None
                or self.c.travel.location['map_id'] != self.data['map_id'] or self.c.npcs.map_id != self.data['map_id']):
            return None
        assignment = state.force_calendar['tasks'].get(self.key)
        if assignment is None or assignment['expires'] <= self.o.clock():
            return None
        if collection and not self.collectable:
            return None
        if not collection and not self.requires_accepted_view:
            return self.c.npcs.scene, assignment['period'], 0
        held = state.force_ordinary['accepted'].get(self.key)
        if held is None or (held['period'], held['expires']) != (assignment['period'], assignment['expires']):
            return None
        child = held['children'][self.o._step(self.key, self.child)]
        if not child['accepted_at'] or child['committed_at']:
            return None
        return self.c.npcs.scene, assignment['period'], child['accepted_at']

    def _sample(self):
        terrain = self.c.npcs.terrain
        return terrain.player_sample(self.c.npcs.scene, self.mall.actor, self.data['map_id']) if terrain else None

    def _near(self, sample, radius):
        # AlignedLayer是地形层；私有场景资格由_scope单独检查，不把原layer1改成0。
        return sample is not None and self.point is not None and sample['position'][3] == self.place['plane'] and sum(
            (a - b) ** 2 for a, b in zip(sample['physical_position'], self.point['position'])) <= radius ** 2

    def _chat(self, text):
        return build_system_chat(text, server_time=int(self.o.clock()))

    def _cooling(self):
        if not self.collectable:
            return False
        held = self.mall.store.state.force_ordinary['accepted'].get(self.key)
        if held is None or held['period'] != self.context[1]:
            return False
        return held['entity_ready_at'].get(str(self.place['instance_id']), 0) > int(self.o.clock() * 1000)

    def cancel(self, text=None):
        if self.pending is None:
            return []
        self.pending = None
        packets = [wire.build_collect_phase(self.skill, self.mall.actor, self.point['rid'], 0x200),
                   wire.build_activate_notify(self.point['rid'], self.mall.actor, LOCAL_DECLINED_ACTIVATION)]
        if text:
            packets.append(self._chat(text))
        return packets

    def observe_casts(self, packets):
        if self.pending is not None and any(len(p) >= 24 and int.from_bytes(p[4:8], 'big') == 0x15f
                and int.from_bytes(p[16:24], 'big') == self.mall.actor
                and int.from_bytes(p[12:16], 'big') != self.skill for p in packets):
            return self.cancel('采集已中断。')
        return []

    def observe_movement(self, movement):
        return self.cancel('移动中断了采集。') if self.pending is not None and movement.moving else []

    def poll_replies(self):
        packets = []
        scope = self._scope()
        if scope != self.context:
            packets += self.cancel()
            if self.visible:
                packets.append(wire.build_leave(self.point['rid']))
            self.context, self.point, self.ground_request = scope, None, None
            self.visible = False
            self.retry_at = 0
        if scope is None:
            return packets
        if self.pending is not None and self._scope(collection=True) != self.pending['scope']:
            packets += self.cancel('任务桥段变化，采集已中断。')
        if self._cooling():
            packets += self.cancel()
            if self.visible:
                packets.append(wire.build_leave(self.point['rid'])); self.visible = False
            return packets
        sample = self._sample()
        if self.ground_request is not None:
            result = self.c.npcs.terrain.take(self.ground_request)
            if result is not None:
                self.ground_request = None
                if result.get('scene', scope[0]) == scope[0]:
                    ground = next((r for r in result['points'] if r['key'] == self.ground_key and r['ok']), None)
                    if ground is not None:
                        digest = hashlib.sha256(f'offline-force-entity:{self.mall.actor}:{self.key}:{self.place["instance_id"]}:{scope}'.encode()).digest()
                        # 本地独立RID空间；原EntityManager按完整u64查，不声称还原官方prefix。
                        self.point = dict(rid=(3 << 48) | int.from_bytes(digest[:6], 'big'),
                            position=(self.place['x'], self.place['y'], int(round(ground['physical_z']))))
                self.retry_at = self.mono() + 1
        if self.point is None:
            if (sample is not None and self.ground_request is None and self.mono() >= self.retry_at
                    and (sample['position'][0] - self.place['x']) ** 2 + (sample['position'][1] - self.place['y']) ** 2 <= VIEW_RADIUS ** 2):
                self.ground_request = self.c.npcs.terrain.request(scope[0], self.mall.actor, self.data['map_id'],
                    [dict(key=self.ground_key, x=self.place['x'], y=self.place['y'], layer=self.place['plane'])], sample['position'][2])
                if self.ground_request is None:
                    self.retry_at = self.mono() + 1
            return packets
        if not self._near(sample, VIEW_RADIUS):
            packets += self.cancel('离开目标后采集已中断。')
            if self.visible:
                packets.append(wire.build_leave(self.point['rid'])); self.visible = False
            return packets
        if not self.visible:
            p = self.point['position']
            # Entity创建器直接消费物理xyz并作地形修z，不套NPC wire-z的缩放。
            packets.append(wire.build_enter(wire.InteractEntity(self.data['entity_id'], self.point['rid'],
                self.place['instance_id'], *p, pos_type=0, layer=self.place['plane'], name=self.cfg['m_szName'], owners=(self.mall.actor,))))
            self.visible = True
        if self.pending is not None:
            if not self._near(sample, self.radius) or self.mall.store.state.powers[0][0] <= 0:
                return [*packets, *self.cancel('采集已中断。')]
            if self.mono() >= self.pending['finish_at']:
                try:
                    updates = self.o.complete_entity(self.child, self.source_index, self.context[1], self.place['instance_id'])
                except (ValueError, OSError) as error:
                    self.o.emit('force_entity_completion_failed', actor=self.mall.actor, reason=str(error))
                    return [*packets, *self.cancel('进度保存失败，请重新采集。' if isinstance(error, OSError) else str(error))]
                self.pending = None
                packets += [wire.build_collect_phase(self.skill, self.mall.actor, self.point['rid'], 0x400),
                    wire.build_activate_notify(self.point['rid'], self.mall.actor, 0), *updates]
        return packets

    def handle_request(self, mid, inner):
        if mid == 0x17c and self.pending is not None:
            if int.from_bytes(inner[16:24], 'big') != self.mall.actor or request_body(mid, inner) != b'\0':
                raise ValueError('采集取消请求角色或字段不符')
            return self.cancel('已停止采集。')
        if mid != wire.ACTIVATE_REQ:
            return None
        entities = wire.decode_activate(inner, self.mall.actor)
        if self.point is None or self.point['rid'] not in entities:
            return None
        if not self.collectable:
            return [wire.build_activate_notify(self.point['rid'], self.mall.actor, LOCAL_DECLINED_ACTIVATION)]
        if (len(entities) != 1 or not self.visible or self._scope() != self.context
                or not self._near(self._sample(), self.radius) or self.mall.store.state.powers[0][0] <= 0):
            return [self._chat('请靠近当前任务目标进行采集。')]
        collection_scope = self._scope(collection=True)
        if collection_scope is None:
            return [wire.build_activate_notify(self.point['rid'], self.mall.actor, LOCAL_DECLINED_ACTIVATION),
                    self._chat('当前任务桥段尚不能采集此目标。')]
        if self.mall.store.state.force_ordinary['accepted'][self.key]['counters'][self.source_index] >= self.o.tasks[self.key]['goals'][self.source_index]['count']:
            return [wire.build_activate_notify(self.point['rid'], self.mall.actor, LOCAL_DECLINED_ACTIVATION),
                    self.o.quick.snapshot(self.mall.store.state)]
        if self._cooling():
            return [wire.build_activate_notify(self.point['rid'], self.mall.actor, LOCAL_DECLINED_ACTIVATION),
                    self._chat('此处刚刚采集过，请等待目标重新出现。')]
        if self.pending is not None:
            return []  # 重发不延长或缩短本次真实读条。
        self.pending = dict(finish_at=self.mono() + self.duration / 1000, scope=collection_scope)
        self.o.emit('force_entity_collection_started', actor=self.mall.actor, entity=self.point['rid'],
                    policy='offline-original-collect-time-owned-range-v1', duration_ms=self.duration)
        return [wire.build_collect_phase(self.skill, self.mall.actor, self.point['rid'], 2, self.duration),
                self._chat(self.cfg['m_szCollectText'])]
