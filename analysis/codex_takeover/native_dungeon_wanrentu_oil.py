"""雾满金山的油坛。徒步接触后推动，过快或受到伤害会炸裂。"""
import copy
from dataclasses import replace
from functools import lru_cache
import math
from xml.etree import ElementTree

from native_air_fact import project as air_facts
from native_buff_protocol import build_buff_add
from native_career_target_registry import inside_radius
from native_dungeon_packets import build_npc_move, build_npc_stop
from native_dungeon_wanrentu_charge import contact
from native_dungeon_wanrentu_mist import BURST, take_ground
from native_dungeon_wanrentu_trial import actor_id, combat_barrel
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn


JAR, GUEST, LANDING = 1163, 9, 1139
OFFSETS = {202590: (2255333281, 2255289742), 202591: (2255142506, 2255098986)}
# 离线每点折为一米每秒，爆炸借用本场20262615的三米选区与伤害。
SPEED, REACH, HEIGHT = 800, 200, 300
DAMAGE, RADIUS, DOWN = 20262615, 300, 59612


@lru_cache(maxsize=2)
def layout(mid):
    from native_dungeon_wanrentu import DESIGNER, SOURCE
    design = (SOURCE / DESIGNER[mid]).read_bytes().replace(b'[XlsProp]', b'XlsProp')
    items = {int(i.attrib['InstanceID']): i.attrib for i in ElementTree.fromstring(design).iter('DesignerItem')}
    coords, attrs = {}, {}
    for slot in (JAR, GUEST, LANDING):
        p = items[slot]
        coords[slot] = (int(p['PosX']), int(p['PosY']))
        if slot == LANDING:
            continue
        offset = OFFSETS[mid][slot == GUEST]
        ident = p['NPCID']
        raw = (SOURCE / f'all_npc_{ident}_{offset}.fragment.xml').read_bytes().split(b'>', 1)[0]
        attrs[slot] = ElementTree.fromstring(raw.rstrip(b'/') + b'/>').attrib
    return coords, attrs


def discard(context):
    context['hp'].pop(str(actor_id(context['id'], JAR)), None)


def validate_oil(context):
    progress = context['wanrentu']
    oil = progress['oil']
    if (progress.get('mist', {}).get('phase') != 1 or 'reprise' in progress
            or type(oil) is not dict or set(oil) != {'phase', 'xy'}
            or oil['phase'] not in ('live', 'burst', 'spent', 'knocked')
            or type(oil['xy']) is not list or len(oil['xy']) != 2
            or any(type(v) is not int or not 0 <= v < 2**24 for v in oil['xy'])):
        raise ValueError('万人屠油坛位置或阶段不符')
    actor = actor_id(context['id'], JAR)
    hp = context['hp'].get(str(actor))
    if (actor in context['dead'] or (hp is not None) != (oil['phase'] in ('live', 'burst'))
            or hp is not None and hp[1] != 100 or oil['phase'] == 'live' and hp[0] != hp[1]):
        raise ValueError('万人屠油坛气血不符')


