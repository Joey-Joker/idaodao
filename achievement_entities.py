"""按原点位、身份条件与读条恢复游历拾趣。"""
from copy import deepcopy
from functools import cache
import hashlib
import json
import math
from pathlib import Path

import entity_protocol as wire
from achievement_catalog import catalog
from achievement_events import learned_identities, record
from native_purchase_store import PurchaseError, transaction_lock
from native_system_chat import build_system_chat
from native_world_npcs import VIEW_RADIUS
from skill_protocol import request_body


@cache
def resources():
    data = json.loads((Path(__file__).with_name('static') / 'achievements/entity_conditions.json').read_bytes())
    if data['schema'] != 'original-achievement-entities-v1':
        raise ValueError('原拾趣实体目录版本错误')
    rows = {}
    for key, entry in data['rows'].items():
        raw = entry['attributes']
        if 'm_nAchvReqID' not in raw:
            continue
        aid, rid = int(raw['m_nAchvID']), int(raw['m_nAchvReqID'])
        expected = (f'if IsAchvReqComplete({aid},{rid}) then LuaSetErrorCode(-55038) return false else '
                    'if CheckActorMinLevel(20) then return (ActorHasIdentity (2)  or ActorHasIdentity (1)) '
                    'else return false end end')
        req = catalog()['requirements'][str(rid)]
        if (raw['m_szCondition'] != expected or raw['m_bCollectable'] != 'TRUE'
                or any(raw.get(field,'') for field in ('m_szVisibleCondition','m_szPreAction','m_szPostAction'))
                or req['eAchvReqType'] != 148 or req['iAchvReqParam1'] != int(key)):
            raise ValueError('原拾趣实体条件或成就关联发生变化')
        # 原实体表仍含8条已从成就定义移除的条件，完成资格由当前目录统一判断。
        rows[int(key)] = dict(template=int(key), requirement=rid, name=raw['m_szName'],
                              skill=int(raw['m_nSkillsn']), duration=int(raw['m_nCollectTime']),
                              radius=int(raw['m_nMaxOpDistance']))
    maps = {int(mid): [dict(template=int(point['TypeId']), instance=int(point['InstanceID']),
                           x=int(point['PosX']), y=int(point['PosY']), z=int(point['PosZ']),
                           layer=int(point['AlignedLayer']), direction=math.radians(int(point['Direction'])))
                      for point in world['points'] if int(point['TypeId']) in rows]
            for mid, world in data['maps'].items()}
    return rows, maps


