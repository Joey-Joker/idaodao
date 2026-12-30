"""开场步生花、黑白追踪和跨进分身阶段时的退场结算。"""
import copy
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import math
from pathlib import Path
from xml.etree import ElementTree

from native_buff_protocol import build_buff_add
from native_dungeon_huawuque_final import BURSTS, CROSS, CUE, LEAVES, SECTORS, STUN_LABEL, TRIPLE, WuquePatterns
from native_dungeon_huawuque_realm import near
from native_dungeon_packets import build_npc_move, build_npc_stop
from native_dungeon_units import position as unit_position
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn


KEY = 'huawuque_opening'
OPENERS = {202581: (20261611, 20261612, 58597), 202582: (20261517, 20261525, 58507)}
BLACK, WHITE, EXTRA_BLACK, EXTRA_WHITE = 20260304, 20260305, 20260330, 20260331
SLOTS = {202581: (BLACK, WHITE), 202582: (BLACK, WHITE, EXTRA_BLACK, EXTRA_WHITE)}
MARK_CAST, MARK_MS, TRACK_MS, LINK_AT, LINK_MS = 3000, 5000, 29000, 15000, 14000
BURST_START, SECTOR_START, CUE_START, FLOWER_START = 6000, 10000, 15000, 20000
BURST_COOLDOWN, SECTOR_COOLDOWN, CUE_COOLDOWN, FLOWER_COOLDOWN = 40000, 30000, 15000, 40000
EXIT_HIT, EXIT_TELL, EXIT_IMPACT, BLACK_RETIRE, WHITE_RETIRE = 20261546, 500, 1500, 2000, 1000
SOURCE_DIR = Path(__file__).parent / 'static/dungeons/reference_mechanics/yihua_huawuque_source_draft_20261201/original'


@dataclass(frozen=True)
class Flower:
    row_offset: int
    mark_skill: int
    mark_offset: int
    mark: int
    chase_skill: int
    chase_mark: int
    line: int
    speed: int
    angle: float


# 召唤落点采用首领出生点周围四向的本地布置，追击速度来自对应原AI。
FLOWERS = {
    BLACK: Flower(2256333557, 20261518, 0, 58502, 20261544, 58540, 58607, 400, -math.pi / 2),
    WHITE: Flower(2256342054, 20261519, 100, 58503, 20261545, 58584, 58608, 200, math.pi / 2),
    EXTRA_BLACK: Flower(2256551158, 20261605, 150, 58593, 20261609, 58595, 58607, 400, math.pi),
    EXTRA_WHITE: Flower(2256559671, 20261606, 200, 58594, 20261610, 58596, 58608, 200, 0.),
}


def opening_hp(hp, maximum):
    return hp * 100 > maximum * 80


def validate_saved(context):
    s = context[KEY]
    if (context['map_id'] not in SLOTS or 'huawuque_realm' in context or type(s) is not dict
            or set(s) != {'since', 'ready', 'burst', 'round', 'closing'}
            or type(s['since']) is not int or s['since'] <= 0 or type(s['closing']) is not int
            or s['closing'] and s['closing'] < s['since'] or type(s['ready']) is not dict
            or s['closing'] and s['burst'] is not None):
        raise ValueError('无缺公子开场存档阶段不符')
    roots = {str(k) for k in (*BURSTS, CUE, OPENERS[context['map_id']][0])}
    if any(k not in roots or type(t) is not int or t < s['since'] for k, t in s['ready'].items()):
        raise ValueError('开场招式调息存档不符')
    b = s['burst']
    if b is not None and (type(b) is not dict or set(b) != {'root', 'at', 'direction', 'step'}
            or type(b['root']) is not int or b['root'] not in BURSTS or type(b['at']) is not int
            or b['at'] < s['since'] or type(b['direction']) not in (int, float) or not math.isfinite(b['direction'])
            or type(b['step']) is not int or not 0 <= b['step'] < len(BURSTS[b['root']])):
        raise ValueError('开场读条存档不符')
    wave = s['round']
    if wave is None and not s['closing']:
        return
    types = {str(k) for k in SLOTS[context['map_id']]}
    if (type(wave) is not dict or set(wave) != {'at', 'direction', 'marks', 'ground', 'link', 'blast'}
            or type(wave['at']) is not int or wave['at'] < s['since'] or type(wave['direction']) not in (int, float)
            or not math.isfinite(wave['direction']) or type(wave['link']) is not int
            or wave['link'] not in (0, -1) and wave['link'] < wave['at'] + LINK_AT
            or type(wave['blast']) is not bool or wave['blast'] and not s['closing']
            or type(wave['marks']) is not dict or wave['marks'].keys() - types
            or type(wave['ground']) is not dict or wave['ground'].keys() - wave['marks'].keys()):
        raise ValueError('步生花点名存档不符')
    for key, marked in wave['marks'].items():
        if type(marked) is not int or marked and marked != wave['at'] + MARK_CAST + FLOWERS[int(key)].mark_offset:
            raise ValueError('步生花点名时间不符')
    for key, ground in wave['ground'].items():
        if (not wave['marks'][key] or type(ground) is not list or len(ground) != 5
                or any(type(v) is not int or v < 0 for v in ground) or max(ground[:4]) >= 2**24 or ground[4] > 127):
            raise ValueError('步生花地形存档不符')


