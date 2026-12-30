"""无缺公子显形后的原招式、追人分身和流星落点。"""
import copy
from functools import lru_cache
import hashlib
import json
import math

from literal_skill_books import NATIVE_STATUSES
from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_huawuque_realm import KEY, REVEAL_MS, RealmHit, near
from native_dungeon_packets import build_npc_move, build_npc_stop
from native_dungeon_units import position as unit_position
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn


BASIC = (20261501, 20261502)
TRIPLE, SECTORS, CROSS, CUE = 20261503, 20261508, 20261512, 20261571
FOLLOW, COMET = 20261591, 20261594
FOLLOW_NPC, COMET_NPC = 20260324, 20260325
FOLLOW_CUE, FOLLOW_HIT, COMET_HIT, COMET_FIELD = 20261615, 20261616, 20261598, 20261599
STUN, STUN_LABEL, STUN_MS = 58500, '扇招沉醉', 2000
MARK_MS, FOLLOW_MS, FOLLOW_SPEED, COMET_MS, COMET_FIELD_MS = 5000, 15000, 200, 1300, 5000
# iType16 原组开场触发参数。技能调息取表中 skill length。
ROTATION = {FOLLOW: (1000, 21000), COMET: (4000, 30000), TRIPLE: (6000, 40000),
            SECTORS: (10000, 30000), CROSS: (10000, 30000), CUE: (15000, 15000)}
MARKS = {FOLLOW: (20261592, 58587, FOLLOW_NPC), COMET: (20261595, 58588, COMET_NPC)}
# 20261503 的三个 CastSkill 延时为原值。另两组用共同读条覆盖各自原角度。
BURSTS = {TRIPLE: ((100, 20261504), (1600, 20261505), (3100, 20261506)),
          SECTORS: tuple((0, s) for s in (20261509, 20261510, 20261511)),
          CROSS: tuple((0, s) for s in (20261513, 20261514, 20261515, 20261516))}
LEAVES = frozenset(s for group in BURSTS.values() for _, s in group)
BOUND_LEAVES = LEAVES - {20261504, 20261505, 20261506}
EMPTY = dict(ready={}, burst=None, marks={})


def validate_saved(realm):
    final = realm['final']
    if (not realm['reveal'] or type(final) is not dict or set(final) != set(EMPTY)
            or type(final['ready']) is not dict or type(final['marks']) is not dict):
        raise ValueError('无缺公子末段时序存档不符')
    since = realm['reveal'] + REVEAL_MS
    for sid, time in final['ready'].items():
        if sid not in map(str, ROTATION) or type(time) is not int or time < since:
            raise ValueError('无缺公子末段招式调息不符')
    b = final['burst']
    if b is not None and (type(b) is not dict or set(b) != {'root', 'at', 'direction', 'step'}
            or type(b['root']) is not int or b['root'] not in BURSTS or type(b['at']) is not int or b['at'] < since
            or type(b['direction']) not in (int, float) or not math.isfinite(b['direction'])
            or type(b['step']) is not int or not 0 <= b['step'] < len(BURSTS[b['root']])):
        raise ValueError('无缺公子末段读条存档不符')
    for sid, order in final['marks'].items():
        if (sid not in map(str, MARKS) or type(order) is not dict
                or set(order) != {'marked', 'born', 'ground', 'spent'} or type(order['marked']) is not int
                or order['marked'] < since or type(order['born']) is not int or type(order['spent']) is not bool
                or (order['ground'] is None) != (order['born'] == 0) or order['spent'] and not order['born']):
            raise ValueError('无缺公子末段点名存档不符')
        ground = order['ground']
        if ground is not None and (order['born'] < order['marked'] + MARK_MS or type(ground) is not list
                or len(ground) != 5 or any(type(v) is not int or v < 0 for v in ground)
                or max(ground[:4]) >= 2**24 or ground[-1] > 127):
            raise ValueError('无缺公子末段点名地形不符')


