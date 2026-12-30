"""万人屠的阶段衔接、重锤与开场木桶交互。"""
import copy
import math
import uuid
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree

from fashion_skill_protocol import build_skill_change
from native_air_fact import project as air_facts
from native_all_dungeon_attacks import damage_catalog
from native_buff_protocol import build_buff_add, build_buff_remove
from native_career_target_registry import inside_radius
from native_dungeon_cast_visuals import CastVisuals
from native_dungeon_damage import POLICY, quote_npc_attack
from native_dungeon_packets import build_npc_stop
from native_dungeon_units import position as unit_position, request_target
from native_dungeon_wanrentu_charge import BarrelCharge, BARREL_RADIUS, contact
from native_dungeon_wanrentu_combo import CYCLE_QUAKE, GUSTS
from native_dungeon_wanrentu_oil import WanOil, discard as discard_oil, validate_oil
from native_dungeon_wanrentu_mist import (NEXT_THRESHOLD, QUAKE as MIST_QUAKE, THRESHOLD as MIST_THRESHOLD,
                                        WanMist, validate_saved as validate_mist)
from native_dungeon_wanrentu_reprise import QUAKE as FINAL_QUAKE, WanReprise, validate_saved as validate_reprise
from native_dungeon_wanrentu_rings import validate_rings
from native_dungeon_wanrentu_trial import FUSE, POWDER, WanTrial, actor_id, discard_units, layout as trial_layout, validate_trial
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from skill_protocol import build_cast_visual_probe, decode_cast_request
from skill_support import build_cast_failure


KEY = 'wanrentu'
BOSSES = {202590: 20262502, 202591: 20262102}
QUAKE, MARK = 20262539, 59501
SWING, RUSH = 20262524, 20262520
SWING_MARK, RUSH_MARK = 59508, 59504
WINE_BURST, POWDER_BURST, WEAK = 59528, 59518, 59573
WEAK_MS = 10000
HAMMERS = {202590: (QUAKE, 20262642, 20262643), 202591: (QUAKE, 20262535)}
OPENING = {mid: hammers + (SWING, RUSH) for mid, hammers in HAMMERS.items()}
WARNINGS = {
    QUAKE: (2000, None, '震地重锤，起跳躲避。'),
    SWING: (7700, SWING_MARK, '蓄力挥锤点名，躲至酒桶后方。'),
    RUSH: (5500, RUSH_MARK, '爆裂撞击点名。引向火药桶，冲锋开始后横向躲避。'),
}
FATAL_WARNING = (8000, MARK, '致命重锤点名，靠近空桶后使用骑空桶。')
REACH, QUAKE_HEIGHT = 5000, 300
BARREL_REACH, BARREL_HEIGHT = 200, 300
# 滚桶步幅校验使用离线角色的行走基准。
WALK_CM_PER_SECOND = 500
SOURCE = Path(__file__).parent / 'static/dungeons/all_sources'
DESIGNER = {202590: 'all_designer_map202590_48513101.xml', 202591: 'all_designer_map202591_140023478.xml'}
TEMPLATES = {
    202590: ((20262503, 2255261577), (20262504, 2255270958), (20262505, 2255280340)),
    202591: ((20262103, 2255070836), (20262104, 2255080212), (20262105, 2255089589)),
}
# 骑桶请求、骑桶表现、下桶请求及对应的学招、骑乘、下桶状态。
BARREL_SKILLS = {
    202590: (20262658, 20262661, 20262664, 59616, 59619, 59622),
    202591: (20262557, 20262560, 20262563, 59541, 59544, 59548),
}
HANDLED = {root + kind for mount, _, leave, *_ in BARREL_SKILLS.values()
           for root in (mount, leave) for kind in range(3)}
TYPE_MARKS = (59509, 59507, 59510)


@lru_cache(maxsize=2)
def layout(map_id):
    raw = (SOURCE / DESIGNER[map_id]).read_bytes().replace(b'[XlsProp]', b'XlsProp')
    items = {int(n.attrib['InstanceID']): n.attrib for n in ElementTree.fromstring(raw).iter('DesignerItem')}
    templates = []
    for ident, offset in TEMPLATES[map_id]:
        raw = (SOURCE / f'all_npc_{ident}_{offset}.fragment.xml').read_bytes().split(b'>', 1)[0]
        templates.append(ElementTree.fromstring(raw.rstrip(b'/') + b'/>').attrib)
    spots = {}
    for index in range(14, 23):
        item = items[index]
        kind = (index - 14) // 4
        attrs = templates[kind]
        if item['NPCID'] != attrs['dwNpcID']:
            raise ValueError('万人屠开场木桶模板与布点不符')
        spots[index] = (int(item['PosX']), int(item['PosY']), kind, attrs)
    return spots


