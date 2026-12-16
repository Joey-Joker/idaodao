"""万人屠在85%转阶段前的百发百中与四火药桶。"""
import copy
from dataclasses import replace
from functools import lru_cache
import hashlib
from xml.etree import ElementTree

from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_cast_visuals import CastVisuals
from native_dungeon_packets import build_unit_powers
from native_dungeon_wanrentu_mist import take_ground
from native_dungeon_wanrentu_reprise import THRESHOLD as NEXT_GATE
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn


# 单人把三人点名依次落在当前角色，每轮仅开放一只新空桶。
EMPTY = {202590: (1224, 1273, 1274), 202591: (1224, 1225, 1226)}
POWDER = (1263, 1264, 1265, 1266)
OFFSETS = {202590: (2255280340, 2255296108, 2255345808, 2255355212),
           202591: (2255089589, 2255105350, 2255155029, 2255164428)}
SHELTER_MS, FUSE_MS = 3000, 10000
FATAL, BLAST = 20262535, 20262617
FUSE, WEAK, DONE = len(EMPTY[202590]), 4, 5
# 静态道具模板血量高于普通首领，离线可击破桶取同图滚火药桶的100点。
BARREL_HP = 100


@lru_cache(maxsize=2)
def layout(mid):
    from native_dungeon_wanrentu import DESIGNER, SOURCE, TEMPLATES
    root = ElementTree.fromstring((SOURCE / DESIGNER[mid]).read_bytes().replace(b'[XlsProp]', b'XlsProp'))
    points = {int(i.attrib['InstanceID']): i.attrib for i in root.iter('DesignerItem')}
    first = TEMPLATES[mid][0]
    base = first[0] - 3
    templates = dict.fromkeys(EMPTY[mid], first)
    for slot, number, offset in zip(POWDER, (5, 7, 14, 15), OFFSETS[mid], strict=True):
        templates[slot] = base + number, offset
    coords, attrs = {}, {}
    for slot, (ident, offset) in templates.items():
        p = points[slot]
        raw = (SOURCE / f'all_npc_{ident}_{offset}.fragment.xml').read_bytes().split(b'>', 1)[0]
        row = ElementTree.fromstring(raw.rstrip(b'/') + b'/>').attrib
        if p['NPCID'] != row['dwNpcID']:
            raise ValueError('万人屠点名桶与场景布点不符')
        coords[slot], attrs[slot] = (int(p['PosX']), int(p['PosY'])), row
    return coords, attrs


def actor_id(instance, slot):
    digest = hashlib.sha256(f'wanrentu:{instance}:{slot}'.encode()).digest()
    return (2 << 48) | int.from_bytes(digest[:6], 'big')


def discard_units(context):
    for slot in POWDER:
        actor = actor_id(context['id'], slot)
        context['hp'].pop(str(actor), None)
        if actor in context['dead']:
            context['dead'].remove(actor)


def validate_trial(context):
    state = context['wanrentu']['trial']
    if (type(state) is not dict or set(state) != {'round', 'due'}
            or type(state['round']) is not int or not 0 <= state['round'] <= DONE
            or type(state['due']) is not int or state['due'] < 0
            or (state['due'] == 0) != (state['round'] == DONE)):
        raise ValueError('万人屠点名轮次或时限不符')
    for slot in POWDER:
        actor = actor_id(context['id'], slot)
        hp = context['hp'].get(str(actor))
        dead = actor in context['dead']
        if state['round'] in (FUSE, WEAK):
            if (hp is None or hp[1] != BARREL_HP or (hp[0] == 0) != dead
                    or state['round'] == WEAK and not dead):
                raise ValueError('万人屠火药桶与虚弱进度不符')
        elif hp is not None or dead:
            raise ValueError('万人屠火药桶未退场')


def combat_barrel(npc, attrs, physical, wire):
    slot, actor, hp = npc.instance_id, npc.actor, npc.hp
    dp = (int(attrs['nMAX_DINGLI']),) * 2
    row = dict(boss_id=slot, template_id=npc.template_id, name=npc.name, level=npc.level,
               max_hp=hp[1], skills=[], original_definition=dict(attributes=attrs))
    node = dict(
        row=row, actor=actor, hp=hp, dingli=dp, physical=physical, wire=wire, spawn_physical=physical,
        spawn_wire=wire, step=None, visible=True, enemy=True, aggro=True, skill_index=0, target_is_boss=False,
        owned_facing_radians=0., owned_facing_verified=True, owned_facing_origin='万人屠桶坛出生朝向')
    return node, build_unit_powers(actor, hp=hp, dingli=dp)


