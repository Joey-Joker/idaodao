"""星流剑三轮追踪与幻影读条。"""
import copy
from dataclasses import dataclass, replace
from functools import lru_cache
import hashlib
import math
from pathlib import Path
from xml.etree import ElementTree

from fashion_skill_protocol import build_skill_change
from native_all_dungeon_attacks import damage_catalog, inside_npc_shape, windup_shape
from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_damage import POLICY, npc_from_node, quote_npc_attack
from native_dungeon_packets import build_npc_stop, build_unit_powers
from native_dungeon_units import position as unit_position, request_target
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from skill_protocol import build_cast_visual_probe, decode_cast_request
from skill_support import build_cast_failure


KEY, EAGLE = 'xingliujian', 20262019
THRESHOLDS = (70, 40, 10)
RAIN_AT, RAIN_COUNT = 39, 7
CHARGE_MS, TOUCH, ALL = 40000, 350, 7
HIDDEN, IMMUNE, TRACKING, COUNTDOWN = 59056, 59055, 59007, 59063
STAGES = (20262036, 20262038, 20262037)
CLONES = {202590: (20262024, 20262020, 20262021), 202591: (20262004, 20262020, 20262021)}
DINGLI = {202590: 250, 202591: 500}
SOURCE = Path(__file__).parent / 'static/dungeons/all_sources'
DESIGNER = {202590: 'all_designer_map202590_48513101.xml', 202591: 'all_designer_map202591_140023478.xml'}
OFFSETS = {20262003: 2254938279, 20262004: 2254943792, 20262020: 2255031728, 20262021: 2255038059,
           20262022: 2255044394, 20262024: 2255059022}
# 每组首位是幻影，后五位按脚印模板中的编号顺序排列。
ROUTES = (
    ((1112, 1113, 1114, 1115, 1116, 1117), (1118, 1119, 1120, 1121, 1122, 1123),
     (1124, 1125, 1126, 1127, 1128, 1129)),
    ((1173, 1168, 1169, 1170, 1171, 1172), (1174, 1176, 1177, 1175, 1178, 1179),
     (1180, 1182, 1183, 1181, 1184, 1185)),
    ((1206, 1209, 1212, 1211, 1213, 1210), (1207, 1214, 1217, 1216, 1218, 1215),
     (1208, 1219, 1222, 1221, 1223, 1220)),
)


@lru_cache(maxsize=len(OFFSETS))
def template(ident):
    path = SOURCE / f'all_npc_{ident}_{OFFSETS[ident]}.fragment.xml'
    raw = path.read_bytes().split(b'>', 1)[0]
    attrs = ElementTree.fromstring(raw.rstrip(b'/') + b'/>').attrib
    return attrs


@lru_cache(maxsize=len(DESIGNER) * len(ROUTES))
def layout(mid, tier):
    raw = (SOURCE / DESIGNER[mid]).read_bytes()
    root = ElementTree.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
    items = {int(n.attrib['InstanceID']): n.attrib for n in root.iter('DesignerItem')}
    return {ident: (int(items[ident]['PosX']), int(items[ident]['PosY']))
            for route in ROUTES[tier] for ident in route}


def actor_id(instance, tier, ident):
    data = f'xingliujian:{instance}:{tier}:{ident}'.encode()
    return (2 << 48) | int.from_bytes(hashlib.sha256(data).digest()[:6], 'big')


def break_key(context, tier):
    return str(actor_id(context['id'], tier, ROUTES[tier][0][0]))


@lru_cache(maxsize=1)
def shadow_damage():
    original = damage_catalog()
    nodes = {}
    for skill in STAGES:
        shape = windup_shape(skill)
        row = original['nodes'][str(skill)]
        # 圆柱或扇柱已在落地判定中测过，报价的三维选距覆盖其外缘。
        reach = math.hypot(shape['range'], shape['height'])
        nodes[str(skill)] = dict(row, selection=dict(row['selection'], range=reach))
    return dict(nodes=nodes, source=original['source'])