@lru_cache(maxsize=1)
def damage_rows():
    from native_dungeon_huawuque import PLACEMENTS
    rows = json.loads(PLACEMENTS.with_name('skill_rows.json').read_bytes())['rows']
    wanted = LEAVES | {FOLLOW_HIT, COMET_HIT, COMET_FIELD, 20261546, 20261531, 20261562}
    return {row['fields']['m_nSkillID']: row['fields'] for row in rows if row['fields']['m_nSkillID'] in wanted}


@lru_cache(maxsize=1)
def geometry():
    return {skill: dict(modelType=f['m_eSelectModelType'], height=f['m_nSelectHeight'],
                        directionOffset=f['m_fSelectDirectionOffset'], distanceOffset=f['m_fSelectDistanceOffset'],
                        width=f['m_fSelectWide'], range=f['m_fSelectRange'], angle=f['m_fSelectAngle'])
            for skill, f in damage_rows().items()}


@lru_cache(maxsize=1)
def damage_catalog():
    return {'nodes': {str(s): dict(fields={k: f[k] for k in ('m_eLifeDamageType', 'm_fLifeDamageFactor')},
                         selection=dict(range=math.hypot(g['range'], g['height']) if g['height'] else 0xffffff))
                      for s, f in damage_rows().items() for g in (geometry()[s],)}}


class WuquePatterns:
    control_rules = dict.fromkeys(BOUND_LEAVES, (STUN_MS, STUN_LABEL))

    def __init__(self, mechanic):
        self.m, self.r, self.boss = mechanic, mechanic.r, mechanic.boss
        self.nodes = {}
        self.previews = {}
        self.shown_marks = {}
        self.stun_shown = False
        self.issued = None

    @property
    def damage(self):
        return damage_catalog()

    def holding(self):
        return self.active() and self.saved['burst'] is not None

    def owns_source(self, source):
        return self.active() and (source is self.boss or any(node is source for node in self.nodes.values()))

    def stop_boss(self, direction):
        self.r._cancel_walk_query()
        self.boss['physical'], self.boss['wire'] = unit_position(self.boss, self.r.clock())
        self.boss['step'] = None
        return build_npc_stop(self.boss['actor'], self.boss['wire'], direction)

    @staticmethod
    def advance_burst(state):
        b = state['burst']
        b['step'] += 1
        if b['step'] == len(BURSTS[b['root']]):
            state['burst'] = None

    def hit(self, source, skill, now, point, direction):
        receipt = f'huawuque:{self.r.instance}:{self.since}:{self.stage_name}:{source["actor"]}:{skill}:{now}'
        if receipt in self.r.context['casts']:
            return []
        hit = RealmHit(self, source, skill, receipt, direction)
        self.issued = hit
        try:
            return self.r._attack(point, environment=hit)
        finally:
            self.issued = None

    def burst(self, now, point):
        from native_all_dungeon_attacks import inside_npc_shape
        b, packets = self.saved['burst'], []
        direction = b['direction']
        origin = self.boss['physical']
        for offset, skill in BURSTS[b['root']][b['step']:]:
            duration = round(damage_rows()[skill]['m_fCastLength'])
            start = b['at'] + offset
            if start <= now < start + duration and skill not in self.previews:
                packets.append(self.m.cast_visual(skill, self.boss['actor'], routine=0x21, direction=direction))
                self.previews[skill] = self.r.flow
        offset, skill = BURSTS[b['root']][b['step']]
        impact = b['at'] + offset + round(damage_rows()[skill]['m_fCastLength'])
        if packets or now < impact:
            return packets
        if point is not None and inside_npc_shape(geometry()[skill], origin, point, direction):
            packets.extend(self.hit(self.boss, skill, impact, point, direction))
            if not self.active():
                return packets
            if self.saved['burst'] is b:
                if now < impact + 500:
                    return packets
                draft, state = self.draft()
                self.advance_burst(state)
                packets.extend(self.r._commit(draft))
        else:
            draft, state = self.draft()
            self.advance_burst(state)
            packets.extend(self.r._commit(draft))
        flow = self.previews.pop(skill, None)
        if flow is not None:
            packets.append(self.m.cast_visual(skill, self.boss['actor'], routine=0x400, flow=flow, direction=direction))
        return packets

    def sync_buffs(self, wanted, now, *, clear=False):
        actor = self.m.actor
        packets = [build_buff_remove(actor, buff, buff) for buff in self.shown_marks.keys() - wanted.keys()]
        packets.extend(build_buff_add(actor, buff, source, buff, until - now)
                       for buff, (until, source) in wanted.items() if self.shown_marks.get(buff) != (until, source))
        self.shown_marks = wanted
        control = self.r.document_control
        stunned = not clear and control.label == STUN_LABEL and control.stagger_until > self.r.clock()
        if stunned and not self.stun_shown:
            packets.append(build_buff_add(actor, STUN, self.boss['actor'], STUN,
                max(1, round((control.stagger_until - self.r.clock()) * 1000)),
                statuses=((NATIVE_STATUSES['StatusBind'], 1),)))
        elif self.stun_shown and not stunned:
            packets.append(build_buff_remove(actor, STUN, STUN))
        self.stun_shown = stunned
        return packets

    def cancel_burst(self):
        packets = []
        for skill, flow in self.previews.items():
            packets.append(self.m.cast_visual(skill, self.boss['actor'], routine=0x200, flow=flow))
        self.previews.clear()
        return packets