def validate_saved(context):
    state = context[KEY]
    map_id = context['map_id']
    if map_id not in OPENING:
        raise ValueError('万人屠开场进度存档不符')
    if type(state) is int and 1 <= state <= len(HAMMERS[map_id]):
        return
    if type(state) is not dict or set(state) - {'trial', 'mist', 'reprise', 'rings', 'oil', 'barrel_positions'} != {'step', 'broken', 'weak_until'}:
        raise ValueError('万人屠开场进度存档不符')
    step, broken, weak = state['step'], state['broken'], state['weak_until']
    if (type(step) is not int or not 0 <= step <= len(OPENING[map_id])
            or type(broken) is not list or any(type(i) is not int or not 18 <= i <= 22 for i in broken)
            or len(set(broken)) != len(broken) or sum(i < 22 for i in broken) > 1
            or bool(broken) and step <= len(HAMMERS[map_id])
            or type(weak) is not int or weak < 0
            or bool(weak) != (22 in broken and not {'trial', 'mist', 'reprise'}.intersection(state))
            or weak and step != len(OPENING[map_id])):
        raise ValueError('万人屠木桶与虚弱存档不符')
    if 'barrel_positions' in state:
        positions = state['barrel_positions']
        allowed = {str(i) for i in range(14, 23) if i not in broken}
        if type(state.get('trial')) is dict and state['trial'].get('round') == FUSE:
            allowed.update(str(i) for i in POWDER if actor_id(context['id'], i) not in context['dead'])
        if (type(positions) is not dict or not positions.keys() <= allowed
                or any(type(xy) is not list or len(xy) != 2
                       or any(type(v) is not int or not -(1 << 31) <= v < 1 << 31 for v in xy)
                       for xy in positions.values())):
            raise ValueError('万人屠木桶落点存档不符')
    if 'trial' in state:
        if step != len(OPENING[map_id]) or 'mist' in state or 'reprise' in state:
            raise ValueError('万人屠点名与首领阶段不符')
        validate_trial(context)
    if 'mist' in state:
        if step != len(OPENING[map_id]):
            raise ValueError('开场结束后才可进入雾满金山')
        validate_mist(state['mist'], rings='rings' in state)
    if 'reprise' in state:
        if step != len(OPENING[map_id]):
            raise ValueError('开场结束后才可进入燃情重奏')
        validate_reprise(state['reprise'])
    if 'rings' in state:
        validate_rings(state)
    if 'oil' in state:
        validate_oil(context)


def handle_request(coordinator, mid, inner):
    if mid != 0x172 or len(inner) < 38:
        return None
    skill = int.from_bytes(inner[32:36], 'big')
    if skill not in HANDLED:
        return None
    flow = int.from_bytes(inner[36:38], 'big')
    mechanic = coordinator.dungeon.document_mechanics if coordinator.dungeon is not None else None
    if type(mechanic) is WanRenTu:
        return mechanic.request(inner, skill, flow)
    return [build_cast_failure(skill, flow)]


@dataclass
class Barrel:
    actor: int
    slot: int
    kind: int
    position: tuple
    wire: tuple