class ExplorationEntities:
    def __init__(self, coordinator, emit):
        self.c, self.emit = coordinator, emit
        self.store = coordinator.active[2].store
        self.clock = coordinator.npcs.clock
        self.rows, self.maps = resources()
        self.scope = None
        self.points = {}
        self.ground = {}
        self.visible = {}
        self.ground_request = None
        self.pending = None

    def _scope(self):
        c, state = self.c, self.store.state
        mid = c.travel.location['map_id']
        if (not c.scene_ready or state.travel['pending'] is not None or state.travel['instance'] is not None
                or mid != c.npcs.map_id or mid not in self.maps):
            return None
        return c.npcs.scene, mid

    def _allowed(self, point):
        state = self.store.state
        return (self.c.role['level'] >= 20
                and bool(learned_identities(state) & {1,2})
                and not state.achievements.get('counters',{}).get(str(self.rows[point['template']]['requirement']),0))

    def _near(self, point, sample):
        return (sample is not None and sample['position'][3] == point['layer']
                and math.dist(sample['physical_position'],
                              (point['x'],point['y'],self.ground[point['instance']]))
                    <= self.rows[point['template']]['radius'])

    def cancel(self):
        if self.pending is None:
            return []
        rid, _ = self.pending
        point = self.points[rid]
        self.pending = None
        return [wire.build_collect_phase(self.rows[point['template']]['skill'],self.store.actor,rid,0x200),
                wire.build_activate_notify(rid,self.store.actor,-1)]

    def observe_movement(self, movement):
        return self.cancel() if movement.moving else []

    def observe_casts(self, packets):
        if self.pending is not None and any(len(p) >= 24 and int.from_bytes(p[4:8],'big') == 0x15f
                and int.from_bytes(p[16:24],'big') == self.store.actor
                and int.from_bytes(p[12:16],'big') != self.rows[self.points[self.pending[0]]['template']]['skill']
                for p in packets):
            return self.cancel()
        return []

    def poll(self):
        scope = self._scope()
        packets = []
        if scope != self.scope:
            packets.extend(self.cancel())
            packets.extend(wire.build_leave(rid) for rid in self.visible)
            self.scope, self.visible, self.ground, self.points = scope, {}, {}, {}
            self.ground_request = None
            if scope is not None:
                for point in self.maps[scope[1]]:
                    digest = hashlib.sha256(f'achievement.entity:{self.store.actor}:{scope}:{point["instance"]}'.encode()).digest()
                    self.points[(3 << 48) | int.from_bytes(digest[:6],'big')] = point
        if scope is None:
            return packets
        terrain = self.c.npcs.terrain
        sample = self.c.npcs._refresh_native_position()
        if self.ground_request is not None:
            result = terrain.take(self.ground_request)
            if result is not None:
                self.ground_request = None
                if result.get('scene',scope[0]) == scope[0]:
                    self.ground.update((int(row['key']),round(row['physical_z'])) for row in result['points'] if row['ok'])
        if self.pending is not None:
            rid, deadline = self.pending
            point = self.points[rid]
            if (not self._allowed(point) or not self._near(point,sample)
                    or self.store.state.powers[0][0] <= 0 or self.c.movement.moving):
                packets.extend(self.cancel())
            elif self.clock() >= deadline:
                try:
                    with transaction_lock(self.store):
                        self.store.assert_current_save()
                        if not self._allowed(point):
                            return [*packets,*self.cancel()]
                        proposed = deepcopy(self.store.state)
                        record(proposed,148,(point['template'],))
                        self.store._commit(proposed)
                except (OSError,PurchaseError) as error:
                    self.emit('achievement_entity_save_failed',actor=self.store.actor,reason=str(error))
                    return [*packets,*self.cancel(),build_system_chat('拾趣保存失败，请重新采集。',server_time=int(self.store.wall_clock()))]
                self.pending = None
                packets.extend((wire.build_collect_phase(self.rows[point['template']]['skill'],self.store.actor,rid,0x400),
                                wire.build_activate_notify(rid,self.store.actor,0)))
        if sample is None:
            packets.extend(wire.build_leave(rid) for rid in self.visible)
            self.visible = {}
            return packets
        x,y,_ = sample['physical_position']
        nearby = {rid:point for rid,point in self.points.items()
                  if point['layer'] == sample['position'][3] and (point['x']-x)**2+(point['y']-y)**2 <= VIEW_RADIUS**2}
        wanted = {rid:point for rid,point in nearby.items() if point['instance'] in self.ground}
        packets.extend(wire.build_leave(rid) for rid in self.visible.keys()-wanted.keys())
        for rid in wanted.keys()-self.visible.keys():
            point = wanted[rid]
            packets.append(wire.build_enter(wire.InteractEntity(point['template'],rid,point['instance'],
                point['x'],point['y'],self.ground[point['instance']],0,layer=point['layer'],
                direction=point['direction'],name=self.rows[point['template']]['name'],owners=(self.store.actor,))))
        self.visible = wanted
        missing = [dict(key=str(point['instance']),x=point['x'],y=point['y'],layer=point['layer'])
                   for point in nearby.values() if point['instance'] not in self.ground]
        if missing and self.ground_request is None:
            self.ground_request = terrain.request(scope[0],self.store.actor,scope[1],missing,sample['position'][2])
        return packets

    def handle(self, mid, inner):
        if mid == 0x17c and self.pending is not None:
            if int.from_bytes(inner[16:24],'big') != self.store.actor or request_body(mid,inner) != b'\0':
                raise ValueError('拾趣取消请求角色或格式错误')
            return self.cancel()
        if mid != wire.ACTIVATE_REQ:
            return None
        selected = wire.decode_activate(inner,self.store.actor)
        rid = next((value for value in selected if value in self.points),None)
        if rid is None:
            return None
        point = self.points[rid]
        if (selected != (rid,) or rid not in self.visible or self._scope() != self.scope
                or not self._allowed(point) or not self._near(point,self.c.npcs._refresh_native_position())
                or self.store.state.powers[0][0] <= 0 or self.c.movement.moving):
            return [wire.build_activate_notify(rid,self.store.actor,-1)]
        if self.pending is not None:
            return [] if self.pending[0] == rid else [wire.build_activate_notify(rid,self.store.actor,-1)]
        row = self.rows[point['template']]
        self.pending = rid, self.clock() + row['duration']/1000
        return [wire.build_collect_phase(row['skill'],self.store.actor,rid,2,row['duration'])]