class WanTrial:
    def __init__(self, owner):
        self.m, self.r, self.boss = owner, owner.r, owner.boss
        self.visuals = CastVisuals()
        self.query = self.ground = self.shown = None
        self.nodes = {}

    @property
    def saved(self):
        return self.m.progress.get('trial')

    @property
    def skill(self):
        return FATAL if self.saved['round'] < FUSE else BLAST

    @property
    def receipt(self):
        state = self.saved
        return f'wanrentu:{self.r.instance}:trial:{state["round"]}:{state["due"]}'

    def pending(self):
        if self.saved is not None:
            return self.saved['round'] != DONE
        from native_dungeon_wanrentu_mist import THRESHOLD
        hp, maximum = self.boss['hp']
        return (self.m.step == len(self.m.sequence) and hp == maximum * THRESHOLD // 100
                and self.m.mist.saved is None and self.m.reprise.saved is None)

    def weak_until(self):
        return self.saved['due'] if self.saved is not None and self.saved['round'] == WEAK else 0

    def project(self, combatant):
        if combatant.actor_id in self.nodes:
            if self.saved['round'] != FUSE or self.m.wall_ms() >= self.saved['due']:
                return replace(combatant, hp_floor=combatant.hp)
        elif self.weak_until() > self.m.wall_ms() and combatant.actor_id == self.boss['actor']:
            return replace(combatant, hp_floor=min(combatant.hp, combatant.max_hp * NEXT_GATE // 100))
        return combatant

    def advance(self, draft):
        ctx = draft.travel['instance']
        progress = ctx['wanrentu']
        number = 0 if self.saved is None else self.saved['round'] + 1
        now = self.m.wall_ms()
        progress['weak_until'] = 0
        if number < FUSE:
            due = now + SHELTER_MS
        elif number == FUSE:
            due = now + FUSE_MS
            for slot in POWDER:
                ctx['hp'][str(actor_id(ctx['id'], slot))] = [BARREL_HP, BARREL_HP]
        else:
            discard_units(ctx)
            for slot in POWDER:
                progress.get('barrel_positions', {}).pop(str(slot), None)
            number, due = DONE, 0
        progress['trial'] = dict(round=number, due=due)

    def stage_death(self, ctx, node):
        from native_dungeon_wanrentu import WEAK_MS
        actor = node['actor']
        if self.nodes.get(actor) is not node or actor in ctx['dead']:
            raise ValueError('万人屠火药桶已被击破或更换')
        ctx['dead'].append(actor)
        ctx['wanrentu'].get('barrel_positions', {}).pop(str(node['row']['boss_id']), None)
        trial = ctx['wanrentu']['trial']
        now = self.m.wall_ms()
        if now < trial['due'] and all(actor_id(ctx['id'], slot) in ctx['dead'] for slot in POWDER):
            trial.update(round=WEAK, due=now + WEAK_MS)

    def spawn(self, slot):
        from native_dungeon_wanrentu import Barrel, TYPE_MARKS
        p = self.ground[slot]
        wire = p['x'], p['y'], p['wire_z'], p['layer']
        physical = (*wire[:2], p['physical_z'], wire[3])
        attrs = layout(self.m.map_id)[1][slot]
        actor = actor_id(self.r.instance, slot)
        powder = slot in POWDER
        hp = tuple(self.r.context['hp'][str(actor)]) if powder else (int(attrs['nMAX_HP']),) * 2
        npc = NpcSpawn(actor, int(attrs['dwNpcID']), *wire[:3], layer=wire[3], name=attrs['szName'],
                       instance_id=slot, level=int(attrs['nLevel']), hp=hp, camp=int(attrs['dwGang']),
                       nature=int(attrs['dwAttitude']))
        packets = [build_npc_spawn(npc)]
        self.m.barrels[actor] = Barrel(actor, slot, 2 if powder else 0, physical, wire)
        if not powder:
            packets.extend(build_buff_add(actor, b, actor, b, 0, run_forever=True)
                           for b in (59547, 59506, 59503, TYPE_MARKS[0]))
            return packets
        node, powers = combat_barrel(npc, attrs, physical, wire)
        self.nodes[actor] = self.r.dungeon_units[actor] = node
        return packets + [powers]

    def retire(self, actor, *, burst=False, send_leave=True):
        self.nodes.pop(actor)
        self.r.dungeon_units.pop(actor)
        if burst:
            return self.m.break_barrel(self.m.barrels[actor])
        self.m.barrels.pop(actor)
        return [build_npc_leave(actor)] if send_leave else []

    def finish(self, routine):
        from native_dungeon_wanrentu import MARK, RUSH_MARK
        if self.shown is None:
            return []
        powder = self.shown == FUSE
        self.shown = None
        mark = RUSH_MARK if powder else MARK
        packets = self.visuals.end(BLAST if powder else FATAL, routine)
        packets.append(build_buff_remove(self.m.actor, mark, mark))
        return packets if powder else packets + self.m.clear_barrels()

    def begin(self, position, now):
        from native_dungeon_wanrentu import MARK, RUSH_MARK
        self.shown = number = self.saved['round']
        left = self.saved['due'] - self.m.wall_ms()
        packets = []
        if number == FUSE:
            for slot in POWDER:
                if actor_id(self.r.instance, slot) not in self.r.context['dead']:
                    packets.extend(self.spawn(slot))
            mark = RUSH_MARK
            text = f'火药桶点名！{(left + 999) // 1000}秒内击破剩余{len(self.nodes)}个桶，否则全场爆炸。可骑桶聚拢。'
        else:
            packets.extend(self.spawn(EMPTY[self.m.map_id][number]))
            mark = MARK
            text = f'百发百中第{number + 1}次点名，靠近新空桶使用骑空桶，倒计时结束前留在桶内！'
        return packets + self.m.telegraph(self.visuals, self.skill, position, now, left, mark, text)[1]

    def settle(self, position):
        from native_dungeon_wanrentu import HammerHit
        m, r = self.m, self.r
        barrel = m.mounted
        if self.saved['round'] < FUSE and barrel is not None and m.in_barrel(barrel, position):
            draft = copy.deepcopy(r.store.state)
            self.advance(draft)
            packets = m.reprise.commit(draft, 'shelter')
            if packets is None:
                return []
            packets.extend([m.cast(FATAL, self.boss['actor'], target=barrel.actor), *r._notice('空桶挡下了百发百中。')])
        else:
            before = r.store.state
            m.issued = hit = HammerHit(m, self.skill, self.receipt, m.step, self)
            try:
                packets = r._attack(position, environment=hit)
            except OSError as error:
                if r.store.state is not before:
                    raise
                r.emit('wanrentu_trial_store_deferred', instance=r.instance, receipt=hit.receipt, reason=str(error))
                return []
            finally:
                m.issued = None
            if hit.receipt not in r.context['casts'] or not m.active():
                return packets
            if hit.skill_id == BLAST:
                for actor in tuple(self.nodes):
                    packets.extend(self.retire(actor, burst=True))
        return packets + self.finish(0x400)

    def poll(self, position, now):
        r, m = self.r, self.m
        packets = []
        if not self.ground and (self.saved is None or self.saved['round'] < WEAK and m.wall_ms() < self.saved['due']):
            points = layout(m.map_id)[0].copy()
            for slot in POWDER:
                xy = m.progress.get('barrel_positions', {}).get(str(slot))
                if xy is not None:
                    points[slot] = xy
            if not take_ground(self, now, points):
                return []
        if self.saved is None:
            if m.mounted is not None:
                dropped = m.drop_barrel()
                if dropped is None:
                    return []
                packets.extend(dropped)
            draft = copy.deepcopy(r.store.state)
            draft.travel['instance']['wanrentu'] = copy.deepcopy(m.progress)
            self.advance(draft)
            result = m.reprise.commit(draft, 'shelter-start')
            if result is None:
                return packets
            packets.extend(result + m.clear_barrels())
        for actor in tuple(self.nodes):
            if actor in r.context['dead']:
                packets.extend(self.retire(actor, burst=True))
        if self.saved['round'] == WEAK:
            packets.extend(self.finish(0x400))
            if m.wall_ms() >= self.saved['due']:
                draft = copy.deepcopy(r.store.state)
                self.advance(draft)
                packets.extend(m.reprise.commit(draft, 'powder-end') or ())
            return packets
        if m.wall_ms() >= self.saved['due']:
            packets.extend(self.settle(position))
            if not m.active() or self.saved['round'] == DONE or m.wall_ms() >= self.saved['due']:
                return packets
        if self.shown is None:
            if not self.ground:
                return packets
            packets.extend(self.begin(position, now))
        if m.mounted is None:
            nearby = m.nearby(position)
            packets.extend(m.offer(nearby[0].kind if nearby else None))
        return packets

    def cleanup(self, send_leave):
        if self.query is not None:
            self.r.terrain.cancel_height(self.query[0])
            self.query = None
        packets = self.finish(0x200)
        for actor in tuple(self.nodes):
            packets.extend(self.retire(actor, send_leave=send_leave))
        return packets