def validate_saved(state, context):
    if (type(state) is not dict or set(state) != {'tier', 'round'} or type(state['tier']) is not int
            or not 0 <= state['tier'] <= len(ROUTES)):
        raise ValueError('星流剑幻影轮次存档不符')
    live = state['round']
    if live is None:
        return
    if (state['tier'] == len(ROUTES) or type(live) is not dict
            or set(live) != {'due', 'tracked', 'trail', 'dp', 'settled'}
            or type(live['due']) is not int or live['due'] < 0 or type(live['tracked']) is not bool
            or type(live['trail']) is not list or len(live['trail']) != len(STAGES)
            or any(type(n) is not int or not 0 <= n <= 5 for n in live['trail'])
            or type(live['dp']) is not int or not 0 <= live['dp'] <= DINGLI[context['map_id']]
            or type(live['settled']) is not int or not 0 <= live['settled'] <= ALL
            or (not live['due'] and (live['tracked'] or live['settled']))
            or (not live['tracked'] and any(live['trail'])) or (live['dp'] == 0 and not live['settled'] & 1)):
        raise ValueError('星流剑幻影读条存档不符')
    ident = CLONES[context['map_id']][0]
    maximum = int(template(ident)['nMAX_HP'])
    if context['hp'].get(break_key(context, state['tier'])) != [maximum, maximum]:
        raise ValueError('星流剑幻影气血存档不符')


def stage_boundary(context, hp):
    if hp[0] <= 0:
        return
    current = context.get(KEY, {}).get('shadow')
    tier = current['tier'] if current is not None else 0
    if tier == len(ROUTES) - 1 and current['round'] is None:
        state = context[KEY]
        if 'rain' not in state and hp[1] * THRESHOLDS[-1] < hp[0] * 100 <= hp[1] * RAIN_AT:
            state['rain'] = 0
            state.pop('meteor', None)
        if 'rain' in state and state['rain'] < RAIN_COUNT:
            return
    if (tier == len(ROUTES) or (current is not None and current['round'] is not None)
            or hp[0] * 100 > hp[1] * THRESHOLDS[tier]):
        return
    state = context.setdefault(KEY, dict(lessons=0, weak_until=0))
    state['weak_until'] = 0
    if 'meteor' in state:
        state['meteor']['warning'] = None
    mid = context['map_id']
    state['shadow'] = dict(tier=tier, round=dict(due=0, tracked=False, trail=[0, 0, 0], dp=DINGLI[mid], settled=0))
    maximum = int(template(CLONES[mid][0])['nMAX_HP'])
    context['hp'][break_key(context, tier)] = [maximum, maximum]


def discard(context):
    state = context.get(KEY, {}).get('shadow')
    if state is not None and state['round'] is not None:
        context['hp'].pop(break_key(context, state['tier']))
    context.pop(KEY, None)


def handle_request(coordinator, mid, inner):
    if mid != 0x172 or len(inner) < 38 or int.from_bytes(inner[32:36], 'big') != EAGLE:
        return None
    flow = int.from_bytes(inner[36:38], 'big')
    from native_dungeon_xingliujian import current
    mechanic = current(coordinator.dungeon)
    if mechanic is not None and mechanic.assassin.live is not None:
        return mechanic.assassin.request(inner, flow)
    return mechanic.shadow.request(inner, flow) if mechanic is not None else [build_cast_failure(EAGLE, flow)]


@dataclass(frozen=True)
class ShadowHit:
    controller: object
    slot: int
    source: dict
    receipt: str

    @property
    def ordinary_skill(self):
        return self.skill_id

    @property
    def skill_id(self):
        return STAGES[self.slot]

    @property
    def actors(self):
        return (self.source['actor'],)

    @property
    def direction(self):
        return self.source['owned_facing_radians']

    def validate(self):
        c = self.controller
        if c.issued is not self or c.r.document_mechanics is not c.owner or c.nodes[self.slot] is not self.source:
            raise ValueError('星流剑幻影不属于本次来袭')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        caster = replace(npc_from_node(self.source), learned_skills=(self.skill_id,))
        return quote_npc_attack(self.skill_id, caster, defender, policy=POLICY, rng=r.rng,
                                catalog_data=shadow_damage(), aggregate_combo=False, now=r.clock(),
                                incoming=incoming, incoming_modifiers=incoming_modifiers)

    def stage(self, draft, control):
        draft.travel['instance'][KEY]['shadow']['round']['settled'] |= 1 << self.slot

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('星流剑幻影伤害缺少结算记录')