@lru_cache(maxsize=4)
def attributes(template):
    path = SOURCE_DIR / f'npc_{template}_{FLOWERS[template].row_offset}.xml'
    return ElementTree.fromstring(path.read_bytes().split(b'>', 1)[0] + b'/>').attrib


def ground_row(physical, wire):
    return [*map(round, physical[:3]), round(wire[2]), physical[3]]


class WuqueOpening(WuquePatterns):
    stage_name = 'opening'

    def __init__(self, mechanic):
        super().__init__(mechanic)
        self.types = SLOTS[mechanic.mid]
        self.root, self.link_spell, self.link_buff = OPENERS[mechanic.mid]
        self.rotation = {self.root: (FLOWER_START, FLOWER_COOLDOWN), TRIPLE: (BURST_START, BURST_COOLDOWN),
                         CUE: (CUE_START, CUE_COOLDOWN), SECTORS: (SECTOR_START, SECTOR_COOLDOWN),
                         CROSS: (SECTOR_START, SECTOR_COOLDOWN)}
        self.seeds = None
        self.paths = None
        self.next_motion = 0.
        self.exit_flow = None

    @property
    def saved(self):
        return self.r.context.get(KEY)

    @property
    def since(self):
        return self.saved['since']

    def active(self):
        return self.m.active() and (opening_hp(*self.boss['hp']) or self.saved is not None and self.saved['closing'] > 0)

    def holding(self):
        if not self.active() or self.saved is None:
            return False
        s = self.saved
        return not s['closing'] and (s['burst'] is not None or s['round'] is not None and len(s['round']['marks']) < len(self.types))

    def draft(self):
        draft = copy.deepcopy(self.r.store.state)
        return draft, draft.travel['instance'][KEY]

    def stage_boundary(self, context, hp, now):
        s = context.get(KEY)
        if s is None or opening_hp(*hp):
            return
        if hp[0] * 100 <= hp[1] * 40:
            del context[KEY]
            return
        if s['closing']:
            return
        wave = s['round']
        if wave:
            wave['ground'] = {key: p for key, p in wave['ground'].items() if int(key) in (BLACK, WHITE)
                              and now < wave['marks'][key] + MARK_MS + TRACK_MS}
        if not wave or not wave['ground']:
            del context[KEY]
            return
        s.update(closing=now, burst=None)
        for template, n in self.nodes.items():
            if str(template) in wave['ground']:
                wave['ground'][str(template)] = ground_row(*unit_position(n, self.r.clock()))

    def source_hit(self, state, skill):
        if skill in LEAVES:
            self.advance_burst(state)
        else:
            state['round']['blast'] = True

    def stage_hit(self, draft, hit, control):
        self.source_hit(draft.travel['instance'][KEY], hit.skill_id)

    def start(self, root, now, point):
        x, y, _, _ = unit_position(self.boss, self.r.clock())[0]
        direction = math.atan2(point[1] - y, point[0] - x)
        draft, s = self.draft()
        s['ready'][str(root)] = now + self.rotation[root][1]
        if root in BURSTS:
            s['burst'] = dict(root=root, at=now, step=0, direction=direction)
        elif root == self.root:
            s['round'] = dict(at=now, direction=direction, marks={}, ground={}, link=0, blast=False)
        packets = self.r._commit(draft)
        if root != CUE:
            packets.append(self.stop_boss(direction))
        self.r.emit('huawuque_opening_cast', instance=self.r.instance, skill=root)
        return [*packets, self.m.cast_visual(root, self.boss['actor'], direction=direction)]

    def mark(self, wave, now, point):
        boss, actor, packets = self.boss['actor'], self.m.actor, []
        for template in self.types:
            f = FLOWERS[template]
            began = wave['at'] + f.mark_offset
            if str(template) not in wave['marks'] and began <= now < began + MARK_CAST and f.mark_skill not in self.previews:
                packets.append(self.m.cast_visual(f.mark_skill, boss, routine=0x21, target=actor))
                self.previews[f.mark_skill] = self.r.flow
        if packets:
            return packets
        for template in self.types:
            f = FLOWERS[template]
            due = wave['at'] + f.mark_offset + MARK_CAST
            if str(template) in wave['marks'] or now < due:
                continue
            landed = point is not None and near(self.boss['physical'], point, 6600, 5000)
            draft, s = self.draft()
            s['round']['marks'][str(template)] = due if landed else 0
            packets.extend(self.r._commit(draft))
            flow = self.previews.pop(f.mark_skill, None)
            if flow is not None:
                packets.append(self.m.cast_visual(f.mark_skill, boss, routine=0x400, flow=flow, target=actor))
            return packets
        return []

    def place(self, wave, now):
        if len(wave['marks']) < len(self.types):
            return []
        live = {key: marked + MARK_MS for key, marked in wave['marks'].items() if marked
                and key not in wave['ground'] and now < marked + MARK_MS + TRACK_MS}
        if not live or now < max(live.values()):
            return []
        if self.seeds is None:
            x, y = self.boss['spawn_physical'][:2]
            points = {}
            for key in live:
                angle = wave['direction'] + FLOWERS[int(key)].angle
                points[key] = round(x + 950 * math.cos(angle)), round(y + 950 * math.sin(angle))
            self.seeds = self.m.terrain(points)
            return []
        answer = self.m.take_ground(self.seeds)
        if answer is None:
            return []
        self.seeds = None
        ground = {key: ground_row(*pose) for key, pose in answer.items() if key in live}
        if not ground:
            return []
        draft, s = self.draft()
        s['round']['ground'].update(ground)
        return self.r._commit(draft)

    def spawn(self, template, wave):
        point = wave['ground'][str(template)]
        x, y, z, wire_z, layer = point
        seed = f'huawuque:{self.r.instance}:{self.since}:flower:{wave["at"]}:{template}'.encode()
        actor = (2 << 48) | int.from_bytes(hashlib.sha256(seed).digest()[:6], 'big')
        attrs = attributes(template)
        name = '步生花黑花' if template in (BLACK, EXTRA_BLACK) else '步生花白花'
        hp = (int(attrs['nMAX_HP']),) * 2
        row = dict(self.boss['row'], template_id=template, name=name, level=int(attrs['nLevel']),
                   original_definition=dict(attributes=attrs))
        n = dict(actor=actor, row=row, physical=(x, y, z, layer), wire=(x, y, wire_z, layer), hp=hp,
                 dingli=(int(attrs['nINIT_DINGLI']), int(attrs['nMAX_DINGLI'])), skill_index=0, step=None)
        packets = [build_npc_spawn(NpcSpawn(actor, template, x, y, wire_z, layer=layer, name=name, hp=hp,
                    level=row['level'], camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))),
                   build_buff_add(actor, 1016, actor, 1016, 0, run_forever=True)]
        self.nodes[template] = n
        if not self.saved['closing']:
            packets.append(self.m.cast_visual(FLOWERS[template].chase_skill, actor, target=self.m.actor))
        self.r.emit('huawuque_flower_spawn', instance=self.r.instance, template=template, actor=actor, point=n['physical'])
        return packets

    def move(self, point):
        at = self.r.clock()
        for node in self.nodes.values():
            if node['step'] is not None and at >= node['step']['end_at']:
                node['physical'], node['wire'] = unit_position(node, at)
                node['step'] = None
        if self.paths is not None:
            answer = self.m.take_ground(self.paths)
            if answer is None:
                return []
            self.paths = None
            packets = []
            for key, (end, wire) in answer.items():
                template = int(key)
                if template not in self.nodes:
                    continue
                n, speed = self.nodes[template], FLOWERS[template].speed
                start = n['physical']
                dx, dy = end[0] - start[0], end[1] - start[1]
                if dx or dy:
                    n['step'] = dict(begin=at, end_at=at + math.hypot(dx, dy) / speed,
                                     start=start, end=end, wire_end=wire)
                    packets.append(build_npc_move(n['actor'], n['wire'], wire, math.atan2(dy, dx), speed=speed))
            return packets
        if point is None or at < self.next_motion:
            return []
        self.next_motion = at + .25
        wanted = {}
        for template, n in self.nodes.items():
            x, y, _, layer = n['physical']
            if n['step'] is not None or point[3] != layer:
                continue
            dx, dy = point[0] - x, point[1] - y
            distance = math.hypot(dx, dy)
            if distance > 50:
                rate = min(distance, FLOWERS[template].speed / 2) / distance
                wanted[str(template)] = round(x + dx * rate), round(y + dy * rate)
        if wanted:
            self.paths = self.m.terrain(wanted)
        return []

    def flags(self, now):
        s, wanted = self.saved, {}
        if s is not None and not s['closing'] and s['round'] is not None:
            wave = s['round']
            for key, mark in wave['marks'].items():
                if not mark:
                    continue
                template = int(key)
                f, source = FLOWERS[template], self.nodes.get(template)
                ends = mark + MARK_MS
                if now < ends:
                    wanted[f.mark] = ends, self.boss['actor']
                elif source is not None and now < ends + TRACK_MS:
                    wanted[f.chase_mark] = ends + TRACK_MS, source['actor']
                    wanted.setdefault(f.line, (ends + TRACK_MS, source['actor']))
            if wave['link'] > now:
                wanted[self.link_buff] = wave['link'], self.boss['actor']
        return self.sync_buffs(wanted, now)

    def flowers(self, wave, now, point):
        if now >= wave['at'] + FLOWER_COOLDOWN:
            draft, s = self.draft()
            s['round'] = None
            return self.r._commit(draft) + self.retire_flowers()
        packets = self.mark(wave, now, point)
        if self.saved['round'] is not wave or packets:
            return packets
        if not wave['link'] and now >= wave['at'] + LINK_AT:
            targeted = point is not None and any(wave['marks'].values()) and near(self.boss['physical'], point, 7000, 2000)
            draft, s = self.draft()
            s['round']['link'] = now + LINK_MS if targeted else -1
            packets = self.r._commit(draft)
            if targeted:
                packets.append(self.m.cast_visual(self.link_spell, self.boss['actor'], target=self.m.actor))
            return packets
        packets = self.place(wave, now)
        if self.saved['round'] is not wave or packets:
            return packets
        for key in wave['ground']:
            template = int(key)
            expires = wave['marks'][key] + MARK_MS + TRACK_MS
            if now >= expires:
                packets.extend(self.retire(template))
            elif template not in self.nodes:
                packets.extend(self.spawn(template, wave))
        return packets or self.move(point)

    def retire(self, template):
        n = self.nodes.pop(template, None)
        return [] if n is None else [build_npc_leave(n['actor'])]

    def retire_flowers(self):
        for req in (self.seeds, self.paths):
            if req is not None:
                self.r.terrain.cancel_height(req)
        self.seeds, self.paths = None, None
        return [packet for template in tuple(self.nodes) for packet in self.retire(template)]

    def close_wave(self, s, now, point):
        age = now - s['closing']
        wave = s['round']
        packets = self.cancel_burst()
        if age >= BLACK_RETIRE:
            draft, _ = self.draft()
            del draft.travel['instance'][KEY]
            return packets + self.r._commit(draft) + self.close_tell(0x200) + self.retire_flowers()
        # 首领 P1 结束信号的原过滤项为追人 AI 20260320/21。
        for added in (EXTRA_BLACK, EXTRA_WHITE):
            packets.extend(self.retire(added))
        for template in (BLACK, WHITE):
            if template == WHITE and age >= WHITE_RETIRE:
                packets.extend(self.retire(template))
                continue
            if str(template) in wave['ground'] and template not in self.nodes:
                packets.extend(self.spawn(template, wave))
            n = self.nodes.get(template)
            if n is not None and n['step'] is not None:
                p = wave['ground'][str(template)]
                n.update(physical=(*p[:3], p[4]), wire=(*p[:2], p[3], p[4]), step=None)
                packets.append(build_npc_stop(n['actor'], n['wire'], 0.))
        n = self.nodes.get(BLACK)
        if n is not None and not wave['blast']:
            if EXIT_TELL <= age < EXIT_IMPACT and self.exit_flow is None:
                packets.append(self.m.cast_visual(EXIT_HIT, n['actor'], routine=0x21))
                self.exit_flow = self.r.flow
            if age >= EXIT_IMPACT and not packets:
                if point is not None and near(n['physical'], point, 6600, 2000):
                    packets = self.hit(n, EXIT_HIT, s['closing'] + EXIT_IMPACT, point, None)
                    if self.saved is not None and self.saved['round']['blast']:
                        packets.extend(self.close_tell(0x400))
                    return packets
                draft, state = self.draft()
                state['round']['blast'] = True
                return self.r._commit(draft) + self.close_tell(0x400)
        return packets

    def close_tell(self, routine):
        flow, self.exit_flow = self.exit_flow, None
        return [] if flow is None else [self.m.cast_visual(EXIT_HIT, self.nodes[BLACK]['actor'], routine=routine, flow=flow)]

    def poll(self, *, position_ready):
        if not self.active():
            if self.nodes or self.previews or self.shown_marks or self.stun_shown or self.paths is not None or self.seeds is not None:
                return self.clear()
            return []
        now = self.m.wall_ms()
        sample = self.r._sample() if position_ready else None
        point = sample[0] if sample is not None else None
        s = self.saved
        if s is None:
            if point is None or not self.boss['aggro']:
                return []
            draft = copy.deepcopy(self.r.store.state)
            draft.travel['instance'][KEY] = dict(since=now, ready={}, burst=None, round=None, closing=0)
            return self.r._commit(draft)
        if s['closing']:
            return self.close_wave(s, now, point) + self.flags(now)
        if s['round'] is not None:
            before = self.r.store.state
            packets = self.flowers(s['round'], now, point)
            if packets or before is not self.r.store.state:
                return packets + self.flags(now)
        if s['burst'] is not None:
            return self.burst(now, point) + self.flags(now)
        if point is None or self.holding() or not self.boss['aggro'] or 'battle_sequence' in self.boss:
            return self.flags(now)
        entry = self.r.c.active[0].entry_skills
        if (not (entry and entry.controlled(self.boss['actor'], include_npc_suppression=False))
                and near(self.boss['physical'], point, 6600, 5000)):
            for root, (offset, _) in self.rotation.items():
                if now >= s['ready'].get(str(root), s['since'] + offset) and (root != self.root or s['round'] is None):
                    return self.start(root, now, point) + self.flags(now)
        return self.flags(now)

    def clear(self):
        packets = self.cancel_burst() + self.close_tell(0x200) + self.retire_flowers()
        if self.stun_shown and self.r.document_control.label == STUN_LABEL:
            self.r.document_control.clear()
        return packets + self.sync_buffs({}, self.m.wall_ms(), clear=True)
