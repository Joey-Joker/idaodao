"""律总管59%萧无怠。挑战寻找假身并分开放雾，普通直接助阵。"""
import copy
import math
from dataclasses import replace

from native_all_dungeon_attacks import inside_npc_shape
from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_lvxiangchuan import KEY, LAST_THRESHOLD, MIST_TARGETS, XIAO_THRESHOLD, LvHit, box_actor, resources
from native_dungeon_packets import build_npc_stop
from native_dungeon_units import position
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn


REAL, DOUBLE = MIST_TARGETS
ALLY, CENTER = 1053, 1000
CLOUDS = range(1037, 1049)
CAST, REVEAL, POISON = 20263578, 20263579, 20263581
CLOAK, HIDDEN, MARK, VENOM = 60626, 60547, 60546, 60596
FRIENDLY, EXPOSED = 60652, 60653
TARGETS = {REAL: 20262308, DOUBLE: 20262309}
DROPS = (6000, 12000, 18000, 24000)
FLOOD_PULSES = 5


def maximum(slot):
    return int(resources()['mist'][str(TARGETS[slot])]['attributes']['nMAX_HP'])


def validate_mist(context):
    s = context[KEY]
    if context['map_id'] != 202591 or set(s) != {
            'phase', 'start_ms', 'found', 'drops', 'outcome', 'next_ms', 'pulses'}:
        raise ValueError('萧无怠毒雾阶段与难度不符')
    if (any(type(s[k]) is not int or s[k] < 0 for k in ('start_ms', 'next_ms', 'pulses'))
            or s['next_ms'] < s['start_ms'] or type(s['found']) is not bool
            or s['outcome'] not in ('search', 'won', 'wrong', 'timeout')
            or s['pulses'] > FLOOD_PULSES or s['pulses'] and s['outcome'] in ('search', 'won')
            or type(s['drops']) is not list or len(s['drops']) > len(DROPS)
            or any(type(v) is not int or v != 0 and v not in CLOUDS for v in s['drops'])):
        raise ValueError('萧无怠毒雾计时或放置进度不符')
    for slot in MIST_TARGETS:
        actor = box_actor(context['id'], slot)
        hp = context['hp'].get(str(actor))
        floor = 1 if slot == REAL else maximum(slot) * 9 // 100
        if (hp is None or hp[1] != maximum(slot) or hp[0] < floor or actor in context['dead']
                or slot == REAL and (hp[0] < hp[1]) != (s['outcome'] == 'wrong')
                or slot == DOUBLE and (not s['found'] and hp[0] != hp[1] or
                    s['outcome'] in ('search', 'won') and (hp[0] == floor) != (s['outcome'] == 'won'))):
            raise ValueError('萧无怠本体或假身气血与进度不符')


