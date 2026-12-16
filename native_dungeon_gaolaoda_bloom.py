"""高老大山花烂漫双圈、舞女牵线与魅惑。"""
import hashlib

from literal_skill_books import NATIVE_STATUSES
from native_buff_protocol import build_buff_add, build_buff_remove
from native_career_target_registry import inside_radius
from native_dungeon_cast_visuals import CastVisuals
from native_dungeon_gaolaoda_trial import resources
from native_facing_fact import project as facing_facts
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from skill_protocol import build_cast_visual_probe


BLOOM, CIRCLE = 20263015, 20263016
WARNING, CHARM = 60031, 60032
CIRCLES, DANCERS = (1085, 1086), {202590: (1187,), 202591: (1187, 1188)}
COUNT = (60012, 60013, 60014)
FIRST_MS, CD_MS, DELAY_MS, READ_MS = 10000, 45000, 1000, 5000
RADIUS, HEIGHT, PENALTY = 700, 3000, 50
# 单人按两个阵眼分别留印，站稳和正视舞女的时长为离线补值。
STAND_MS, GAZE_MS, CHARM_MS = 300, 2000, 2000


def validate_bloom(state, mid):
    keys = {'ready_ms', 'penalty'}
    if (type(state) is not dict or set(state) not in (keys, keys | {'filled', 'links', 'charm_ms'})
            or any(type(v) is not int for v in state.values())
            or state['ready_ms'] < FIRST_MS or state['penalty'] not in (0, PENALTY, 2 * PENALTY)):
        raise ValueError('山花烂漫调息或欲望惩罚不符')
    if 'filled' in state:
        start = state['ready_ms'] - CD_MS + DELAY_MS
        if (start < DELAY_MS or not 0 <= state['filled'] < 4 or not 0 <= state['links'] < 1 << len(DANCERS[mid])
                or state['charm_ms'] and (state['links'] or not start < state['charm_ms'] <= start + READ_MS)):
            raise ValueError('山花烂漫站圈或舞女牵线状态不符')