class XingShadows:
    def __init__(self, owner):
        self.owner, self.r = owner, owner.r
        self.boss = owner.boss
        self.actor = self.r.mall.actor
        self.mid = self.r.context['map_id']
        self.tier = None
        self.query = None
        self.nodes, self.ground = {}, {}
        self.foot = {}
        self.shown = {}
        self.issued = None

    @property
    def state(self):
        return self.owner.saved.get('shadow')

    @property
    def live(self):
        state = self.state
        return None if state is None else state['round']

    @property
    def break_target(self):
        return self.nodes[0] if 0 in self.shown else None

    def floor(self, hp):
        state = self.state
        tier = state['tier'] if state is not None else 0
        if tier == len(ROUTES) - 1 and 'rain' not in self.owner.saved:
            return min(hp[0], hp[1] * RAIN_AT // 100)
        return (min(hp[0], hp[1] * THRESHOLDS[tier] // 100)
                if tier < len(ROUTES) else 0)

    def cast(self, skill, actor, *, routine=0x101, flow=None, direction=None):
        if flow is None:
            self.r.flow = (self.r.flow + 1) & 65535
            flow = self.r.flow
        return build_cast_visual_probe(skill, actor, flow, routine=routine, caster_direction=direction)

    def stage_clone(self, draft, node, plan):
        if node is not self.break_target:
            return
        live = draft.travel['instance'][KEY]['shadow']['round']
        live['dp'] = plan['new_dingli'][0]
        if plan['dingli_broken']:
            live['settled'] |= 1

    def request(self, inner, flow):
        fail = [build_cast_failure(EAGLE, flow)]
        if int.from_bytes(inner[16:24], 'big') != self.actor or not self.owner.active():
            return fail
        live = self.live
        now = self.owner.wall_ms()
        if live is None or now >= live['due'] or self.tier != self.state['tier'] or not self.nodes:
            return fail
        if live['tracked']:
            return []
        try:
            request = decode_cast_request(inner)
        except ValueError:
            return fail
        entry = self.r.c.active[0].entry_skills
        if request_target(request) not in (0, self.actor) or (entry is not None and entry.controlled(self.actor)):
            return fail
        if self.r._sample() is None:
            return fail
        draft = copy.deepcopy(self.r.store.state)
        draft.travel['instance'][KEY]['shadow']['round']['tracked'] = True
        packets = self.r._commit(draft)
        return packets + [self.cast(EAGLE, self.actor, flow=flow),
                          build_buff_add(self.actor, TRACKING, self.actor, TRACKING, live['due'] - now),
                          *self.sync()]

    def open(self, tier):
        self.tier = tier
        actor = self.boss['actor']
        self.r._cancel_walk_query()
        self.boss['physical'], self.boss['wire'] = unit_position(self.boss, self.r.clock())
        self.boss['step'] = None
        return [*self.r._interrupt_boss_stage(self.boss, self.r.clock()),
                build_npc_stop(actor, self.boss['wire'], self.boss['owned_facing_radians']),
                build_buff_add(actor, IMMUNE, actor, IMMUNE, 0, run_forever=True),
                build_buff_add(actor, HIDDEN, actor, HIDDEN, 0, run_forever=True),
                build_skill_change(EAGLE, forget=False, source_type=1),
                *self.r._notice('放出追踪鹰，沿脚印找出星流剑的三道幻影。')]

    def take_ground(self):
        locations = layout(self.mid, self.tier)
        wire = self.boss['spawn_wire']
        if self.query is None:
            points = [dict(key=str(ident), x=x, y=y, layer=wire[3]) for ident, (x, y) in locations.items()]
            self.query = self.r.terrain.request(self.r.scene, self.actor, self.mid, points, wire[2])
            return False
        reply = self.r.terrain.take(self.query)
        if reply is None:
            return False
        self.query = None
        positions = {int(p['key']): ((p['x'], p['y'], p['physical_z'], p['layer']),
                                     (p['x'], p['y'], p['wire_z'], p['layer']))
                     for p in reply['points'] if p['ok'] and 0 <= p['wire_z'] < 2**24}
        if positions.keys() != locations.keys():
            return False
        self.ground = positions
        x, y, _, _ = self.boss['spawn_physical']
        for slot, route in enumerate(ROUTES[self.tier]):
            ident = CLONES[self.mid][slot]
            attrs = template(ident)
            physical, encoded = positions[route[0]]
            direction = math.atan2(y - physical[1], x - physical[0])
            row = dict(template_id=ident, boss_id=1, name=attrs['szName'], max_hp=int(attrs['nMAX_HP']),
                       level=int(attrs['nLevel']), original_definition=dict(attributes=attrs))
            dp = self.live['dp'] if slot == 0 else int(attrs['nMAX_DINGLI'])
            self.nodes[slot] = dict(actor=actor_id(self.r.instance, self.tier, route[0]), row=row,
                                    hp=(row['max_hp'], row['max_hp']), dingli=(dp, int(attrs['nMAX_DINGLI'])),
                                    physical=physical, wire=encoded, step=None, skill_index=0, owned_facing_radians=direction,
                                    kind='xingliujian_shadow', visible=True, aggro=False)
        return True

    def sight(self, point):
        for slot, count in enumerate(self.live['trail']):
            if count == 5:
                continue
            ident = ROUTES[self.tier][slot][count + 1]
            mark = self.ground[ident][0]
            if point[3] == mark[3] and abs(point[2] - mark[2]) <= 3000 and math.dist(point[:2], mark[:2]) <= TOUCH:
                return slot
        return None

    def show_clone(self, slot):
        node = self.nodes[slot]
        actor, row = node['actor'], node['row']
        attrs = row['original_definition']['attributes']
        wire, direction = node['wire'], node['owned_facing_radians']
        packets = [build_npc_spawn(NpcSpawn(actor, row['template_id'], *wire[:3], layer=wire[3], direction=direction,
                                          name=row['name'], level=row['level'], hp=node['hp'],
                                          camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude'])))]
        for buff in (59062, 59059 + slot, 59076):
            packets.append(build_buff_add(actor, buff, actor, buff, 0, run_forever=True))
        if slot == 0:
            packets.append(build_unit_powers(actor, dingli=node['dingli']))
        else:
            packets.append(build_buff_add(actor, 1016, actor, 1016, 0, run_forever=True))
        packets.append(self.cast(STAGES[slot], actor, routine=0x21, direction=direction))
        self.shown[slot] = self.r.flow
        return packets

    def hide_clone(self, slot, *, canceled):
        node = self.nodes[slot]
        return [self.cast(STAGES[slot], node['actor'], routine=0x200 if canceled else 0x400,
                          flow=self.shown.pop(slot), direction=node['owned_facing_radians']),
                build_npc_leave(node['actor'])]

    def drop_foot(self, slot):
        actor, mark = self.foot.pop(slot)
        return [build_buff_remove(self.actor, mark, mark), build_npc_leave(actor)]

    def sync(self):
        live = self.live
        if live is None or not self.nodes:
            return []
        packets = []
        for slot, n in enumerate(live['trail']):
            done = bool(live['settled'] & (1 << slot))
            if slot in self.shown and done:
                packets.extend(self.hide_clone(slot, canceled=slot == 0 and live['dp'] == 0))
            if slot in self.foot and (done or n == 5 or self.foot[slot][1] != 59034 + 5 * slot + n):
                packets.extend(self.drop_foot(slot))
            if n == 5 and not done and slot not in self.shown:
                packets.extend(self.show_clone(slot))
            elif live['tracked'] and n < 5 and not done and slot not in self.foot:
                ident, number = ROUTES[self.tier][slot][n + 1], 5 * slot + n
                actor, mark = actor_id(self.r.instance, self.tier, ident), 59034 + number
                _, wire = self.ground[ident]
                self.foot[slot] = actor, mark
                packets.extend([build_buff_add(self.actor, mark, self.boss['actor'], mark, 0, run_forever=True),
                                build_npc_spawn(NpcSpawn(actor, 20262005 + number, *wire[:3], layer=wire[3], name='脚印')),
                                build_buff_add(actor, 59019 + number, actor, 59019 + number, 0, run_forever=True),
                                build_buff_add(actor, 1016, actor, 1016, 0, run_forever=True)])
        return packets

    def settle(self, point):
        live = self.live
        slot = next(i for i in range(len(STAGES)) if not live['settled'] & (1 << i))
        node = self.nodes[slot]
        if inside_npc_shape(windup_shape(STAGES[slot]), node['physical'], point, node['owned_facing_radians']):
            receipt = f'xingliujian:{self.r.instance}:{self.tier}:{live["due"]}:{slot}'
            self.issued = hit = ShadowHit(self, slot, node, receipt)
            try:
                packets = self.r._attack(point, environment=hit)
            finally:
                self.issued = None
            return packets + self.sync()
        draft = copy.deepcopy(self.r.store.state)
        draft.travel['instance'][KEY]['shadow']['round']['settled'] |= 1 << slot
        return self.r._commit(draft) + self.sync()

    def poll(self, now, point):
        live = self.live
        if live is None:
            return self.clear() if self.tier is not None else []
        if self.tier != self.state['tier']:
            return self.clear() + self.open(self.state['tier'])
        if not self.nodes:
            if not self.take_ground():
                return []
            if now < live['due']:
                left = live['due'] - now
                packets = [build_buff_add(self.actor, COUNTDOWN, self.boss['actor'], COUNTDOWN, left)]
                if live['tracked']:
                    packets.append(build_buff_add(self.actor, TRACKING, self.actor, TRACKING, left))
                return packets + self.sync()
        if not live['due']:
            if point is None:
                return []
            draft = copy.deepcopy(self.r.store.state)
            draft.travel['instance'][KEY]['shadow']['round']['due'] = now + CHARGE_MS
            return self.r._commit(draft) + [build_buff_add(self.actor, COUNTDOWN, self.boss['actor'], COUNTDOWN, CHARGE_MS)]
        packets = self.sync()
        if packets:
            return packets
        if live['settled'] == ALL:
            draft = copy.deepcopy(self.r.store.state)
            context = draft.travel['instance']
            context['hp'].pop(break_key(context, self.tier))
            shadow = context[KEY]['shadow']
            shadow.update(tier=self.tier + 1, round=None)
            packets = self.r._commit(draft)
            return packets + self.clear()
        if point is None:
            return []
        if now >= live['due']:
            return self.settle(point)
        slot = self.sight(point) if live['tracked'] else None
        if slot is None:
            return []
        draft = copy.deepcopy(self.r.store.state)
        draft.travel['instance'][KEY]['shadow']['round']['trail'][slot] += 1
        return self.r._commit(draft) + self.sync()

    def clear(self):
        if self.tier is None:
            return []
        if self.query is not None:
            self.r.terrain.cancel_height(self.query)
        packets = []
        for slot in tuple(self.foot):
            packets.extend(self.drop_foot(slot))
        for slot in tuple(self.shown):
            packets.extend(self.hide_clone(slot, canceled=True))
        actor = self.boss['actor']
        packets.extend(build_buff_remove(actor, buff, buff) for buff in (IMMUNE, HIDDEN))
        packets.extend(build_buff_remove(self.actor, buff, buff) for buff in (TRACKING, COUNTDOWN))
        packets.append(build_skill_change(EAGLE, forget=True, source_type=1))
        self.tier = self.query = None
        self.nodes.clear()
        self.ground.clear()
        return packets