class WanOil:
    skill = DAMAGE

    def __init__(self, owner):
        self.m, self.r, self.boss = owner, owner.r, owner.boss
        self.actor = actor_id(self.r.instance, JAR)
        self.guest = actor_id(self.r.instance, GUEST)
        self.node = self.previous = self.push = self.query = self.ground = None
        self.shown = False
        self.too_fast = False

    @property
    def saved(self):
        return self.m.progress.get('oil')

    @property
    def receipt(self):
        return f'wanrentu:{self.r.instance}:oil:{self.m.mist.token}'

    def coordinates(self):
        points = layout(self.m.map_id)[0].copy()
        if self.saved is not None:
            points[JAR] = self.saved['xy']
        return points

    def stage_boundary(self, context):
        progress = context['wanrentu']
        oil = progress['oil']
        if progress['mist']['phase'] != 1 or 'reprise' in progress:
            discard(context)
            progress.pop('oil')
        elif oil['phase'] == 'live':
            current, hp = context['hp'][str(self.actor)]
            if current < hp:
                oil['phase'] = 'burst'

    def advance(self, draft):
        ctx = draft.travel['instance']
        ctx['wanrentu']['oil']['phase'] = 'spent'
        discard(ctx)

    def quote(self, defender, **kwargs):
        from native_all_dungeon_attacks import damage_catalog
        from native_dungeon_damage import POLICY, quote_npc_attack
        caster = replace(self.r._npc(), position=self.point(JAR)[0], learned_skills=(DAMAGE,))
        return quote_npc_attack(DAMAGE, caster, defender, policy=POLICY, rng=self.r.rng,
                                catalog_data=damage_catalog(), aggregate_combo=False, now=self.r.clock(), **kwargs)

    def point(self, slot):
        p = self.m.mist.ground[slot]
        return (p['x'], p['y'], p['physical_z'], p['layer']), (p['x'], p['y'], p['wire_z'], p['layer'])

    def spawn(self, slot):
        actor = actor_id(self.r.instance, slot)
        attrs = layout(self.m.map_id)[1][slot]
        down = self.saved['phase'] == 'knocked'
        physical, wire = self.point(LANDING if down else slot)
        hp = tuple(self.r.context['hp'][str(actor)]) if slot == JAR else (int(attrs['nMAX_HP']),) * 2
        npc = NpcSpawn(actor, int(attrs['dwNpcID']), *wire[:3], layer=wire[3], level=int(attrs['nLevel']),
                       name='油坛' if slot == JAR else '酒徒', instance_id=slot, hp=hp,
                       camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))
        packets = [build_npc_spawn(npc)]
        if slot == JAR:
            self.node, powers = combat_barrel(npc, attrs, physical, wire)
            self.r.dungeon_units[actor] = self.node
            packets.append(powers)
        else:
            for buff in (1016, DOWN if down else 59529):
                packets.append(build_buff_add(actor, buff, actor, buff, 0, run_forever=True))
        return packets

    def on_foot(self):
        sample = self.r.entry_sample(self.r.scene, self.m.actor, self.m.map_id)
        return (self.m.mounted is None
                and air_facts(dict(scope=self.m.mist.scope()), sample).get('original_native_is_air') is not True)

    def start(self, point, now):
        packets = []
        if self.saved is None:
            draft = copy.deepcopy(self.r.store.state)
            ctx = draft.travel['instance']
            ctx['wanrentu']['oil'] = dict(phase='live', xy=list(layout(self.m.map_id)[0][JAR]))
            ctx['hp'][str(self.actor)] = [100, 100]
            packets = self.m.reprise.commit(draft, 'oil-start')
            if packets is None:
                return None
        self.shown = True
        packets.extend(self.spawn(GUEST))
        if self.saved['phase'] == 'live':
            packets.extend(self.spawn(JAR))
            if self.on_foot():
                self.previous = point, now
            packets.extend(self.r._notice('徒步慢推油坛撞飞酒徒，速度超过8点或技能击中油坛会引爆，远离3米范围！'))
        return packets

    def retire(self, send_leave=True):
        self.r.dungeon_units.pop(self.actor)
        self.node = self.previous = self.push = None
        self.too_fast = False
        if self.query is not None:
            self.r.terrain.cancel_height(self.query[0])
            self.query = None
        return [build_npc_leave(self.actor)] if send_leave else []

    def explode(self, point):
        from native_dungeon_wanrentu import HammerHit
        r, m = self.r, self.m
        if self.too_fast:
            draft = copy.deepcopy(r.store.state)
            draft.travel['instance']['wanrentu']['oil']['phase'] = 'burst'
            if m.reprise.commit(draft, 'oil-speed') is None:
                return None
            self.too_fast = False
        before = r.store.state
        if inside_radius(self.point(JAR)[0], point, RADIUS):
            m.issued = hit = HammerHit(m, DAMAGE, self.receipt, m.step, self)
            try:
                packets = r._attack(point, environment=hit)
            except OSError as error:
                if r.store.state is not before:
                    raise
                r.emit('wanrentu_oil_store_deferred', instance=r.instance, reason=str(error))
                return None
            finally:
                m.issued = None
            if not m.active():
                return packets
            if hit.receipt not in r.context['casts']:
                return None
        else:
            draft = copy.deepcopy(before)
            self.advance(draft)
            packets = m.reprise.commit(draft, 'oil-miss')
            if packets is None:
                return None
        # 重进时已击碎的油坛只补结算，不能再以零血目标出生。
        if self.node is not None:
            packets.extend([m.cast(BURST, self.actor), *self.retire()])
        return packets

    def move(self, now):
        xy, point, at = self.push
        if self.ground is None and not take_ground(self, now, {JAR: xy}):
            if self.query is None:
                self.push = self.previous = None
            return []
        p = self.ground[JAR]
        origin = self.node['physical']
        target = (*xy, p['physical_z'], p['layer'])
        if abs(target[2] - origin[2]) > HEIGHT:
            self.push = self.ground = self.previous = None
            return []
        guest, wire = self.point(GUEST)
        distance = math.dist(origin[:3], target[:3])
        knocked = contact([origin, target], [distance], guest, REACH, HEIGHT, 0, distance) is not None
        draft = copy.deepcopy(self.r.store.state)
        ctx = draft.travel['instance']
        oil = ctx['wanrentu']['oil']
        oil['xy'] = xy
        if knocked:
            oil['phase'] = 'knocked'
            discard(ctx)
        packets = self.m.reprise.commit(draft, 'oil-push')
        if packets is None:
            return None
        self.m.mist.ground[JAR] = p
        self.push = self.ground = None
        self.previous = point, at
        direction = math.atan2(target[1] - origin[1], target[0] - origin[0])
        self.node.update(physical=target, wire=(*xy, p['wire_z'], p['layer']))
        packets.append(build_npc_stop(self.actor, self.node['wire'], direction))
        if knocked:
            _, landing = self.point(LANDING)
            heading = math.atan2(landing[1] - wire[1], landing[0] - wire[0])
            packets.extend([self.m.cast(20262531, self.guest),
                            build_npc_move(self.guest, wire, landing, heading, speed=1800),
                            build_buff_add(self.guest, DOWN, self.guest, DOWN, 0, run_forever=True),
                            *self.retire(), *self.r._notice('油坛撞飞了酒徒！')])
        return packets

    def poll(self, point, now):
        if self.too_fast or self.saved['phase'] == 'burst':
            return self.explode(point)
        if self.node is None:
            return []
        if self.push is not None:
            return self.move(now)
        if not self.on_foot():
            self.previous = None
            return []
        previous = self.previous
        self.previous = point, now
        if previous is None:
            return []
        start, at = previous
        current = self.node['physical']
        if (now <= at or point[3] != current[3] or abs(point[2] - current[2]) > HEIGHT
                or not inside_radius(current, start, REACH, height_cm=HEIGHT)):
            return []
        dx, dy = point[0] - start[0], point[1] - start[1]
        if dx * (current[0] - start[0]) + dy * (current[1] - start[1]) <= 0:
            return []
        if math.hypot(dx, dy) > SPEED * round(now - at, 6):
            self.too_fast = True
            return self.explode(point)
        xy = [round(current[0] + dx), round(current[1] + dy)]
        if xy == self.saved['xy']:
            return []
        self.push = xy, point, now
        return self.move(now)

    def cleanup(self, *, send_leave=True):
        packets = self.retire(send_leave) if self.node is not None else []
        if self.shown:
            packets.append(build_npc_leave(self.guest))
            self.shown = False
        return packets