class WuqueFinal(WuquePatterns):
    stage_name = 'final'

    def __init__(self, mechanic):
        super().__init__(mechanic)
        self.queries = {}
        self.motion = None
        self.next_move = 0.

    @property
    def since(self):
        realm = self.m.realm.saved
        return realm['reveal'] + REVEAL_MS if realm and realm['reveal'] else None

    @property
    def saved(self):
        return self.m.realm.saved.get('final', EMPTY)

    def active(self):
        start = self.since
        return start is not None and self.m.wall_ms() >= start and self.m.active()

    def draft(self):
        draft = copy.deepcopy(self.r.store.state)
        state = draft.travel['instance'][KEY].setdefault('final', copy.deepcopy(EMPTY))
        return draft, state

    def start(self, root, now, point):
        b = self.boss
        x, y, _, _ = unit_position(b, self.r.clock())[0]
        direction = math.atan2(point[1] - y, point[0] - x)
        draft, state = self.draft()
        state['ready'][str(root)] = now + ROTATION[root][1]
        if root in BURSTS:
            state['burst'] = dict(root=root, at=now, step=0, direction=direction)
        elif root in MARKS:
            state['marks'][str(root)] = dict(marked=now, born=0, ground=None, spent=False)
        packets = self.r._commit(draft)
        aimed = root in BURSTS
        if aimed:
            packets.append(self.stop_boss(direction))
        packets.append(self.m.cast_visual(root, b['actor'], target=self.m.actor if root in MARKS else None, direction=direction))
        if root in MARKS:
            packets.append(self.m.cast_visual(MARKS[root][0], b['actor'], target=self.m.actor))
        self.r.emit('huawuque_final_cast', instance=self.r.instance, skill=root)
        return packets

    def stage_hit(self, draft, hit, control):
        state = draft.travel['instance'][KEY]['final']
        if hit.skill_id in LEAVES:
            self.advance_burst(state)
        elif hit.skill_id in (FOLLOW_HIT, COMET_HIT):
            root = FOLLOW if hit.skill_id == FOLLOW_HIT else COMET
            state['marks'][str(root)]['spent'] = True

    def ground(self, root, point, now):
        if root not in self.queries:
            if point is not None:
                request = self.m.terrain({str(root): tuple(round(v) for v in point[:2])})
                if request is not None:
                    self.queries[root] = request
            return []
        answer = self.m.take_ground(self.queries[root])
        if answer is None:
            return []
        del self.queries[root]
        if str(root) not in answer:
            return []
        p, w = answer[str(root)]
        draft, state = self.draft()
        state['marks'][str(root)].update(born=now, ground=[*map(round, p[:3]), round(w[2]), p[3]])
        return self.r._commit(draft)

    def spawn(self, root, order, now):
        x, y, z, wire_z, layer = order['ground']
        template = MARKS[root][2]
        seed = f'huawuque:{self.r.instance}:{self.since}:final:{root}:{order["born"]}'.encode()
        actor = (2 << 48) | int.from_bytes(hashlib.sha256(seed).digest()[:6], 'big')
        # 原 20260324 和 20260325 的战斗属性与无缺之境同族单位相同。
        from native_dungeon_huawuque_realm import definitions
        attrs = definitions()[20260321]
        row = dict(self.boss['row'], template_id=template, name='追人分身' if root == FOLLOW else '大流星',
                   level=int(attrs['nLevel']), original_definition=dict(attributes=attrs))
        hp = (int(attrs['nMAX_HP']),) * 2
        node = dict(actor=actor, row=row, physical=(x, y, z, layer), wire=(x, y, wire_z, layer), hp=hp,
                    dingli=(int(attrs['nINIT_DINGLI']), int(attrs['nMAX_DINGLI'])), skill_index=0, step=None,
                    warning=False)
        self.nodes[root] = node
        packets = [build_npc_spawn(NpcSpawn(actor, template, *node['wire'][:3], layer=layer, name=row['name'],
                    hp=hp, level=row['level'], camp=int(attrs['dwGang']), nature=2 if root == FOLLOW else 3)),
                   build_buff_add(actor, 1016, actor, 1016, 0, run_forever=True)]
        if root == FOLLOW:
            # 20261617 同时给玩家追踪标记并登记 15 秒分身倒计时。
            packets.append(self.m.cast_visual(20261617, actor, target=self.m.actor))
            packets.append(build_buff_add(actor, 58606, actor, 58606, max(1, order['born'] + FOLLOW_MS - now)))
        elif now < order['born'] + COMET_MS:
            packets.append(self.m.cast_visual(COMET_HIT, actor, routine=0x21))
        self.r.emit('huawuque_final_source', instance=self.r.instance, template=template, actor=actor, point=node['physical'])
        return packets

    def follow(self, node, point):
        now = self.r.clock()
        if node['step'] is not None and now >= node['step']['end_at']:
            node['physical'], node['wire'] = unit_position(node, now)
            node['step'] = None
        if self.motion is not None:
            answer = self.m.take_ground(self.motion)
            if answer is None:
                return []
            self.motion = None
            if 'final_follow' not in answer:
                return []
            end, wire = answer['final_follow']
            start = node['physical']
            dx, dy = end[0] - start[0], end[1] - start[1]
            if dx or dy:
                node['step'] = dict(begin=now, end_at=now + math.hypot(dx, dy) / FOLLOW_SPEED,
                                    start=start, end=end, wire_end=wire)
                return [build_npc_move(node['actor'], node['wire'], wire, math.atan2(dy, dx), speed=FOLLOW_SPEED)]
        if point is None or now < self.next_move or node['step'] is not None or point[3] != node['physical'][3]:
            return []
        x, y = node['physical'][:2]
        dx, dy = point[0] - x, point[1] - y
        distance = math.hypot(dx, dy)
        self.next_move = now + .25
        if distance > 50:
            step = min(100, distance)
            self.motion = self.m.terrain(dict(final_follow=(round(x + dx * step / distance), round(y + dy * step / distance))))
        return []

    def retire(self, root):
        request = self.queries.pop(root, None)
        if request is not None:
            self.r.terrain.cancel_height(request)
        if root == FOLLOW and self.motion is not None:
            self.r.terrain.cancel_height(self.motion)
            self.motion = None
        node = self.nodes.pop(root, None)
        return [] if node is None else [build_npc_leave(node['actor'])]

    def marker(self, root, order, now, point):
        born = order['born']
        if not born and now < order['marked'] + MARK_MS:
            return []
        duration = FOLLOW_MS if root == FOLLOW else COMET_FIELD_MS
        if (not born and now >= order['marked'] + MARK_MS * 2) or born and (now >= born + duration + 500 or root == FOLLOW and order['spent']):
            draft, state = self.draft()
            del state['marks'][str(root)]
            return self.r._commit(draft) + self.retire(root)
        if not born:
            return self.ground(root, point, now)
        if root not in self.nodes:
            return self.spawn(root, order, now)
        node = self.nodes[root]
        age = now - born
        if root == FOLLOW and age < FOLLOW_MS - 1000:
            return self.follow(node, point)
        if root == FOLLOW and not node['warning']:
            node['physical'], node['wire'] = unit_position(node, self.r.clock())
            node['step'], node['warning'] = None, True
            return [build_npc_stop(node['actor'], node['wire'], 0.),
                    self.m.cast_visual(FOLLOW_CUE, node['actor'], routine=0x21)]
        delay = FOLLOW_MS if root == FOLLOW else COMET_MS
        if age < delay:
            return []
        skill = FOLLOW_HIT if root == FOLLOW else COMET_HIT
        if order['spent']:
            skill = COMET_FIELD
            due = born + delay + 1000 * ((age - delay) // 1000)
            if due == born + delay:
                return []
        else:
            due = born + delay
        g = geometry()[skill]
        if point is not None and near(node['physical'], point, g['range'], g['height']):
            packets = self.hit(node, skill, due, point, None)
            if packets or now < due + 500:
                return packets
        if not order['spent']:
            draft, state = self.draft()
            state['marks'][str(root)]['spent'] = True
            return self.r._commit(draft)
        return []

    def flags(self, now, *, clear=False):
        wanted = {}
        if not clear and self.active():
            for key, order in self.saved['marks'].items():
                root = int(key)
                mark_until = order['marked'] + MARK_MS
                if now < mark_until:
                    wanted[MARKS[root][1]] = (mark_until, self.boss['actor'])
                if root == FOLLOW:
                    until = order['born'] + FOLLOW_MS if order['born'] else order['marked'] + MARK_MS + FOLLOW_MS
                    if now < until:
                        wanted[58517] = (until, self.nodes[FOLLOW]['actor'] if FOLLOW in self.nodes else self.boss['actor'])
        return self.sync_buffs(wanted, now, clear=clear)

    def poll(self, *, position_ready):
        if not self.active():
            return []
        now = self.m.wall_ms()
        sample = self.r._sample() if position_ready else None
        point = sample[0] if sample is not None else None
        packets = []
        for root, order in self.saved['marks'].items():
            before = self.r.store.state
            packets = self.marker(int(root), order, now, point)
            if packets or self.r.store.state is not before:
                return packets + self.flags(now)
        if self.saved['burst'] is not None:
            packets.extend(self.burst(now, point))
        elif point is not None and self.boss['aggro'] and 'battle_sequence' not in self.boss:
            entry = self.r.c.active[0].entry_skills
            if not (entry and entry.controlled(self.boss['actor'], include_npc_suppression=False)):
                origin = self.boss['physical']
                if near(origin, point, 6600, 5000):
                    for root, (offset, _) in ROTATION.items():
                        if (now >= self.saved['ready'].get(str(root), self.since + offset)
                                and str(root) not in self.saved['marks']):
                            packets.extend(self.start(root, now, point))
                            break
        return packets + self.flags(now)

    def clear(self):
        packets = self.flags(self.m.wall_ms(), clear=True)
        for root in MARKS:
            packets.extend(self.retire(root))
        packets.extend(self.cancel_burst())
        if self.r.document_control.label == STUN_LABEL:
            self.r.document_control.clear()
        return packets
