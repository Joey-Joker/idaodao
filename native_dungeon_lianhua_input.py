"""莲华四首领原技能入口；资格与表现只投影已提交的单人机制状态。"""
import hashlib
import math

from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add, build_buff_remove, build_buff_update
from skill_protocol import decode_cast_request, build_cast_visual_probe
from skill_support import build_cast_failure

SKILLS = {112931: 'situyin', 113528: 'tangxuanling', 113129: 'jiuchi', 113313: 'shichenzhou'}


def current(runtime):
    from native_dungeon_situyin import Situyin
    from native_dungeon_tangxuanling import Tangxuanling
    from native_dungeon_jiuchi import Jiuchi
    from native_dungeon_shichenzhou import Shichenzhou
    mechanic = getattr(runtime, 'document_mechanics', None)
    return mechanic if type(mechanic) in (Situyin, Tangxuanling, Jiuchi, Shichenzhou) else None


def handle_request(coordinator, mid, inner):
    if mid != 0x172 or len(inner) < 39:
        return None
    skill = int.from_bytes(inner[32:36], 'big')
    if skill not in SKILLS:
        return None
    m = current(coordinator.dungeon)
    if m is None or m.native.skill != skill:
        return [build_cast_failure(skill, int.from_bytes(inner[36:38], 'big'))]
    return m.native.request(inner)