class XiaoWuDai:
    def __init__(self, owner):
        self.m, self.r, self.boss = owner, owner.r, owner.boss
        self.player = self.r.mall.actor
        self.ids = {slot: box_actor(self.r.instance, slot) for slot in MIST_TARGETS}
        self.nodes, self.props = {}, {}
        self.ally = resources()['mist']['20262715' if owner.mid == 202590 else '20262315']
        self.cloud = resources()['mist']['20262706' if owner.mid == 202590 else '20262306']
        self.duration = resources()['skills'][str(CAST)]['windup_ms']
        self.delay = resources()['mist'][str(TARGETS[DOUBLE])]['cast_delay_ms']
        self.assist_ms = dict(self.ally['birth_buffs'])[301402]
        self.level = None
        self.marked = self.poisoned = self.exposed = self.flooded = False

    @property
    def state(self):
        return self.m.saved

    @property
    def hidden_at(self):
        # 避开萧无怠本体所在的一列，让角色能独立选择假身。
        return 1037 + (self.r.instance + self.state['start_ms'] // 1000) % 8

    def shape(self, level):
        return resources()['skills'][str(20263582 + level)]['geometry']

    def deadline(self, s):
        return s['start_ms'] + self.delay + self.duration

    def supported(self, where, wall):
        return wall < self.state['until_ms'] and inside_npc_shape(
            self.shape(0), self.boss['spawn_physical'], where, 0.)

    def project(self, npc):
        s = self.state
        if npc.actor_id == self.boss['actor']:
            if s['phase'] == 'cleared':
                return replace(npc, hp_floor=min(npc.hp, npc.max_hp * XIAO_THRESHOLD // 100))
            if s['phase'] == 'mist':
                return replace(npc, visible=False, hp_floor=npc.hp, dingli_locked=True)
            npc = replace(npc, hp_floor=min(npc.hp, npc.max_hp * LAST_THRESHOLD // 100))
            if (s['phase'] == 'assist' and 'xiao-60653' not in npc.adapter_notes
                    and self.supported(npc.position, self.m.wall_ms())):
                return replace(npc, hp_damage_multiplier=npc.hp_damage_multiplier * 1.1,
                               adapter_notes=(*npc.adapter_notes, 'xiao-60653'))
        if s['phase'] == 'mist' and npc.actor_id in self.ids.values():
            if s['outcome'] != 'search' or self.m.wall_ms() >= self.deadline(s):
                return replace(npc, hp_floor=npc.hp)
            return replace(npc, hp_floor=1 if npc.actor_id == self.ids[REAL] else npc.max_hp * 9 // 100)
        return npc

    def stage_hits(self, context):
        # 和职业伤害共用一次提交，防止封顶后到下次轮询之间跨过读条终点。
        s = context[KEY]
        if s['outcome'] != 'search':
            return
        hp = context['hp']
        if hp[str(self.ids[REAL])][0] < maximum(REAL):
            s.update(outcome='wrong', next_ms=self.m.wall_ms())
        elif hp[str(self.ids[DOUBLE])][0] == maximum(DOUBLE) * 9 // 100:
            wall = self.m.wall_ms()
            if wall < self.deadline(s):
                s['outcome'] = 'won'
            else:
                s.update(outcome='timeout', next_ms=wall)

    def commit(self, state, *, reset=False):
        draft = copy.deepcopy(self.r.store.state)
        ctx = draft.travel['instance']
        ctx[KEY] = state
        for slot, actor in self.ids.items():
            if reset:
                ctx['hp'][str(actor)] = [maximum(slot)] * 2
            elif state['phase'] != 'mist':
                ctx['hp'].pop(str(actor), None)
        return self.r._commit(draft)

    def prop(self, slot, template, p, buffs):
        actor = self.props[slot] = box_actor(self.r.instance, slot)
        attrs = template['attributes']
        npc = NpcSpawn(actor, template['template'], *p[:3], layer=p[3], instance_id=slot,
                       name=attrs['szName'], level=int(attrs['nLevel']),
                       camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))
        return [build_npc_spawn(npc), *(build_buff_add(actor, k, actor, k, ms, run_forever=not ms) for k, ms in buffs)]

    def install(self, wall):
        r, boss = self.r, self.boss
        r._cancel_walk_query()
        packets = r._interrupt_boss_stage(boss, r.clock())
        boss.update(physical=boss['spawn_physical'], wire=boss['spawn_wire'], step=None)
        packets += [build_npc_stop(boss['actor'], boss['wire'], 0.),
                    build_buff_add(boss['actor'], CLOAK, boss['actor'], CLOAK, 0, run_forever=True)]
        for slot in CLOUDS:
            p = self.m.ground[slot]
            packets += self.prop(slot, self.cloud, (p['x'], p['y'], p['wire_z'], p['layer']), self.cloud['birth_buffs'])
        self.level = 0
        for slot, ident in TARGETS.items():
            actor = self.ids[slot]
            template = resources()['mist'][str(ident)]
            p = self.m.ground[self.hidden_at if slot == DOUBLE else slot]
            node, spawn = self.m.combat_node(slot, p, actor, template)
            self.nodes[slot] = node
            packets += spawn
            for buff, ms in dict(template['birth_buffs']).items():
                if buff != HIDDEN or not self.state['found']:
                    packets.append(build_buff_add(actor, buff, actor, buff, ms, run_forever=not ms))
            if slot == REAL or self.state['found']:
                r.dungeon_units[actor] = node
        if self.state['outcome'] == 'search':
            x, y = self.nodes[DOUBLE]['physical'][:2]
            cx, cy = boss['physical'][:2]
            sector = ('西' if x < cx else '东') + ('南' if y < cy else '北')
            packets += r._notice(f'进入{sector}侧毒雾寻找假身，缩圈结束前将假身打至9%。红圈分开放入不同毒雾。')
            packets += self.sync(wall)
        return packets

    def sync(self, wall):
        s = self.state
        packets = []
        failed = s['outcome'] in ('wrong', 'timeout')
        if failed:
            level = 15
            if not self.flooded:
                packets.extend(self.m.visuals.end(CAST, 0x400))
                reason = '误伤萧无怠本体' if s['outcome'] == 'wrong' else '假身缩圈结束'
                packets += self.r._notice(f'{reason}，毒雾覆盖全场！')
                self.flooded = True
        else:
            elapsed = wall - s['start_ms'] - self.delay
            if 0 <= elapsed < self.duration and CAST not in self.m.visuals.opened:
                packets.append(self.m.visuals.begin(self.r, CAST, CAST, self.ids[DOUBLE], routine=0x21))
            # 原表16档半径3至18米，单人每两秒扩一档，正确分散回退三档。
            distinct = len(set(s['drops']) - {0})
            level = min(15, max(0, elapsed * 15 // self.duration + 2 * (len(s['drops']) - distinct) - 3 * distinct))
        if level != self.level:
            for slot in CLOUDS:
                actor = self.props[slot]
                packets += [build_buff_remove(actor, 60530 + self.level, 60530 + self.level),
                            build_buff_add(actor, 60530 + level, actor, 60530 + level, 0, run_forever=True)]
            self.level = level
        remaining = 0
        if not failed and len(s['drops']) < len(DROPS):
            remaining = DROPS[len(s['drops'])] - (wall - s['start_ms'])
        marked = 0 < remaining <= 3000
        if marked != self.marked:
            self.marked = marked
            if marked:
                packets.append(build_buff_add(self.player, MARK, self.ids[REAL], MARK, remaining))
                packets += self.r._notice('红圈点名，请前往尚未放置过的毒雾。')
            else:
                packets.append(build_buff_remove(self.player, MARK, MARK))
        return packets

    def nearest(self, physical):
        slot = min(CLOUDS, key=lambda k: math.dist(physical[:2], resources()['points'][str(k)]))
        p = self.m.ground[slot]
        if inside_npc_shape(self.shape(self.level), (p['x'], p['y'], p['physical_z'], p['layer']), physical, 0.):
            return slot
        return 0

    def exposure(self, inside):
        packets = []
        if self.poisoned != inside:
            self.poisoned = inside
            packets.append(build_buff_add(self.player, VENOM, self.ids[REAL], VENOM, 0, run_forever=True)
                           if inside else build_buff_remove(self.player, VENOM, VENOM))
        return packets

    def assist(self, wall):
        packets = []
        if self.state['phase'] != 'assist':
            packets += self.commit(dict(phase='assist', until_ms=wall + self.assist_ms))
            packets += self.cleanup()
        if ALLY not in self.props:
            p = self.m.ground[ALLY]
            buffs = [(k, self.state['until_ms'] - wall if ms else 0) for k, ms in self.ally['birth_buffs']]
            packets += self.prop(ALLY, self.ally, (p['x'], p['y'], p['wire_z'], p['layer']), buffs)
            packets += self.prop(CENTER, self.cloud, self.boss['spawn_wire'], [(2122, 0), (FRIENDLY, 0),
                                                                                (60610, 0), (2307, 0), (1016, 0)])
            packets += self.r._notice('萧无怠前来助阵，将律总管留在场中毒雾里可提高10%伤害。')
        active = self.supported(position(self.boss, self.r.clock())[0], wall)
        if self.exposed != active:
            self.exposed = active
            boss = self.boss['actor']
            packets.append(build_buff_add(boss, EXPOSED, self.props[ALLY], EXPOSED, self.state['until_ms'] - wall)
                           if active else build_buff_remove(boss, EXPOSED, EXPOSED))
        return packets or None

    def poll(self, physical, wall, now):
        s = self.state
        if s['phase'] == 'xiao_done':
            return None
        if s['phase'] == 'cleared' and self.boss['hp'][0] > self.boss['hp'][1] * XIAO_THRESHOLD // 100:
            return None
        if s['phase'] == 'assist' and wall >= s['until_ms']:
            return self.commit(dict(phase='xiao_done')) + self.cleanup()
        slots = [ALLY]
        if self.m.mid == 202591 and s['phase'] != 'assist':
            slots.extend((REAL, *CLOUDS))
        if self.m.take_ground(now, {i: resources()['points'][str(i)] for i in slots}) is None:
            return []
        if self.m.mid == 202590 or s['phase'] == 'assist' or s.get('outcome') == 'won':
            return self.assist(wall)
        if s['phase'] == 'cleared' or s['pulses'] == FLOOD_PULSES and wall >= s['next_ms']:
            fresh = dict(phase='mist', start_ms=wall, found=False, drops=[], outcome='search',
                         next_ms=wall + 1000, pulses=0)
            return self.commit(fresh, reset=True) + self.cleanup() + self.install(wall)
        if not self.nodes:
            return self.install(wall)
        searching = s['outcome'] == 'search'
        if searching and wall >= self.deadline(s):
            return self.commit(dict(s, outcome='timeout', next_ms=wall)) + self.sync(wall)
        if searching and not s['found'] and inside_npc_shape(
                self.shape(0), self.nodes[DOUBLE]['physical'], physical, 0.):
            packets = self.commit(dict(s, found=True))
            actor = self.ids[DOUBLE]
            self.r.dungeon_units[actor] = self.nodes[DOUBLE]
            return packets + [build_buff_remove(actor, HIDDEN, HIDDEN), self.m.cast(REVEAL, actor)] + self.r._notice(
                '发现萧无怠假身，集中攻击至9%！')
        if searching and len(s['drops']) < len(DROPS) and wall - s['start_ms'] >= DROPS[len(s['drops'])]:
            slot = self.nearest(physical) if self.marked else 0
            packets = self.commit(dict(s, drops=[*s['drops'], slot]))
            message = '毒雾范围缩小。' if slot and slot not in s['drops'] else '红圈未分散，毒雾扩散！'
            return packets + self.sync(wall) + self.r._notice(message)
        packets = self.sync(wall)
        inside = bool(self.nearest(physical)) if searching else True
        packets += self.exposure(inside)
        if packets or not inside or wall < s['next_ms']:
            return packets
        after = dict(s, next_ms=wall + 1000, pulses=s['pulses'] + int(not searching))
        receipt = f"lv-mist:{s['start_ms']}:{s['outcome']}:{s['next_ms']}"
        hit = LvHit(self.m, REAL, POISON, 0., receipt, after)
        self.m.issued = hit
        try:
            packets += self.r._attack(physical, environment=hit)
        finally:
            self.m.issued = None
        return packets

    def cleanup(self, *, send_leave=True):
        packets = self.m.visuals.end(CAST, 0x200)
        if self.nodes:
            boss = self.boss['actor']
            packets.append(build_buff_remove(boss, CLOAK, CLOAK))
        for node in self.nodes.values():
            actor = node['actor']
            if self.r.dungeon_units.pop(actor, None) is None or send_leave:
                packets.append(build_npc_leave(actor))
        self.nodes.clear()
        packets.extend(build_npc_leave(actor) for actor in self.props.values())
        self.props.clear()
        for shown, actor, buff in ((self.marked, self.player, MARK), (self.poisoned, self.player, VENOM),
                                   (self.exposed, self.boss['actor'], EXPOSED)):
            if shown:
                packets.append(build_buff_remove(actor, buff, buff))
        self.level = None
        self.marked = self.poisoned = self.exposed = self.flooded = False
        return packets
