"""雨夜原生挣脱、采药入口；只发布已提交的机制状态。"""
import hashlib
import math

from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add, build_buff_remove, build_buff_update
from literal_skill_books import NATIVE_STATUSES
from skill_protocol import decode_cast_request, build_cast_visual_probe
from skill_support import build_cast_failure

SKILLS = frozenset((112338, 112735, 112736, 112737, 112738))


def current(runtime):
    from native_dungeon_guibuyang import Guibuyang
    from native_dungeon_shenguhong import Shenguhong
    mechanic = getattr(runtime, 'document_mechanics', None)
    return mechanic if type(mechanic) in (Guibuyang, Shenguhong) else None


def handle_request(coordinator, mid, inner):
    if mid != 0x172 or len(inner) < 39:
        return None
    skill = int.from_bytes(inner[32:36], 'big')
    if skill not in SKILLS:
        return None
    m = current(coordinator.dungeon)
    if m is None:
        return [build_cast_failure(skill, int.from_bytes(inner[36:38], 'big'))]
    return m.native.request(skill, inner)


class NativeYuye:
    def __init__(self, mechanic, kind):
        self.m, self.r, self.kind = mechanic, mechanic.r, kind
        self.actor = self.r.mall.actor
        self.granted = set()
        self.buffs = {}
        self.ready = 0.
        self.skill_ready = {}

    def clear(self):
        packets = [build_buff_remove(actor, buff, buff) for actor, buff in sorted(self.buffs)]
        packets += [build_skill_change(skill, forget=True, source_type=1) for skill in sorted(self.granted)]
        self.buffs = {}
        self.granted = set()
        self.ready = 0.
        self.skill_ready = {}
        return packets

    def projection(self):
        m, now = self.m, self.r.clock()
        if not m.active():
            return set(), {}
        if self.kind == 'struggle':
            if m._bound():
                return {112338}, {(self.actor, 31922): self.r.document_control.stagger_until}
            return set(), {}
        carry = m.carry if m.carry is not None and now < m.carry['until'] else None
        skills, buffs = set(), {}
        for node in m.nodes.values():
            if node['kind'] == 'medicine' and now >= node['ready'] and (carry is None or carry['type'] != node['medicine_type']):
                index = node['medicine_type']
                skills.add(112735 + index)
                buffs[node['actor'], 32308 + index] = None
            elif node['kind'] == 'poison' and now >= node['active_at']:
                stage = m.poison_stage(node)
                until = None if stage == m.rules['poison']['maximum_stage'] else node['stage_at'] + (stage-node['poison_stage']+1)*m.rules['poison']['growth_interval']
                buffs[node['actor'], 32316+node['poison_type']+4*stage] = until
        if carry is not None:
            buffs[self.actor, 32312 + carry['type']] = carry['until']
        return skills, buffs

    def sync(self):
        wanted_skills, wanted = self.projection()
        packets = [build_buff_remove(actor, buff, buff) for actor, buff in sorted(self.buffs.keys() - wanted.keys())]
        packets += [build_skill_change(skill, forget=True, source_type=1) for skill in sorted(self.granted - wanted_skills)]
        packets += [build_skill_change(skill, forget=False, source_type=1) for skill in sorted(wanted_skills - self.granted)]
        now = self.r.clock()
        for (actor, buff), until in sorted(wanted.items()):
            duration = 0 if until is None else max(1, math.ceil((until-now)*1000))
            if (actor, buff) not in self.buffs:
                statuses = ((NATIVE_STATUSES['StatusBind'], 1),) if buff == 31922 else ()
                packets.append(build_buff_add(actor, buff, self.actor, buff, duration,
                                              run_forever=until is None, statuses=statuses))
            elif self.buffs[actor, buff] != until:
                packets.append(build_buff_update(actor, buff, buff, duration, layers=1))
        self.granted, self.buffs = wanted_skills, wanted
        return packets

    def request(self, skill, inner):
        if int.from_bytes(inner[16:24], 'big') != self.actor:
            return []
        flow = int.from_bytes(inner[36:38], 'big')
        failure = [build_cast_failure(skill, flow)]
        try:
            req = decode_cast_request(inner)
        except ValueError:
            return failure
        cid = hashlib.sha256(self.m.token.encode()+inner).hexdigest()[:32]
        if cid in self.m.commands:
            return []
        skills, _ = self.projection()
        if (skill not in self.granted or skill not in skills
                or req['sequence_id'] not in (0, skill)
                or req['target_type'] not in (0, 1, 3, 5, 6) or req['interact_positions']
                or not math.isfinite(req['caster_direction']) or not math.isfinite(req['caster_level_direction'])):
            return failure
        explicit = int(req['target_raw'], 16) if req['target_type'] in (1, 5) else 0
        selected, target = req['selected_target_id'], 0
        view = self.m.state(native=True)
        if view is None:
            return failure
        operations = {op['id'] for op in view['operations'] if op['enabled']}
        if self.kind == 'struggle':
            if explicit not in (0, self.actor) or self.r.clock() < self.m.last_struggle + .3:
                return failure
            operation = 'struggle'
        else:
            if self.r.clock() < self.ready:
                return failure
            target = explicit or selected
            node = self.m.nodes.get(target)
            if (node is None or node['kind'] != 'medicine' or 112735 + node['medicine_type'] != skill
                    or selected not in (0, target)):
                return failure
            operation = 'collect:' + str(target)
        if operation not in operations:
            return failure
        packets = self.m.interact(operation, self.m.token, self.m.round, cid, native=True)
        packets.append(build_cast_visual_probe(skill, self.actor, flow, routine=0x101,
                                               caster_direction=req['caster_direction'], target=target or None))
        return packets + self.sync()