class NativeLianhua:
    def __init__(self, mechanic, skill):
        self.m, self.r, self.skill = mechanic, mechanic.r, skill
        self.actor = self.r.mall.actor
        self.granted = False
        self.buffs = {}
        self.cast = None
        self.pending = None

    def finish_pending(self, *, closing=False):
        if self.pending is None:
            return []
        cid, flow, direction, target = self.pending
        if cid in self.m.commands:
            self.pending = None
            return [build_cast_visual_probe(self.skill, self.actor, flow, routine=0x101,
                                             caster_direction=direction, target=target)]
        if closing or not any(j['kind'] == 'wrong_flower' and j['command'] == cid for j in self.m.jobs.values()):
            self.pending = None
            return [build_cast_failure(self.skill, flow)]
        return []

    def _finish_cast(self):
        if self.cast is None:
            return []
        flow, direction, channel = self.cast
        self.cast = None
        return [build_cast_visual_probe(self.skill, self.actor, flow,
                                        routine=0x400 if channel['completed'] else 0x200,
                                        caster_direction=direction)]

    def clear(self):
        packets = self.finish_pending(closing=True) + self._finish_cast()
        packets += [build_buff_remove(actor, buff, buff) for actor, buff in sorted(self.buffs)]
        if self.granted:
            packets.append(build_skill_change(self.skill, forget=True, source_type=1))
        self.buffs = {}
        self.granted = False
        return packets

    def projection(self):
        m, now = self.m, self.r.clock()
        view = m.state(native=True) if self.skill == 113313 else m.state()
        if view is None:
            return False, {}, []
        operations = [op['id'] for op in view['operations'] if op['enabled']]
        buffs = {}

        def add(actor, buff, until=None, layers=1):
            if until is None or until > now:
                buffs[actor, buff] = (until, layers)

        granted = bool(operations)
        if self.skill == 112931:
            mark = m.mark
            granted = mark is not None and mark['remaining'] > 0 and now < mark['expires']
            if granted:
                add(self.actor, 32514, mark['expires'])
            if operations:
                add(self.actor, 32531)
            for node in m.nodes.values():
                if node['kind'] == 'seat' and not node['occupied']:
                    add(node['actor'], 32503, node['expires'])
                    add(node['actor'], 32504, node['expires'])
                    # 复用同本原计时表现；倒计时取Buff剩余时间，MaxStack保持1。
                    add(node['actor'], 32751, node['expires'])
                elif node['kind'] == 'gold' and m.gold_active:
                    add(node['actor'], 32516)
        elif self.skill == 113528:
            granted = granted or m.channel is not None
            if granted:
                add(self.actor, 33100, m.world['deadline'])
            if m.world is not None and not m.world.get('resolving'):
                add(m.world['gold'], 33119, m.world['deadline'])
                add(m.world['monk'], 33112, m.world['deadline'])
        elif self.skill == 113129:
            granted = granted or m.channel is not None
            if granted:
                add(self.actor, 32711)
            # 原冻结Buff禁用攻击；挂在同位置可击杀冰体上，保留单人真实破冰。
            if m.ice is not None and m.ice in m.nodes and m.nodes[m.ice]['hp'][0] > 0:
                add(m.ice, 32712)
                if m.bind:
                    add(m.ice, 32700)
            if m.world is not None and not m.world_clear:
                add(self.actor, {'fire': 32715, 'wind': 32716, 'water': 32717}[m.world['kind']])
            if m.final_deadline is not None and m.final_deadline > now:
                add(self.actor, 32751, m.final_deadline)
        else:
            # 32901/2为无属性、无禁攻回调的原黑白标记。32912/13不能当纯表现使用。
            color = m.mark if m.mark and now < m.mark['until'] else m.absorbed
            if color is not None:
                add(self.actor, 32901 if color['color'] == 'black' else 32902, color['until'])
            for node in m.nodes.values():
                if node['hp'][0] <= 0 or node['expires'] <= now:
                    continue
                buff = {'flower': (32907, 32908), 'circle': (32921, 32922), 'clone': (32901, 32902)}[node['kind']][node['color'] == 'white']
                add(node['actor'], buff, node['expires'] if math.isfinite(node['expires']) else None)
            # 原花Buff负责附近选中目标的DynamicSkill，临时学习负责有效技能组。
            granted = m.phase == 0 and any(n['kind'] == 'flower' and n['expires'] > now and n['hp'][0] > 0 for n in m.nodes.values())
        return granted, buffs, operations

    def sync(self):
        if not self.m.active():
            return self.clear()
        granted, wanted, _ = self.projection()
        now = self.r.clock()
        packets = self.finish_pending()
        if self.cast is not None and self.m.channel is not self.cast[2]:
            packets.extend(self._finish_cast())
        for actor, buff in sorted(self.buffs.keys()-wanted.keys()):
            packets.append(build_buff_remove(actor, buff, buff))
        if granted != self.granted:
            packets.append(build_skill_change(self.skill, forget=not granted, source_type=1))
        for (actor, buff), value in sorted(wanted.items()):
            until, layers = value
            duration = 0 if until is None else max(1, math.ceil((until-now)*1000))
            old = self.buffs.get((actor, buff))
            if old is None:
                packets.append(build_buff_add(actor, buff, self.actor, buff, duration,
                                              layers=layers, run_forever=until is None))
            elif old != value:
                if until is not None and old[0] is not None:
                    packets.append(build_buff_update(actor, buff, buff, duration, layers=layers))
                else:
                    packets += [build_buff_remove(actor, buff, buff),
                                build_buff_add(actor, buff, self.actor, buff, duration,
                                               layers=layers, run_forever=until is None)]
        self.buffs, self.granted = wanted, granted
        return packets

    def request(self, inner):
        if int.from_bytes(inner[16:24], 'big') != self.actor:
            return []
        flow = int.from_bytes(inner[36:38], 'big')
        try:
            req = decode_cast_request(inner)
        except ValueError:
            return [build_cast_failure(self.skill, flow)]
        cid = hashlib.sha256(self.m.token.encode()+inner).hexdigest()[:32]
        if cid in self.m.commands:
            return []
        if self.pending is not None:
            return [] if self.pending[0] == cid else [build_cast_failure(self.skill, flow)]
        available, _, operations = self.projection()
        if (req['spell_id'] != self.skill or req['sequence_id'] not in (0, self.skill)
                or req['target_type'] not in (0, 1, 3, 5, 6) or req['interact_positions']
                or not math.isfinite(req['caster_direction']) or not math.isfinite(req['caster_level_direction'])
                or not self.granted or not available or not operations):
            return [build_cast_failure(self.skill, flow)]
        explicit = int(req['target_raw'], 16) if req['target_type'] in (1, 5) else 0
        selected = req['selected_target_id']
        target = 0
        if self.skill == 113313:
            target = explicit or selected
            operation = 'flower:'+str(target)
            if selected not in (0, target) or operation not in operations:
                return [build_cast_failure(self.skill, flow)]
        elif self.skill == 112931:
            # 原自身范围技能不把当前攻击选中目标当成佛座；只选脚边可用座。
            candidates = [self.m.nodes[int(op.split(':')[1])] for op in operations]
            point = self.r._sample()[0]
            node = min(candidates, key=lambda n: (math.dist(point[:3], n['physical'][:3]), n['actor']))
            if explicit not in (0, self.actor, node['actor']):
                return [build_cast_failure(self.skill, flow)]
            operation = 'sit:'+str(node['actor'])
        else:
            actors = {0, self.actor}
            if self.skill == 113528:
                actors.update((self.m.world['gold'], self.m.world['monk']))
            if explicit not in actors:
                return [build_cast_failure(self.skill, flow)]
            operation = operations[0]
        packets = self.m.interact(operation, self.m.token, self.m.round, cid, native=True)
        # 同色花走真实来袭Store；职业接收未完成时不能提前确认或消费请求。
        if cid not in self.m.commands:
            self.pending = (cid, flow, req['caster_direction'], target)
            return packets
        channel = self.skill in (113528, 113129)
        if channel:
            packets.extend(self._finish_cast())
            self.cast = (flow, req['caster_direction'], self.m.channel)
        packets.append(build_cast_visual_probe(self.skill, self.actor, flow, routine=0x100 if channel else 0x101,
                                               caster_direction=req['caster_direction'], target=target or None))
        packets.extend(self.sync())
        return packets