class GaoBloom:
    def __init__(self, owner):
        self.m, self.r = owner, owner.r
        self.dancers = DANCERS[owner.map_id]
        self.ground = None
        self.actors = {}
        self.counts = {}
        self.standing = {}
        self.gaze = {}
        self.links = 0
        self.charm_start = None
        self.visuals = CastVisuals()

    @property
    def saved(self):
        return self.m.saved.get('bloom')

    @property
    def penalty(self):
        state = self.saved
        return state['penalty'] if state else 0

    def bound(self):
        state = self.saved
        return state is not None and state.get('charm_ms', 0) > self.m.trial.wall_ms()

    def escape_skill(self, skill):
        from native_dungeon_control import ESCAPES
        from native_zhenpai_recast import input_owned
        return skill in ESCAPES or input_owned(self.r.c.active[0].entry_skills, skill)

    def accepted(self, key, cast):
        if (self.charm_start is None or not self.bound() or cast['created'] < self.charm_start
                or (cast['instance'], cast['scene']) != (self.r.instance, self.r.scene)
                or not self.escape_skill(key[0])):
            return []
        packets = self.m.commit('bloom-escape', bloom=dict(self.saved, charm_ms=0))
        return [] if packets is None else packets + self.sync_charm(0)

    def sync_charm(self, remaining):
        if remaining > 0 and self.charm_start is None:
            self.charm_start = self.r.clock()
            packets = []
            self.r._cancel_followups('gaolaoda-charm', packets=packets)
            packets.append(build_buff_add(self.m.actor, CHARM, self.m.boss['actor'], CHARM, remaining,
                                          statuses=((NATIVE_STATUSES['StatusBind'], 1),)))
            return packets + self.r._notice('正视舞女过久，受到魅惑，暂时无法移动或施法，可使用解控。')
        if remaining <= 0 and self.charm_start is not None:
            self.charm_start = None
            return [build_buff_remove(self.m.actor, CHARM, CHARM)]
        return []

    def sync_links(self, links):
        packets = []
        for i, slot in enumerate(self.dancers):
            bit = 1 << i
            if not (self.links ^ links) & bit:
                continue
            instance = WARNING * 10000 + slot
            if links & bit:
                packets.append(build_buff_add(self.m.actor, WARNING, self.actors[slot], instance, 0, run_forever=True))
            else:
                packets.append(build_buff_remove(self.m.actor, WARNING, instance))
        self.links = links
        return packets

    def spawn(self, state, wall):
        data = resources()['bloom']
        packets = []
        for slot in (*CIRCLES, *self.dancers):
            p = self.ground[str(slot)]
            template = data['points'][str(slot)][0]
            source = data['npcs'][str(template)]
            attrs = source['attributes']
            name = f'gaolaoda-bloom:{self.r.instance}:{state["ready_ms"]}:{slot}'
            actor = (2 << 48) | int.from_bytes(hashlib.sha256(name.encode()).digest()[:6], 'big')
            self.actors[slot] = actor
            hp = int(attrs['nMAX_HP'])
            npc = NpcSpawn(actor, template, p['x'], p['y'], p['wire_z'], layer=p['layer'], name=attrs['szName'],
                           instance_id=slot, level=int(attrs['nLevel']), hp=(hp, hp),
                           camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))
            packets.append(build_npc_spawn(npc))
            buffs = source['born_buffs']
            if slot in CIRCLES:
                filled = state['filled'] & (1 << CIRCLES.index(slot))
                self.counts[slot] = 2 if filled else 0
                buffs = [COUNT[self.counts[slot]] if b == COUNT[0] else b for b in buffs]
            packets.extend(build_buff_add(actor, b, actor, b, 0, run_forever=True) for b in buffs)
            if slot in CIRCLES:
                packets.append(self.visuals.begin(self.r, slot, CIRCLE, actor, routine=0x21))
        return packets + self.sync_links(state['links']) + self.sync_charm(state['charm_ms'] - wall)

    def track_links(self, state, physical, wall, end):
        if not state['links']:
            return
        m = self.m
        sample = self.r.entry_sample(self.r.scene, m.actor, m.map_id)
        scope = m.actor, m.map_id, self.r.scene, self.r.instance
        facing = facing_facts(dict(scope=scope), sample).get('original_native_facing')
        if facing is None or (*sample['physical_position'], sample['position'][3]) != tuple(physical):
            self.gaze.clear()
            return
        for i, slot in enumerate(self.dancers):
            if not state['links'] & (1 << i):
                continue
            p = self.ground[str(slot)]
            if p['layer'] != physical[3]:
                self.gaze.pop(slot, None)
                continue
            # 单人以各自牵线的舞女为朝向参照。正侧方不算背对。
            dot = (p['x'] - physical[0]) * facing[0] + (p['y'] - physical[1]) * facing[1]
            if dot <= 0:
                self.gaze.pop(slot, None)
                if dot < 0:
                    state['links'] &= ~(1 << i)
            elif wall - self.gaze.setdefault(slot, wall) >= GAZE_MS:
                state.update(links=0, charm_ms=min(end, wall + CHARM_MS))
                return

    def track_circles(self, state, physical, wall):
        counts = {}
        for i, slot in enumerate(CIRCLES):
            bit = 1 << i
            if state['filled'] & bit:
                continue
            p = self.ground[str(slot)]
            point = p['x'], p['y'], p['physical_z'], p['layer']
            if inside_radius(point, physical, RADIUS, height_cm=HEIGHT):
                if wall - self.standing.setdefault(slot, wall) >= STAND_MS:
                    state['filled'] |= bit
                    counts[slot] = 2
                else:
                    counts[slot] = 1
            else:
                self.standing.pop(slot, None)
                counts[slot] = 0
        return counts

    def can_start(self):
        m = self.m
        if not m.boss['aggro']:
            return False
        if not m.saved['flight']:
            return not m.needs_retreat()
        return (m.map_id == 202591 and not m.trial.pending() and m.star.saved is None
                and not m.at_coin_gate())

    def poll(self, physical, now):
        m = self.m
        wall = m.trial.wall_ms()
        state = self.saved
        pending = state is not None and 'filled' in state
        if not pending:
            if not self.can_start():
                m.cancel_ground('bloom')
                return []
            if state is None:
                return m.commit('bloom-ready', bloom=dict(ready_ms=wall + FIRST_MS, penalty=0))
            if wall < state['ready_ms']:
                return []
        else:
            begin = state['ready_ms'] - CD_MS + DELAY_MS
            end = begin + READ_MS
            if wall < begin:
                return []
            if wall >= end:
                failed = state['filled'] != 3
                result = dict(ready_ms=state['ready_ms'], penalty=state['penalty'] + (PENALTY if failed else 0))
                packets = m.commit('bloom-settle', bloom=result)
                if packets is None:
                    return None
                packets.extend(self.cleanup(completed=True))
                message = '红圈未站满，欲望增加50层。' if failed else '两处红圈均已站满。'
                return packets + self.r._notice(message)
        if self.ground is None:
            points = resources()['bloom']['points']
            spots = {s: points[str(s)][1:] for s in (*CIRCLES, *self.dancers)}
            self.ground = m.ground('bloom', spots, now)
            if self.ground is None:
                return []
        if not pending:
            state = dict(ready_ms=wall + CD_MS, penalty=self.penalty, filled=0,
                         links=(1 << len(self.dancers)) - 1, charm_ms=0)
            packets = m.commit('bloom-start', bloom=state)
            if packets is None:
                return None
            self.r.flow = (self.r.flow + 1) & 65535
            packets.append(build_cast_visual_probe(BLOOM, m.boss['actor'], self.r.flow, routine=0x101))
            return packets + self.r._notice(f'山花烂漫！背对{len(self.dancers)}名舞女断线。单人需在东西两处红圈各站稳0.3秒留印，5秒内未站满增加50层欲望。')
        if not self.actors:
            return self.spawn(state, wall)
        after = dict(state)
        self.track_links(after, physical, wall, end)
        counts = self.track_circles(after, physical, wall)
        packets = []
        if state != after:
            packets = m.commit('bloom-progress', bloom=after)
            if packets is None:
                return None
            if state['links'] and not after['links'] and not after['charm_ms']:
                packets.extend(self.r._notice('已背对舞女，牵线解除。'))
        packets.extend(self.sync_links(after['links']))
        packets.extend(self.sync_charm(after['charm_ms'] - wall))
        for slot, count in counts.items():
            old = self.counts[slot]
            if old == count:
                continue
            actor = self.actors[slot]
            packets.append(build_buff_remove(actor, COUNT[old], COUNT[old]))
            packets.append(build_buff_add(actor, COUNT[count], actor, COUNT[count], 0, run_forever=True))
            self.counts[slot] = count
        return packets

    def cleanup(self, *, completed=False):
        self.m.cancel_ground('bloom')
        packets = self.sync_links(0) + self.sync_charm(0)
        for slot in CIRCLES:
            packets.extend(self.visuals.end(slot, 0x400 if completed else 0x200))
        packets.extend(build_npc_leave(actor) for actor in self.actors.values())
        self.actors.clear()
        self.counts.clear()
        self.gaze.clear()
        self.standing.clear()
        self.ground = None
        return packets
