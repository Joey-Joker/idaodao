"""律总管背水一战。淬火命中时锁定诡雷，搬运沿用同一引爆时刻。"""
import copy
import math
from dataclasses import replace

from fashion_skill_protocol import build_skill_change
from native_air_fact import project as air_facts
from native_all_dungeon_attacks import inside_npc_shape
from native_buff_protocol import build_buff_add, build_buff_remove, build_buff_update
from native_dungeon_barrier_geometry import arenas
from native_dungeon_lvxiangchuan import DELAY_MS, KEY, PREPARE, LvHit, box_actor, resources
from native_dungeon_lvxiangchuan_charge import SHIELD, WEAK, WEAK_MS
from native_dungeon_lvxiangchuan_mist import CLOAK
from native_dungeon_packets import build_npc_stop
from native_dungeon_units import request_target
from npc_protocol import build_npc_leave
from skill_protocol import build_cast_visual_probe, decode_cast_request
from skill_support import build_cast_failure


GATE, GUARD_MS, RETURN = 5, 3000, 20263513
PICK, DROP, FIRE, BLAST = 20263621, 20263622, 20263623, 20263674
OFFER, MARK, TIMER = 60578, 60566, 60567
DEVICE, MINES, MIRRORS = 1049, (1058, 1063), (1029, 1031, 1033, 1035)
NORTH = math.pi / 2


def validate_final(state, mid):
    phase = state['phase']
    if phase != 'mines':
        if phase in ('final', 'finish'):
            if set(state) != {'phase'}:
                raise ValueError('背水一战结束后仍有计时或机关')
        elif (set(state) != {'phase', 'until_ms'} or type(state['until_ms']) is not int
              or state['until_ms'] < 0):
            raise ValueError('背水一战无敌、分身或虚弱期限不符')
        return
    if (set(state) != {'phase', 'start_ms', 'live', 'held', 'fired', 'pending'}
            or type(state['start_ms']) is not int or state['start_ms'] < 0 or type(state['fired']) is not bool):
        raise ValueError('淬火机关记录不符')
    live, held, pending = state['live'], state['held'], state['pending']
    if (type(live) is not dict or not live.keys() <= set(map(str, MINES))
            or not state['fired'] and len(live) != len(MINES)
            or type(held) is not int or held and str(held) not in live or type(pending) is not list
            or any(type(k) is not int or str(k) not in live for k in pending)
            or len(set(pending)) != len(pending) or pending and not state['fired']):
        raise ValueError('诡雷搬运与引爆记录不符')
    shape = arenas()[str(mid)]['4']['shape']
    for xy in live.values():
        if type(xy) is not list or xy and (len(xy) != 2 or any(type(i) is not int for i in xy)
                                          or math.dist(xy, shape['center']) > shape['radius']):
            raise ValueError('诡雷落点不在第四场内')


def handle_request(coordinator, mid, inner):
    if mid != 0x172 or len(inner) < 38:
        return None
    skill = int.from_bytes(inner[32:36], 'big')
    if skill not in (PICK, DROP):
        return None
    flow = int.from_bytes(inner[36:38], 'big')
    from native_dungeon_lvxiangchuan import LvXiangChuan
    r = coordinator.dungeon
    if r is not None and type(r.document_mechanics) is LvXiangChuan:
        return r.document_mechanics.final.request(inner, skill, flow)
    return [build_cast_failure(skill, flow)]