@dataclass(frozen=True)
class HammerHit:
    controller: object
    skill_id: int
    receipt: str
    step: int
    sequence: object = None

    @property
    def ordinary_skill(self):
        return self.skill_id

    @property
    def source(self):
        return self.controller.boss

    @property
    def actors(self):
        return (self.source['actor'],)

    def validate(self):
        c = self.controller
        if (c.issued is not self or c.r.document_mechanics is not c or c.r.boss is not self.source
                or not c.active() or c.step != self.step):
            raise ValueError('万人屠重锤来袭来源已变化')
        if self.skill_id == MIST_QUAKE and c.mist.saved['phase'] != 0:
            raise ValueError('万人屠第二阶段震地已结算')
        if self.skill_id == FINAL_QUAKE and c.reprise.saved['stage'] != 'fourth':
            raise ValueError('万人屠第四阶段震地已结算')
        if self.sequence is c.oil:
            if c.oil.saved['phase'] != 'burst' or self.skill_id != c.oil.skill or self.receipt != c.oil.receipt:
                raise ValueError('油坛爆炸已结算或更换')
        elif self.sequence is c.trial:
            if not c.trial.pending() or c.trial.skill != self.skill_id or c.trial.receipt != self.receipt:
                raise ValueError('万人屠点名已结束或更换')
        elif self.sequence is not None:
            sequence = c.reprise.sequence()
            if (sequence is not self.sequence or sequence.skill != self.skill_id
                    or sequence.receipt != self.receipt or sequence.current_skill() != self.skill_id):
                raise ValueError('万人屠连招来袭进度已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        if self.sequence is self.controller.oil:
            return self.sequence.quote(defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
        nodes = damage_catalog()['nodes']
        original = nodes[str(self.skill_id)]
        # 原重锤和冲锋机制未给出气血系数。离线复用同一首领的普攻重锤系数和攻防。
        height = QUAKE_HEIGHT if self.skill_id in (QUAKE, MIST_QUAKE, FINAL_QUAKE, CYCLE_QUAKE) else REACH
        fields = original['fields'] if self.skill_id in GUSTS else nodes['20262502']['fields']
        distance = 20000 if self.sequence is self.controller.trial else math.hypot(REACH, height)
        row = dict(original, fields=fields, selection={'range': distance})
        caster = replace(r._npc(), learned_skills=(self.skill_id,))
        return quote_npc_attack(self.skill_id, caster, defender, policy=POLICY, rng=r.rng,
                                catalog_data={'nodes': {str(self.skill_id): row}}, aggregate_combo=False,
                                now=r.clock(), incoming=incoming, incoming_modifiers=incoming_modifiers)

    def stage(self, draft, control):
        if self.skill_id == MIST_QUAKE:
            draft.travel['instance'][KEY]['mist']['phase'] = 1
        elif self.skill_id == FINAL_QUAKE:
            self.controller.reprise.stage(draft, 'combo')
        elif self.sequence is not None:
            self.sequence.advance(draft)
        else:
            self.controller.stage_step(draft)

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('万人屠重锤伤害缺少结算记录')


class WanRenTu:
    def __init__(self, runtime):
        self.r, self.boss = runtime, runtime.boss
        self.actor = runtime.mall.actor
        self.map_id = runtime.context['map_id']
        self.mount, self.mount_fx, self.leave, self.learn_buff, self.ride_buff, self.leave_buff = BARREL_SKILLS[self.map_id]
        self.sequence = OPENING[self.map_id]
        self.query = self.mounted = self.offered = self.due = self.issued = None
        self.ride_sample = None
        self.charge = None
        self.barrels = {}
        self.next_at = 0
        self.receipt = None
        self.weak_shown = False
        self.visuals = CastVisuals()
        self.last_request = {}
        self.trial = WanTrial(self)
        self.oil = WanOil(self)
        self.mist = WanMist(self)
        self.reprise = WanReprise(self)

    @property
    def progress(self):
        state = self.r.context.get(KEY, 0)
        if type(state) is dict:
            return state
        hp, maximum = self.boss['hp']
        if state == len(HAMMERS[self.map_id]) and hp * 100 <= maximum * 85:
            state = len(self.sequence)
        return dict(step=state, broken=[], weak_until=0)

    @property
    def step(self):
        return self.progress['step']

    def wall_ms(self):
        return int(self.r.store.wall_clock() * 1000)

    def active(self):
        return self.r.active() and self.boss['hp'][0] > 0 and self.r.store.state.powers[0][0] > 0

    def snapshot(self):
        return dict(step=self.step, deadline=self.due, barrels=len(self.barrels),
                    mounted=self.mounted.actor if self.mounted is not None else None,
                    weak_ms=max(0, max(self.progress['weak_until'], self.trial.weak_until(),
                                       self.reprise.weak_until()) - self.wall_ms()),
                    trial=self.trial.saved, mist=self.mist.saved, reprise=self.reprise.saved,
                    rings=self.reprise.cycle.rings.saved, oil=self.oil.saved)

    def opening_barrels(self):
        hp, maximum = self.boss['hp']
        return self.step < len(self.sequence) or hp * 100 > maximum * MIST_THRESHOLD or self.mist.pending()

    def barrels_open(self):
        return self.opening_barrels() or self.reprise.late_barrels()

    def project(self, combatant):
        if combatant.actor_id != self.boss['actor']:
            return self.trial.project(combatant)
        progress = self.progress
        life, maximum = self.boss['hp']
        if progress['step'] < len(self.sequence):
            return replace(combatant, hp_floor=min(life, maximum * 90 // 100))
        if self.mist.pending():
            combatant = replace(combatant, hp_floor=min(life, maximum * MIST_THRESHOLD // 100))
        else:
            combatant = replace(combatant, hp_floor=self.reprise.floor(life, maximum))
        combatant = self.trial.project(combatant)
        if max(progress['weak_until'], self.trial.weak_until(), self.reprise.weak_until()) > self.wall_ms():
            stats = combatant.stats
            return replace(combatant, stats=replace(stats, evasion_rate=max(0, stats.evasion_rate - 999),
                                                    tenacity=max(0, stats.tenacity - 999)))
        return combatant

    def stage_boundary(self, draft):
        context = draft.travel['instance']
        if context is None or context['id'] != self.r.instance:
            return
        if draft.powers[0][0] <= 0 or self.boss['actor'] in context['dead']:
            discard_units(context)
            discard_oil(context)
            context.pop(KEY, None)
        elif type(context.get(KEY)) is dict and 'oil' in context[KEY]:
            self.oil.stage_boundary(context)

    def cast(self, skill, actor, *, flow=None, target=None):
        if flow is None:
            self.r.flow = (self.r.flow + 1) & 65535
            flow = self.r.flow
        return build_cast_visual_probe(skill, actor, flow, routine=0x101, target=target)

    def spawn_barrels(self, now):
        r = self.r
        broken = self.progress['broken']
        locations = {slot: item for slot, item in layout(self.map_id).items() if slot not in broken}
        if self.query is None:
            _, _, z, layer = self.boss['spawn_wire']
            saved = self.progress.get('barrel_positions', {})
            points = []
            for slot, (x, y, _, _) in locations.items():
                key = str(slot)
                x, y = saved.get(key, (x, y))
                points.append(dict(key=key, x=x, y=y, layer=layer))
            ticket = r.terrain.request(r.scene, self.actor, self.map_id, points, z)
            if ticket is not None:
                self.query = (ticket, now + 3)
            return []
        ticket, deadline = self.query
        reply = r.terrain.take(ticket)
        if reply is None:
            if now >= deadline:
                r.terrain.cancel_height(ticket)
                self.query = None
            return []
        self.query = None
        ground = {int(p['key']): p for p in reply['points'] if p['ok'] and 0 <= p['wire_z'] < 2**24}
        if ground.keys() != locations.keys():
            return []
        packets, barrels = [], {}
        for index, (_, _, kind, attrs) in locations.items():
            p = ground[index]
            actor = actor_id(r.instance, index)
            wire = p['x'], p['y'], p['wire_z'], p['layer']
            barrel = Barrel(actor, index, kind, (wire[0], wire[1], p['physical_z'], wire[3]), wire)
            barrels[actor] = barrel
            hp = int(attrs['nMAX_HP'])
            npc = NpcSpawn(actor, int(attrs['dwNpcID']), p['x'], p['y'], p['wire_z'], layer=p['layer'],
                           name=attrs['szName'], level=int(attrs['nLevel']), instance_id=index,
                           hp=(hp, hp), camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))
            packets.append(build_npc_spawn(npc))
            packets.extend(build_buff_add(actor, buff, actor, buff, 0, run_forever=True)
                           for buff in (59547, 59506, 59503, TYPE_MARKS[kind]))
        self.barrels = barrels
        return packets

    def offer(self, kind):
        packets = []
        old = self.offered
        if old == kind:
            return packets
        if old is not None:
            buff = self.learn_buff + old
            packets.extend([build_buff_remove(self.actor, buff, buff),
                            build_skill_change(self.mount + old, forget=True, source_type=1)])
        if kind is not None:
            buff = self.learn_buff + kind
            packets.extend([build_buff_add(self.actor, buff, self.actor, buff, 0, run_forever=True),
                            build_skill_change(self.mount + kind, forget=False, source_type=1)])
        self.offered = kind
        return packets

    def nearby(self, position):
        return sorted((b for b in self.barrels.values() if self.in_barrel(b, position)),
                      key=lambda b: math.dist(b.position[:3], position[:3]))

    def in_barrel(self, barrel, position):
        return inside_radius(barrel.position, position, BARREL_REACH, height_cm=BARREL_HEIGHT)

    def dismount(self):
        kind = self.mounted.kind
        self.mounted = None
        self.ride_sample = None
        return [*(build_buff_remove(self.actor, buff, buff)
                  for buff in (self.ride_buff + kind, self.leave_buff + kind, 59525 + kind)),
                build_skill_change(self.leave + kind, forget=True, source_type=1)]

    def follow_barrel(self, position, wire, now):
        previous, at = self.ride_sample
        r, barrel = self.r, self.mounted
        maximum = BARREL_REACH + WALK_CM_PER_SECOND * min(1., now - at)
        scope = (self.actor, self.map_id, r.scene, r.instance)
        sample = r.entry_sample(r.scene, self.actor, self.map_id)
        airborne = air_facts(dict(scope=scope), sample).get('original_native_is_air') is True
        if airborne or not 0 <= wire[2] < 2**24 or not inside_radius(previous, position, maximum, height_cm=BARREL_HEIGHT):
            return None
        self.ride_sample = position, now
        if position == previous:
            return []
        direction = math.atan2(position[1] - previous[1], position[0] - previous[0])
        barrel.position, barrel.wire = position, wire
        if barrel.actor in self.trial.nodes:
            self.trial.nodes[barrel.actor].update(physical=position, wire=wire)
        return [build_npc_stop(barrel.actor, wire, direction)]

    def drop_barrel(self):
        barrel = self.mounted
        if self.trial.saved is not None and self.trial.pending() and barrel.kind == 0:
            return self.dismount()
        slot = str(barrel.slot)
        progress = self.progress
        xy = list(barrel.wire[:2])
        initial = (trial_layout(self.map_id)[0][barrel.slot] if barrel.slot in POWDER
                   else layout(self.map_id)[barrel.slot][:2])
        previous = progress.get('barrel_positions', {}).get(slot, list(initial))
        if xy == previous:
            return self.dismount()
        draft = copy.deepcopy(self.r.store.state)
        saved = draft.travel['instance'][KEY] = copy.deepcopy(progress)
        saved.setdefault('barrel_positions', {})[slot] = xy
        packets = self.reprise.commit(draft, 'barrel-drop')
        return None if packets is None else packets + self.dismount()

    def request(self, inner, skill, flow):
        fail = [build_cast_failure(skill, flow)]
        if (int.from_bytes(inner[16:24], 'big') != self.actor or not self.active()
                or not self.barrels or not self.barrels_open()):
            return fail
        if self.last_request.get(skill) == flow:
            return []
        if (self.due is not None and self.r.clock() >= self.due
                or self.trial.saved is not None and self.trial.pending() and self.wall_ms() >= self.trial.saved['due']):
            return fail
        try:
            request = decode_cast_request(inner)
        except ValueError:
            return fail
        selector = request['target_type']
        if selector not in (0, 1, 3, 5, 6):
            return fail
        target = request_target(dict(request, selected_target_id=0))
        if self.mounted is not None:
            barrel = self.mounted
            if skill != self.leave + barrel.kind or target not in (0, self.actor, barrel.actor):
                return fail
            sample = self.r._sample()
            move = self.follow_barrel(*sample, self.r.clock()) if sample is not None else []
            dropped = self.drop_barrel()
            if dropped is None:
                return (move or []) + fail
            self.last_request[skill] = flow
            return (move or []) + [self.cast(skill, self.actor, flow=flow), *dropped]
        entry = self.r.c.active[0].entry_skills
        sample = self.r._sample()
        if sample is None or entry is not None and entry.controlled(self.actor):
            return fail
        barrel = next((b for b in self.nearby(sample[0]) if skill == self.mount + b.kind
                       and target in (0, self.actor, b.actor)), None)
        if barrel is None or self.offered != barrel.kind:
            return fail
        self.mounted = barrel
        self.ride_sample = sample[0], self.r.clock()
        self.last_request[skill] = flow
        kind = barrel.kind
        return [self.cast(skill, self.actor, flow=flow),
                self.cast(self.mount_fx + kind, self.actor, target=self.actor), *self.offer(None),
                *(build_buff_add(self.actor, buff, self.actor, buff, 0, run_forever=True)
                  for buff in (self.ride_buff + kind, self.leave_buff + kind, 59525 + kind)),
                build_skill_change(self.leave + kind, forget=False, source_type=1)]

    def begin(self, skill, position, now):
        duration, mark, warning = WARNINGS.get(skill, FATAL_WARNING)
        self.due = now + duration / 1000
        self.receipt = f'wanrentu:{self.r.instance}:{skill}:{uuid.uuid4().hex}'
        return self.telegraph(self.visuals, skill, position, now, duration, mark, warning)[1]

    def telegraph(self, visuals, skill, position, now, duration, mark, warning):
        r, boss = self.r, self.boss
        at, wire = unit_position(boss, now)
        direction = math.atan2(position[1] - at[1], position[0] - at[0])
        actor = boss['actor']
        r._cancel_walk_query()
        packets = r._interrupt_boss_stage(boss, now)
        boss.update(physical=at, wire=wire, step=None)
        packets.extend([build_npc_stop(actor, wire, direction),
                        visuals.begin(r, skill, skill, actor, routine=0x21, direction=direction)])
        if mark is not None:
            packets.append(build_buff_add(self.actor, mark, actor, mark, duration))
        return direction, packets + r._notice(warning)

    def finish(self, skill, routine):
        self.due = self.receipt = None
        packets = self.visuals.end(skill, routine)
        _, mark, _ = WARNINGS.get(skill, FATAL_WARNING)
        if mark is not None:
            packets.append(build_buff_remove(self.actor, mark, mark))
        if self.charge is not None:
            packets.extend(self.charge.clear())
            self.charge = None
        return packets

    def wine_cover(self, target):
        origin = self.boss['physical']
        dx, dy = target[0] - origin[0], target[1] - origin[1]
        length = math.dist(origin[:3], target[:3])
        candidates = []
        for barrel in self.barrels.values():
            x, y, _, _ = barrel.position
            ahead = (x - origin[0]) * dx + (y - origin[1]) * dy
            if barrel.kind != 1 or not 0 < ahead < dx * dx + dy * dy:
                continue
            hit = contact((origin, target), (length,), barrel.position, BARREL_RADIUS,
                          BARREL_HEIGHT, 0., length)
            if hit is not None:
                candidates.append((hit, barrel.slot, barrel))
        return min(candidates)[2] if candidates else None

    def stage_step(self, draft, barrel=None):
        progress = copy.deepcopy(self.progress)
        progress['step'] += 1
        if barrel is not None:
            self.stage_broken(progress, barrel)
            if barrel.kind == 2:
                progress['weak_until'] = self.wall_ms() + WEAK_MS
        draft.travel['instance'][KEY] = progress

    def stage_broken(self, progress, barrel):
        progress['broken'].append(barrel.slot)
        if 'barrel_positions' in progress:
            progress['barrel_positions'].pop(str(barrel.slot), None)

    def break_barrel(self, barrel):
        kind = WINE_BURST if barrel.kind == 1 else POWDER_BURST
        packets = [build_buff_add(barrel.actor, kind, self.boss['actor'], kind, 1000),
                   build_npc_leave(barrel.actor)]
        del self.barrels[barrel.actor]
        if self.mounted is barrel:
            packets.extend(self.dismount())
        if self.offered == barrel.kind:
            packets.extend(self.offer(None))
        return packets

    def sync_weak(self, left):
        shown = left > 0
        if shown == self.weak_shown:
            return []
        self.weak_shown = shown
        actor = self.boss['actor']
        if shown:
            return [build_buff_add(actor, WEAK, actor, WEAK, left),
                    *self.r._notice('火药桶炸裂，万人屠陷入虚弱。')]
        return [build_buff_remove(actor, WEAK, WEAK)]

    def quake_lands(self, position):
        r = self.r
        scope = (self.actor, self.map_id, r.scene, r.instance)
        sample = r.entry_sample(r.scene, self.actor, self.map_id)
        return (inside_radius(self.boss['physical'], position, REACH, height_cm=QUAKE_HEIGHT)
                and air_facts(dict(scope=scope), sample).get('original_native_is_air') is not True)

    def settle(self, skill, position, now):
        r = self.r
        barrel = None
        if skill == RUSH:
            if self.charge is None:
                self.charge = BarrelCharge(self)
            packets, outcome = self.charge.poll(position, now)
            if outcome is None:
                return packets
            hits, barrel = outcome
        elif skill == QUAKE:
            hits = self.quake_lands(position)
        else:
            hits = inside_radius(self.boss['physical'], position, REACH, height_cm=REACH)
            if hits and skill == SWING:
                barrel = self.wine_cover(position)
                hits = barrel is None
            elif hits and self.mounted is not None and self.mounted.kind == 0:
                hits = not self.in_barrel(self.mounted, position)
        before = r.store.state
        try:
            if hits:
                self.issued = hit = HammerHit(self, skill, self.receipt, self.step)
                try:
                    packets = r._attack(position, environment=hit)
                finally:
                    self.issued = None
                if hit.receipt not in r.context['casts'] or self.due is None:
                    return packets
            else:
                draft = copy.deepcopy(before)
                self.stage_step(draft, barrel)
                packets = r._commit(draft)
                packets.append(self.cast(skill, self.boss['actor'], target=barrel.actor if barrel is not None else None))
                if barrel is not None:
                    packets.extend(self.break_barrel(barrel))
                    if barrel.kind == 2:
                        packets.extend(self.sync_weak(self.progress['weak_until'] - self.wall_ms()))
                    else:
                        packets.extend(r._notice('酒桶挡下了蓄力挥锤。'))
        except OSError as error:
            if r.store.state is not before:
                raise
            r.emit('wanrentu_opening_store_deferred', instance=r.instance, skill=skill, reason=str(error))
            return []
        self.next_at = now + 1
        self.boss['next_attack'] = self.next_at
        return [*packets, *self.finish(skill, 0x400)]

    def sync_barrels(self, position, now):
        if not self.barrels:
            if not inside_radius(unit_position(self.boss, now)[0], position, REACH, height_cm=REACH):
                return None
            return self.spawn_barrels(now)
        packets = []
        nearby = self.nearby(position)
        if self.mounted is None:
            packets.extend(self.offer(nearby[0].kind if nearby else None))
        return packets

    def poll(self, position, wire, now):
        if not self.active() or not self.boss['aggro']:
            return None
        hp, maximum = self.boss['hp']
        if hp > maximum * 90 // 100:
            return None
        mist = self.mist.in_range()
        weak_left = (self.trial.weak_until() if mist else self.progress['weak_until']) - self.wall_ms()
        packets = self.sync_weak(weak_left)
        if self.mounted is not None and self.mounted.actor not in self.r.context['dead']:
            movement = self.follow_barrel(position, wire, now)
            if movement is None:
                movement = self.drop_barrel()
            packets.extend(movement or ())
        if self.trial.pending():
            return packets + self.trial.poll(position, now)
        unfinished = self.step < len(self.sequence)
        if not self.opening_barrels():
            if self.reprise.late_barrels():
                packets.extend(self.sync_barrels(position, now) or ())
            else:
                if self.mounted is not None:
                    dropped = self.drop_barrel()
                    if dropped is None:
                        return packets
                    packets.extend(dropped)
                packets.extend(self.clear_barrels())
            if self.mist.saved is not None:
                packets.extend(self.mist.update_dose(position))
            reprise = self.reprise.poll(position, now)
            if reprise is not None:
                return packets + reprise
            return packets if packets or weak_left > 0 else None
        if self.due is not None and now >= self.due:
            return packets + self.settle(self.sequence[self.step], position, now)
        had_barrels = bool(self.barrels)
        barrel_packets = self.sync_barrels(position, now)
        if barrel_packets is None:
            return None
        packets.extend(barrel_packets)
        if not had_barrels:
            return packets
        if unfinished:
            if self.due is None and now >= self.next_at:
                packets.extend(self.begin(self.sequence[self.step], position, now))
            return packets
        if mist:
            return packets + self.mist.poll(position, now)
        return packets if packets or weak_left > 0 else None

    def open_stage(self, job, position):
        return None, []

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None

    def clear_barrels(self):
        if self.query is not None:
            self.r.terrain.cancel_height(self.query[0])
            self.query = None
        packets = self.offer(None)
        if self.mounted is not None:
            packets.extend(self.dismount())
        packets.extend(build_npc_leave(actor) for actor in self.barrels)
        self.barrels.clear()
        return packets

    def cleanup(self, *, send_leave=True):
        packets = self.trial.cleanup(send_leave) + self.oil.cleanup(send_leave=send_leave)
        if self.due is not None:
            skill, = self.visuals.opened
            packets.extend(self.finish(skill, 0x200))
        return packets + self.reprise.cleanup() + self.mist.cleanup() + self.clear_barrels() + self.sync_weak(0)
