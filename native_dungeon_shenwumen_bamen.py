"""八门遁甲，LOCAL固定门序与个人或共享owner事务。"""
from dataclasses import replace
from functools import lru_cache
from itertools import chain
from pathlib import Path
import copy
import json
import uuid

from native_dungeon_packets import build_unit_powers
from native_dungeon_runtime import actor_id
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn

BOSSES = {11305: 20908103, 11321: 20909246, 11496: 20909103}


@lru_cache(maxsize=1)
def resources():
    path = Path(__file__).resolve().parent / 'static/dungeons/shenwumen_bamen.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    if data['schema'] != 'offline-shenwumen-bamen-v1':
        raise ValueError('神武门八门资源版本不符')
    return data


class ShenwumenBamen:
    def __init__(self, runtime):
        self.r = runtime
        self.boss = runtime.boss
        self.map_id = runtime.context['map_id']
        if self.boss['row']['boss_id'] != 1 or self.boss['row']['template_id'] != BOSSES[self.map_id]:
            raise ValueError('神武门孤魂断肠首领模板与原资源不符')
        self.resource = resources()['maps'][str(self.map_id)]
        self.doors = tuple(resources()['order_names'])
        self.guardian_by_door = {}
        self.door_by_guardian = {}
        for i, template in enumerate(self.resource['templates']):
            name = self.resource['npcs'][str(template)]['szName']
            door = name.split('·')[-1][0] if '·' in name else name[0]
            if door not in self.doors or door in self.guardian_by_door:
                raise ValueError(f'未知或重复的八门护法名称：{name}')
            guardian = actor_id(runtime.instance, 940 + i)
            self.guardian_by_door[door] = guardian
            self.door_by_guardian[guardian] = door
        if set(self.guardian_by_door) != set(self.doors):
            raise ValueError('神武门八门护法资源不完整')
        self.token = uuid.uuid4().hex
        self.round = 1
        self.pending = None
        self.retry = 0.
        self.nodes = {}
        self.step = self._saved_step(runtime.context['dead'])
        self.failed = False
        self.complete = self.step == len(self.doors)

    def _saved_step(self, defeated):
        broken = {door for door, actor in self.guardian_by_door.items() if actor in defeated}
        step = 0
        while step < len(self.doors) and self.doors[step] in broken:
            step += 1
        if broken != set(self.doors[:step]):
            raise ValueError('神武门八门护法击破记录不连续')
        return step

    def active(self):
        return (self.r.document_mechanics is self and self.r.boss is self.boss
                and self.boss['hp'][0] > 0 and self.r.context['phase'] == 'active')

    def cleanup(self):
        self.pending = None
        return []

    def holding(self):
        return False

    def open_stage(self, job, position):
        return None, []

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None

    def project(self, combatant):
        if combatant.actor_id in self.nodes and combatant.hp > 0:
            return replace(combatant, hp_floor=1)
        return combatant

    def _layout(self):
        layer = self.boss['wire'][3]
        return [dict(key=f'bamen:{self.token}:{i}', x=xy[0], y=xy[1], layer=layer)
                for i, xy in enumerate(self.resource['positions'].values())]

    def _make_node(self, i, point):
        template = self.resource['templates'][i]
        source = self.resource['npcs'][str(template)]
        attrs = dict(source)
        attrs['dwGang'] = self.boss['row']['original_definition']['attributes']['dwGang']
        attrs['dwAttitude'] = self.boss['row']['original_definition']['attributes']['dwAttitude']
        hp = int(attrs['nMAX_HP'])
        max_dingli = max(1, hp // 100)
        attrs['nMAX_DINGLI'] = str(max_dingli)
        attrs['nINIT_DINGLI'] = str(max_dingli)
        name = attrs['szName']
        actor = actor_id(self.r.instance, 940 + i)
        door = self.door_by_guardian[actor]
        if (name.split('·')[-1][0] if '·' in name else name[0]) != door:
            raise ValueError(f'未知八门护法名称：{name}')
        x, y = round(point['x']), round(point['y'])
        layer = self.boss['wire'][3]
        wire = (x, y, round(point['wire_z']), layer)
        physical = (point['x'], point['y'], point['physical_z'], layer)
        saved_hp = tuple(self.r.context['hp'].get(str(actor), (hp, hp)))
        defeated = actor in self.r.context['dead']
        dingli = (0, max_dingli) if defeated else (max_dingli, max_dingli)
        row = dict(boss_id=940 + i, template_id=template, name=name,
                   level=int(attrs['nLevel']), max_hp=hp, hp_floor=1, skills=[],
                   position=dict(x=x, y=y, z=wire[2], layer=layer),
                   original_definition={'attributes': attrs})
        return dict(row=row, actor=actor, hp=saved_hp, dingli=dingli, wire=wire,
                    physical=physical, spawn_wire=wire, spawn_physical=physical,
                    step=None, aggro=False, phase=0, next_attack=0., skill_ready={},
                    skill_index=0, last_move=self.r.clock(), enemy=True, visible=not defeated,
                    bamen_door=door)

    @staticmethod
    def _spawn_packets(node):
        attrs = node['row']['original_definition']['attributes']
        x, y, z, layer = node['wire']
        spawn = NpcSpawn(node['actor'], node['row']['template_id'], x, y, z,
                         layer=layer, name=node['row']['name'], level=node['row']['level'],
                         hp=node['hp'], camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))
        return [build_npc_spawn(spawn),
                build_unit_powers(node['actor'], hp=node['hp'], dingli=node['dingli'])]

    def _poll_spawn(self, sample, now):
        if self.pending is None:
            if now >= self.retry:
                layout = self._layout()
                request = self.r.terrain.request(self.r.scene, self.r.mall.actor,
                                                 self.map_id, layout, sample[1][2])
                if request:
                    self.pending = request, now + 4., layout
                self.retry = now + 1.
            return []
        request, deadline, layout = self.pending
        result = self.r.terrain.take(request)
        if result is None:
            if now >= deadline:
                self.pending = None
            return []
        self.pending = None
        if result.get('scene', self.r.scene) != self.r.scene:
            return []
        points = {point['key']: point for point in result['points'] if point['ok']}
        if any(point['key'] not in points for point in layout):
            self.retry = now + 1.
            return []
        nodes = [self._make_node(i, points[point['key']])
                 for i, point in enumerate(layout)]
        proposed = copy.deepcopy(self.r.store.state)
        instance = proposed.travel['instance']
        instance['hp'].update({str(node['actor']): list(node['hp']) for node in nodes})
        self.r._commit(proposed)
        self.nodes = {node['actor']: node for node in nodes}
        self.r.dungeon_units.update(self.nodes)
        name = self.doors[self.step] if self.step < len(self.doors) else '完成'
        packets = [packet for node in nodes if node['visible']
                   for packet in self._spawn_packets(node)]
        if not self.complete:
            packets.extend(self.r._notice(
                f'八门遁甲：按“生、伤、杜、景、死、惊、开、休”依次破定。当前应破：{name}门。破错即全队灭团。'))
        return packets

    def stage_hits(self, proposed, quotes, *, shared=False, dingli_effects=(), preceding=None):
        """按正常命中与追加定力的结算顺序准备破门或错门失败。"""
        if not self.active() or self.failed or self.complete:
            return None
        if preceding is not None and preceding['failed']:
            return preceding
        instance = proposed.travel['instance']
        step = self.step if preceding is None else preceding['step']
        broken = [] if preceding is None else list(preceding['broken'])
        primary_breaks = (quote['target'] for quote in quotes if quote['damage_plan']['new_dingli'][0] == 0)
        extra_breaks = (actor for actor, dingli in dingli_effects if dingli[0] == 0)
        for actor in chain(primary_breaks, extra_breaks):
            node = self.nodes.get(actor)
            if node is None or not node['visible'] or actor in instance['dead'] or node['dingli'][0] <= 0:
                continue
            expected = self.doors[step] if step < len(self.doors) else None
            if node['bamen_door'] != expected:
                reason = f'八门遁甲顺序错误：应破{expected}门，却破了{node["bamen_door"]}门'
                receipt = f'document-failure:{self.token}:{self.round}'
                if not shared:
                    instance['casts'] = (instance['casts'] + [receipt])[-256:]
                    proposed.powers[0] = (0, proposed.powers[0][1])
                return dict(failed=True, reason=reason, expected=expected,
                            actual=node['bamen_door'], receipt=receipt,
                            sister=None, puppet=None)
            instance['dead'].append(actor)
            instance['hp'][str(actor)] = [0, node['hp'][1]]
            broken.append((actor, node['bamen_door']))
            step += 1
        return dict(failed=False, broken=tuple(broken), step=step)

    def prepare_failure(self, proposed, transition):
        entry = getattr(self.r.c.active[0], 'entry_skills', None)
        from native_career_sister_incoming import prepare_owner_death as prepare_sister_death
        from native_changsheng_fusion_puppet import prepare_owner_death as prepare_puppet_death
        sister = prepare_sister_death(self.r, entry, proposed,
                                      state=entry.state if entry else None,
                                      event_id=transition['receipt'])
        if sister is not None:
            proposed = sister.after_store_state
            sister.service.validate(sister)
        puppet = prepare_puppet_death(self.r, entry, proposed, None)
        if puppet is not None:
            proposed = puppet.after_store_state
            puppet.service.validate(puppet, proposed)
        transition['sister'] = sister
        transition['puppet'] = puppet
        transition['proposed'] = proposed
        return proposed

    def install_hits(self, transition):
        packets = []
        if transition['failed']:
            sister = transition['sister']
            puppet = transition['puppet']
            if sister is not None:
                sister.service.install_after_store(sister, committed_store=self.r.store.state, action=None)
                packets.extend(sister.packets)
            if puppet is not None:
                puppet.service.install(puppet)
                packets.extend(puppet.packets)
            self.failed = True
            self.r.effect.powers[0] = self.r.store.state.powers[0]
            self.r.dead_at = self.r.clock() + 5
            self.r.emit('dungeon_bamen_failed', instance=self.r.instance,
                        expected=transition['expected'], actual=transition['actual'])
            self.r.emit('dungeon_mechanic_failed', instance=self.r.instance,
                        receipt=transition['receipt'], reason=transition['reason'], retry_seconds=5)
            packets.extend(self.r._clear_casts())
            packets.extend(self.r.barrier.sync())
            packets.append(build_unit_powers(self.r.mall.actor, hp=self.r.store.state.powers[0]))
            from native_dungeon_packets import build_unit_dead
            import time
            packets.append(build_unit_dead(self.r.mall.actor, timestamp=int(time.time())))
            return [*packets, *self.r._notice(transition['reason'] + '：本轮挑战失败，5秒后在本图复起并重置首领。')]
        if self.step != transition['step'] - len(transition['broken']):
            raise ValueError('神武门八门运行时步数与Store提案不一致')
        for actor, door in transition['broken']:
            node = self.nodes[actor]
            node['hp'] = (0, node['hp'][1])
            node['visible'] = False
            self.step += 1
            self.r.emit('dungeon_bamen_gate_broken', instance=self.r.instance,
                        door=door, step=self.step, complete=self.step == len(self.doors))
            packets.append(build_npc_leave(actor))
            if self.step == len(self.doors):
                self.complete = True
                packets.extend(self.r._notice('八门遁甲已按序全部破定。'))
            else:
                packets.extend(self.r._notice(f'{door}门破定成功，下一门：{self.doors[self.step]}。'))
        return packets

    def poll(self):
        if not self.active():
            return []
        if self.failed:
            return []
        if not self.boss['aggro']:
            return []
        if not self.nodes:
            sample = self.r._sample()
            if sample is None:
                return []
            return self._poll_spawn(sample, self.r.clock())
        return []