class LastStand:
    def __init__(self, owner):
        self.m, self.r, self.boss = owner, owner.r, owner.boss
        self.player = self.r.mall.actor
        self.data = resources()
        self.base = owner.boss['row']['template_id'] - 1
        self.strip_ms = self.skill(FIRE)['windup_ms']
        self.fuse_ms = self.skill(BLAST)['windup_ms']
        self.mirror_ms = dict(self.template(5)['birth_buffs'])[301402]
        self.nodes, self.layers = {}, {}
        self.buff = self.action = 0
        self.returned = self.backstab = False

    @property
    def state(self):
        return self.m.saved

    def skill(self, skill):
        return self.data['skills'][str(skill)]

    def template(self, index):
        return self.data['final'][str(self.base + index)]

    def project(self, npc):
        s = self.state
        if s['phase'] in ('guard', 'mirrors'):
            return replace(npc, hp_floor=npc.hp, dingli_locked=True, visible=s['phase'] != 'mirrors')
        if s['phase'] in ('mines', 'final'):
            return replace(npc, hp_floor=min(npc.hp, npc.max_hp * GATE // 100))
        if s['phase'] == 'weak' and self.m.wall_ms() < s['until_ms']:
            return replace(npc, stats=replace(npc.stats, evasion_rate=0, tenacity=0))
        return npc

    def commit(self, state, receipt=None):
        draft = copy.deepcopy(self.r.store.state)
        ctx = draft.travel['instance']
        ctx[KEY] = state
        if receipt:
            ctx['casts'] = (ctx['casts'] + [receipt])[-256:]
        return self.r._commit(draft)

    def stop(self):
        b = self.boss
        self.r._cancel_walk_query()
        packets = self.r._interrupt_boss_stage(b, self.r.clock())
        b.update(physical=b['spawn_physical'], wire=b['spawn_wire'], step=None)
        return packets + [build_npc_stop(b['actor'], b['wire'], 0.)]

    def show(self, buff, left=0):
        packets = []
        actor = self.boss['actor']
        if self.buff:
            packets.append(build_buff_remove(actor, self.buff, self.buff))
        self.buff = buff
        if buff:
            packets.append(build_buff_add(actor, buff, actor, buff, left, run_forever=not left))
        return packets

    def start(self, wall):
        packets = self.commit(dict(phase='guard', until_ms=wall + GUARD_MS))
        return packets + self.m.mist.cleanup() + self.guard(GUARD_MS)

    def guard(self, left):
        packets = []
        actor = self.boss['actor']
        if not self.buff and left > 0:
            packets += self.stop() + [self.m.cast(PREPARE, actor)] + self.show(SHIELD, left)
            packets += self.r._notice('背水一战！律总管暂时无敌，准备把诡雷搬到淬火长条外。')
        if not self.returned and left <= GUARD_MS - DELAY_MS:
            self.returned = True
            packets.append(self.m.cast(RETURN, actor))
        return packets

    def spawn(self, slot, index, point, left=0):
        template = self.template(index)
        actor = box_actor(self.r.instance, slot)
        node, packets = self.m.combat_node(slot, point, actor, template, prop=True)
        self.nodes[slot] = node
        for buff, duration in template['birth_buffs']:
            packets.append(build_buff_add(actor, buff, actor, buff, left if duration else 0, run_forever=not duration))
        return packets

    def retire(self, slot, *, exploded=False):
        node = self.nodes.pop(slot)
        self.layers.pop(node['actor'], None)
        packets = self.m.visuals.end(slot, 0x400 if exploded else 0x200)
        return packets + [build_npc_leave(node['actor'])]

    def eligible(self, wall):
        s = self.state
        elapsed = wall - s['start_ms']
        return not s['pending'] and elapsed < (self.fuse_ms if s['fired'] else self.strip_ms)

    def nearby(self, physical, target=0):
        slots = [k for k in MINES if k in self.nodes and target in (0, self.player, self.nodes[k]['actor'])
                 and inside_npc_shape(self.skill(PICK)['geometry'], self.nodes[k]['physical'], physical, 0.)]
        return min(slots, key=lambda k: math.dist(physical[:2], self.nodes[k]['physical'][:2]), default=0)

    def offer(self, skill, left=0):
        if self.action == skill:
            return []
        packets = []
        if self.action:
            buff = OFFER if self.action == PICK else MARK
            packets += [build_skill_change(self.action, forget=True, source_type=1),
                        build_buff_remove(self.player, buff, buff)]
            if self.action == DROP:
                packets.append(build_buff_remove(self.player, TIMER, TIMER))
                self.layers.pop(self.player, None)
        self.action = skill
        if skill:
            buff = OFFER if skill == PICK else MARK
            packets += [build_buff_add(self.player, buff, self.player, buff, left),
                        build_skill_change(skill, forget=False, source_type=1)]
        return packets

    def sync(self, physical, wall):
        s = self.state
        left = s['start_ms'] + self.fuse_ms - wall
        skill = 0
        if s['held'] and s['held'] not in s['pending'] and left > 0:
            skill = DROP
        elif not s['held'] and self.eligible(wall) and self.nearby(physical):
            skill = PICK
        packets = self.offer(skill, left)
        if left > 0:
            layers = (left + 999) // 1000
            actors = [self.nodes[k]['actor'] for k in MINES if k in self.nodes]
            if skill == DROP:
                actors.append(self.player)
            for actor in actors:
                if actor not in self.layers:
                    packets.append(build_buff_add(actor, TIMER, actor, TIMER, left, layers=layers))
                elif self.layers[actor] != layers:
                    packets.append(build_buff_update(actor, TIMER, TIMER, left, layers=layers))
                self.layers[actor] = layers
        return packets

    def request(self, inner, skill, flow):
        fail = [build_cast_failure(skill, flow)]
        r, s = self.r, self.state
        if (int.from_bytes(inner[16:24], 'big') != self.player or not self.m.active()
                or s is None or s['phase'] != 'mines'):
            return fail
        receipt = f"lv-move:{s['start_ms']}:{skill}:{flow}"
        if receipt in r.context['casts']:
            return []
        wall = self.m.wall_ms()
        if self.action != skill or not self.eligible(wall):
            return fail
        try:
            parsed = decode_cast_request(inner)
        except ValueError:
            return fail
        if parsed['target_type'] not in (0, 1, 3, 5, 6):
            return fail
        target = request_target(dict(parsed, selected_target_id=0))
        sample = r._sample()
        entry = r.c.active[0].entry_skills
        if sample is None or entry is not None and entry.controlled(self.player):
            return fail
        physical, wire = sample
        if skill == PICK:
            slot = self.nearby(physical, target)
            if not slot or s['held']:
                return fail
            after = dict(s, held=slot)
            actor = self.nodes[slot]['actor']
        else:
            slot = s['held']
            arena = self.m.charge.arena
            if (not slot or target not in (0, self.player) or not 0 <= wire[2] < 2**24
                    or math.dist(wire[:2], arena['center']) > arena['radius']):
                return fail
            native = r.entry_sample(r.scene, self.player, self.m.mid)
            scope = self.player, self.m.mid, r.scene, r.instance
            if air_facts(dict(scope=scope), native).get('original_native_is_air') is True:
                return fail
            after = dict(s, held=0, live={**s['live'], str(slot): list(wire[:2])})
            actor = self.player
        before = r.store.state
        try:
            packets = self.commit(after, receipt)
        except OSError as error:
            if r.store.state is not before:
                raise
            r.emit('lvxiangchuan_store_deferred', instance=r.instance, reason=str(error))
            return fail
        packets.append(build_cast_visual_probe(skill, self.player, flow, routine=0x101, target=actor))
        if skill == PICK:
            packets += self.retire(slot)
        else:
            point = dict(x=wire[0], y=wire[1], physical_z=physical[2], wire_z=wire[2], layer=wire[3])
            self.m.ground[slot] = point
            packets += self.spawn(slot, 12, point)
        return packets + self.sync(physical, wall)

    def install(self, wall):
        s = self.state
        elapsed = wall - s['start_ms']
        packets = self.spawn(DEVICE, 13, self.m.ground[DEVICE])
        device = self.nodes[DEVICE]
        device['owned_facing_radians'] = NORTH
        packets.append(build_npc_stop(device['actor'], device['wire'], NORTH))
        if not s['fired'] and elapsed < self.strip_ms:
            packets.append(self.m.visuals.begin(self.r, DEVICE, FIRE, device['actor'], routine=0x21, direction=NORTH))
            packets += self.r._notice('靠近诡雷2米内拾取，搬离南北长条后放下。爆炸时远离诡雷8米！')
        for key, xy in s['live'].items():
            k = int(key)
            if k == s['held']:
                continue
            packets += self.spawn(k, 12 if xy else 11, self.m.ground[k])
            if not xy and elapsed < self.fuse_ms and k not in s['pending']:
                actor = self.nodes[k]['actor']
                packets += [self.m.cast(20263684, actor),
                            self.m.visuals.begin(self.r, k, BLAST, actor, routine=0x21)]
        return packets

    def settle(self, slot, physical, wall):
        s = self.state
        prefix = []
        if slot == DEVICE:
            skill, direction = FIRE, NORTH
            origin = self.nodes[DEVICE]['physical']
            pending = [k for k in MINES if str(k) in s['live'] and inside_npc_shape(
                self.skill(FIRE)['geometry'], origin, physical if k == s['held'] else self.nodes[k]['physical'], NORTH)]
            after = dict(s, fired=True, pending=pending)
        else:
            skill, direction = BLAST, 0.
            after = dict(s, live={k: v for k, v in s['live'].items() if int(k) != slot},
                         pending=[k for k in s['pending'] if k != slot])
            if s['held'] == slot:
                after['held'] = 0
                wire = self.r._sample()[1]
                prefix = self.spawn(slot, 12, dict(x=wire[0], y=wire[1], physical_z=physical[2],
                                                   wire_z=wire[2], layer=wire[3]))
        node = self.nodes[slot]
        receipt = f"lv-fire:{s['start_ms']}:{slot}"
        if inside_npc_shape(self.skill(skill)['geometry'], node['physical'], physical, direction):
            hit = LvHit(self.m, slot, skill, direction, receipt, after)
            self.m.issued = hit
            try:
                packets = self.r._attack(physical, environment=hit)
            finally:
                self.m.issued = None
                if prefix and receipt not in self.r.context['casts']:
                    self.nodes.pop(slot)
            if receipt not in self.r.context['casts']:
                return packets
            if not self.m.active():
                return prefix + packets
        else:
            packets = self.commit(after, receipt)
            if slot not in self.m.visuals.opened:
                packets.append(self.m.cast(skill, node['actor'], direction))
        if slot == DEVICE:
            packets += self.m.visuals.end(slot, 0x400)
            if after['pending']:
                packets += self.r._notice('淬火引燃了长条内的诡雷！')
        else:
            packets += self.retire(slot, exploded=True)
        return prefix + packets + self.sync(physical, wall)

    def mirrors(self, wall):
        left = self.state['until_ms'] - wall
        if left <= 0:
            packets = self.commit(dict(phase='weak', until_ms=wall + WEAK_MS))
            return packets + self.cleanup() + self.show(WEAK, WEAK_MS) + self.r._notice('律总管真身虚弱，抓紧5秒输出！')
        packets = []
        if not self.nodes:
            packets += self.stop() + [self.m.cast(RETURN, self.boss['actor'])] + self.show(CLOAK)
            packets += self.r._notice('背刺分身出现，分身消散后攻击真身。')
            for k in MIRRORS:
                packets += self.spawn(k, 5, self.m.ground[k], left)
        if not self.backstab and self.mirror_ms - left >= DELAY_MS:
            self.backstab = True
            packets += [self.m.cast(20263654, self.nodes[k]['actor']) for k in MIRRORS]
        return packets

    def poll(self, physical, wall, now):
        s = self.state
        phase = s['phase']
        if phase == 'finish':
            return None
        if phase == 'weak':
            left = s['until_ms'] - wall
            if left <= 0:
                return self.commit(dict(phase='finish')) + self.cleanup()
            return [] if self.buff else self.show(WEAK, left)
        if phase in ('final', 'mirrors'):
            if self.boss['hp'][0] > self.boss['hp'][1] * GATE // 100:
                return None
            if self.m.take_ground(now, {k: self.data['points'][str(k)] for k in MIRRORS}) is None:
                return []
            if phase == 'final':
                return self.commit(dict(phase='mirrors', until_ms=wall + self.mirror_ms)) + self.mirrors(wall)
            return self.mirrors(wall)
        if phase == 'guard':
            ground = self.m.take_ground(now, {k: self.data['points'][str(k)] for k in (DEVICE, *MINES)})
            left = s['until_ms'] - wall
            if left > 0 or ground is None:
                return self.guard(left)
            fresh = dict(phase='mines', start_ms=wall, live={str(k): [] for k in MINES}, held=0,
                         fired=False, pending=[])
            packets = self.commit(fresh)
            return packets + self.guard(left) + self.show(0) + self.install(wall) + self.sync(physical, wall)
        if not s['live']:
            return self.commit(dict(phase='final')) + self.cleanup()
        if DEVICE not in self.nodes:
            points = {DEVICE: self.data['points'][str(DEVICE)]}
            points.update({int(k): xy or self.data['points'][k] for k, xy in s['live'].items() if int(k) != s['held']})
            if self.m.take_ground(now, points) is None:
                return []
            return self.install(wall) + self.sync(physical, wall)
        elapsed = wall - s['start_ms']
        if not s['fired'] and elapsed >= self.strip_ms:
            return self.settle(DEVICE, physical, wall)
        if s['pending'] or elapsed >= self.fuse_ms:
            k = s['pending'][0] if s['pending'] else min(map(int, s['live']))
            return self.settle(k, physical, wall)
        return self.sync(physical, wall) or None

    def cleanup(self):
        packets = self.offer(0) + self.show(0)
        for slot in tuple(self.nodes):
            packets += self.retire(slot)
        return packets
