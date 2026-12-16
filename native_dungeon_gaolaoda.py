"""渡厄快活林高老大的欲望之花、买命钱与杀手任务转场。"""
import copy
import hashlib
import math
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree

from fashion_skill_protocol import build_skill_change
from native_air_fact import project as air_facts
from native_buff_protocol import build_buff_add, build_buff_remove, build_buff_update
from native_career_target_registry import inside_radius
from native_dungeon_cast_visuals import CastVisuals
from native_dungeon_gaolaoda_bloom import GaoBloom, validate_bloom
from native_dungeon_gaolaoda_coins import CHECKING, PAID, GaoCoins, validate_coins
from native_dungeon_gaolaoda_desire import GaoDesire
from native_dungeon_gaolaoda_trial import GAO_KEY, GUARD, HIDDEN, INTRO_MS, MAX_DESIRE, STAR_SLOT, GaoTrial, validate_trial
from native_dungeon_packets import build_npc_stop
from native_dungeon_units import position as unit_position, request_target
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from skill_protocol import build_cast_visual_probe, decode_cast_request
from skill_support import build_cast_failure


KEY = GAO_KEY
BOSSES = {202590: 20262601, 202591: 20262201}
FLOWER = 20262202
SPOTS = {76: (79511, 137237), 77: (82284, 137365), 78: (80743, 139762)}
LATE_SPOTS = {1189: (82106, 139156), 1190: (79362, 139125)}
PICKUP, DROP = 20263022, 20263024
OFFER, HOLDING, CARRY = 60006, 60007, 60008
REACH, HEIGHT, OFFER_MS = 200, 300, 600
RETREAT = 20263045
CENTER = (80630, 140633)
THRESHOLD, STAR_THRESHOLD, FINAL_THRESHOLD, RETREAT_SECONDS = 81, 51, 21, 2


@lru_cache(maxsize=1)
def flower_template():
    file = Path(__file__).parent / 'static/dungeons/all_sources/all_npc_20262202_2255453329.fragment.xml'
    header = file.read_bytes().split(b'>', 1)[0]
    return ElementTree.fromstring(header.rstrip(b'/') + b'/>').attrib


def validate_saved(context):
    state = context[KEY]
    optional = {'trial', 'coins', 'star', 'final_coins', 'desire', 'bloom'}
    if context['map_id'] not in BOSSES or type(state) is not dict or set(state) - optional != {'flight', 'held', 'drops'}:
        raise ValueError('高老大阶段存档不符')
    if 'bloom' in state:
        validate_bloom(state['bloom'], context['map_id'])
    if 'desire' in state:
        desire = state['desire']
        if (type(desire) is not dict or set(desire) != {'boss', 'absorbed'}
                or any(type(v) is not int or not 0 <= v <= MAX_DESIRE for v in desire.values())):
            raise ValueError('高老大欲望深渊层数不符')
    flight, held, drops = state['flight'], state['held'], state['drops']
    if type(flight) is not int or flight not in (0, 1, 2):
        raise ValueError('高老大回位或欲望之花存档不符')
    if 'trial' in state:
        if flight != 2:
            raise ValueError('高老大回位后才可进行杀手任务')
        validate_trial(state['trial'], context)
    if 'coins' in state:
        if 'trial' not in state or state['trial']['phase'] != 'done':
            raise ValueError('首次杀手任务之后才开始买命钱')
        validate_coins(state['coins'], context['map_id'])
    spots = SPOTS
    if 'star' in state:
        if 'coins' not in state:
            raise ValueError('买命钱结算先于星流剑任务')
        validate_trial(state['star'], context, STAR_SLOT)
        if state['star']['phase'] in ('return', 'done'):
            spots = {**SPOTS, **LATE_SPOTS}
    if 'final_coins' in state:
        if 'star' not in state or state['star']['phase'] != 'done':
            raise ValueError('星流剑任务完成后才开始末轮买命钱')
        validate_coins(state['final_coins'], context['map_id'], final=True)
    if (type(held) is not int or held not in (0, *spots)
            or type(drops) is not dict or not drops.keys() <= {str(slot) for slot in spots}
            or any(type(xy) is not list or len(xy) != 2
                   or any(type(v) is not int or not -(1 << 31) <= v < (1 << 31) for v in xy)
                   for xy in drops.values())):
        raise ValueError('高老大欲望之花位置或持有状态不符')


def handle_request(coordinator, mid, inner):
    if mid != 0x172 or len(inner) < 38:
        return None
    skill = int.from_bytes(inner[32:36], 'big')
    if skill not in (PICKUP, DROP):
        return None
    flow = int.from_bytes(inner[36:38], 'big')
    mechanic = coordinator.dungeon.document_mechanics if coordinator.dungeon is not None else None
    if type(mechanic) is GaoLaoda:
        return mechanic.request(inner, skill, flow)
    return [build_cast_failure(skill, flow)]


@dataclass(frozen=True)
class Flower:
    actor: int
    slot: int
    position: tuple


class GaoLaoda:
    def __init__(self, runtime):
        self.r, self.boss = runtime, runtime.boss
        self.actor, self.map_id = runtime.mall.actor, runtime.context['map_id']
        self.flowers = None
        self.offered_until = 0
        self.carry_shown = False
        self.last_request = {}
        self.queries = {}
        self.visuals = CastVisuals()
        self.landing = self.finish_at = None
        self.arrived = False
        self.trial = GaoTrial(self)
        self.star = GaoTrial(self, star=True)
        self.coins = GaoCoins(self)
        self.desire = GaoDesire(self)
        self.bloom = GaoBloom(self)
        self.late_flowers = False

    @property
    def saved(self):
        return self.r.context.get(KEY, dict(flight=0, held=0, drops={}))

    def active(self):
        return self.r.active() and self.boss['hp'][0] > 0 and self.r.store.state.powers[0][0] > 0

    def snapshot(self):
        return dict(flight=self.saved['flight'], held=self.saved['held'], flowers=len(self.flowers or {}),
                    trial=self.trial.saved, coins=self.saved.get('coins'), star=self.star.saved,
                    final_coins=self.saved.get('final_coins'), boss_desire=self.desire.saved['boss'],
                    player_desire=self.desire.player, bloom=self.bloom.saved)

    def project(self, combatant):
        if combatant.actor_id in (self.boss['actor'], self.trial.actor, self.star.actor) and self.desire.lost():
            return replace(combatant, hp_floor=combatant.hp, visible=False)
        if combatant.actor_id != self.boss['actor']:
            return combatant
        hp, maximum = self.boss['hp']
        if self.trial.pending():
            combatant = replace(combatant, hp_floor=min(hp, maximum * THRESHOLD // 100),
                                visible=HIDDEN not in self.trial.buffs)
        elif self.star.pending():
            combatant = replace(combatant, hp_floor=min(hp, maximum * STAR_THRESHOLD // 100),
                                visible=HIDDEN not in self.star.buffs)
        elif not self.coins.finished():
            combatant = replace(combatant, hp_floor=min(hp, maximum * FINAL_THRESHOLD // 100))
        return combatant

    def stage_boundary(self, draft):
        context = draft.travel['instance']
        if (context is not None and context['id'] == self.r.instance
                and (draft.powers[0][0] <= 0 or self.boss['actor'] in context['dead'])):
            context.pop(KEY, None)
            return True
        return False

    def commit(self, operation, *, jar_inside=None, **changes):
        draft = copy.deepcopy(self.r.store.state)
        draft.travel['instance'][KEY] = dict(self.saved, **changes)
        return self.persist(operation, draft, jar_inside=jar_inside)

    def persist(self, operation, draft, *, jar_inside=None):
        r = self.r
        before = r.store.state
        try:
            if self.coins.in_jar or jar_inside:
                departing = self.desire.player_layers(draft.travel['instance'][KEY]) == MAX_DESIRE
                if departing:
                    jar_inside = False
                if jar_inside is not None and jar_inside != self.coins.in_jar:
                    return self.coins.commit_speed(draft, jar_inside, departing=departing)
            return r._commit(draft)
        except OSError as error:
            if r.store.state is not before:
                raise
            r.emit('gaolaoda_store_deferred', instance=r.instance, operation=operation, reason=str(error))
            return None

    def cancel_ground(self, kind):
        query = self.queries.pop(kind, None)
        if query is not None:
            self.r.terrain.cancel_height(query[0])

    def ground(self, kind, locations, now):
        r = self.r
        if kind not in self.queries:
            _, _, z, layer = self.boss['spawn_wire']
            points = [dict(key=str(key), x=x, y=y, layer=layer) for key, (x, y) in locations.items()]
            ticket = r.terrain.request(r.scene, self.actor, self.map_id, points, z)
            if ticket is not None:
                self.queries[kind] = ticket, now + 3
            return None
        ticket, expires = self.queries[kind]
        reply = r.terrain.take(ticket)
        if reply is None:
            if now >= expires:
                self.cancel_ground(kind)
            return None
        del self.queries[kind]
        ground = {p['key']: p for p in reply['points'] if p['ok'] and 0 <= p['wire_z'] < 2**24}
        return ground if ground.keys() == {str(key) for key in locations} else None

    def spawn_flower(self, slot, physical, wire):
        actor = (2 << 48) | int.from_bytes(hashlib.sha256(f'{KEY}:{self.r.instance}:{slot}'.encode()).digest()[:6], 'big')
        self.flowers[slot] = Flower(actor, slot, physical)
        attrs = flower_template()
        hp = int(attrs['nMAX_HP'])
        npc = NpcSpawn(actor, FLOWER, *wire[:3], layer=wire[3], name=attrs['szName'], level=int(attrs['nLevel']),
                       instance_id=slot, hp=(hp, hp), camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))
        return [build_npc_spawn(npc), *(build_buff_add(actor, i, actor, i, 0, run_forever=True)
                                        for i in (310051, 2122, 1002, 60004, 60005, 1016))]

    def nearby(self, physical):
        return sorted((f for f in (self.flowers or {}).values()
                       if inside_radius(f.position, physical, REACH, height_cm=HEIGHT)),
                      key=lambda f: math.dist(f.position[:3], physical[:3]))

    def clear_offer(self):
        if not self.offered_until:
            return []
        self.offered_until = 0
        return [build_buff_remove(self.actor, OFFER, OFFER), build_skill_change(PICKUP, forget=True, source_type=1)]

    def sync_carry(self, shown):
        if shown == self.carry_shown:
            return []
        self.carry_shown = shown
        buffs = [build_buff_add(self.actor, i, self.actor, i, 0, run_forever=True) if shown
                 else build_buff_remove(self.actor, i, i) for i in (HOLDING, CARRY)]
        return [*buffs, build_skill_change(DROP, forget=not shown, source_type=1)]

    def poll_flowers(self, physical, now):
        held = self.saved['held']
        packets = self.sync_carry(bool(held))
        star = self.star.saved
        late = star is not None and (star['phase'] == 'done' or star['phase'] == 'return'
                                     and self.trial.wall_ms() >= star['until_ms'] - 2000)
        if self.flowers is None or late and not self.late_flowers:
            spots = SPOTS if self.flowers is None else {}
            if late:
                spots = {**spots, **LATE_SPOTS}
            drops = self.saved['drops']
            ground = self.ground('late-flowers' if self.flowers is not None else 'flowers',
                                 {s: drops.get(str(s), xy) for s, xy in spots.items() if s != held}, now)
            if ground is None and self.flowers is None:
                return packets
            if ground is not None:
                if self.flowers is None:
                    self.flowers = {}
                for key, p in ground.items():
                    wire = p['x'], p['y'], p['wire_z'], p['layer']
                    packets.extend(self.spawn_flower(int(key), (*wire[:2], p['physical_z'], wire[3]), wire))
                self.late_flowers = late
        if held or not (nearby := self.nearby(physical)):
            return packets + self.clear_offer()
        if now < self.offered_until - .2:
            return packets
        if now < self.offered_until:
            packets.append(build_buff_update(self.actor, OFFER, OFFER, OFFER_MS, layers=1))
        else:
            packets.extend((build_buff_add(self.actor, OFFER, nearby[0].actor, OFFER, OFFER_MS),
                            build_skill_change(PICKUP, forget=False, source_type=1)))
        self.offered_until = now + OFFER_MS / 1000
        return packets

    def request(self, inner, skill, flow):
        fail = [build_cast_failure(skill, flow)]
        if (int.from_bytes(inner[16:24], 'big') != self.actor or not self.active()
                or self.flowers is None or self.desire.lost() or self.bloom.bound()):
            return fail
        if self.last_request.get(skill) == flow:
            return []
        try:
            parsed = decode_cast_request(inner)
        except ValueError:
            return fail
        if parsed['target_type'] not in (0, 1, 3, 5, 6):
            return fail
        target = request_target(dict(parsed, selected_target_id=0))
        r = self.r
        sample = r._sample()
        entry = r.c.active[0].entry_skills
        if sample is None or entry is not None and entry.controlled(self.actor):
            return fail
        physical, wire = sample
        held = self.saved['held']
        now = r.clock()
        elapsed = self.desire.advance(now)
        if elapsed is None:
            return fail
        if self.desire.lost():
            return elapsed + self.desire.depart(now) + fail
        elapsed.extend(self.coins.sync_player())
        fail = elapsed + fail
        if skill == PICKUP:
            if held or now >= self.offered_until:
                return fail
            flower = next((f for f in self.nearby(physical) if target in (0, self.actor, f.actor)), None)
            if flower is None or (packets := self.commit('pickup', held=flower.slot)) is None:
                return fail
            del self.flowers[flower.slot]
            self.last_request[skill] = flow
            return [*elapsed, *packets, build_cast_visual_probe(skill, self.actor, flow, routine=0x101, target=flower.actor),
                    build_npc_leave(flower.actor), *self.clear_offer(), *self.sync_carry(True)]
        leash = max(3000, int(self.boss['row']['original_definition']['attributes'].get('nChaseRange', 8000)))
        if (not held or target not in (0, self.actor) or not 0 <= wire[2] < 2**24
                or not inside_radius(self.boss['spawn_physical'], physical, leash)):
            return fail
        native = r.entry_sample(r.scene, self.actor, self.map_id)
        scope = self.actor, self.map_id, r.scene, r.instance
        if air_facts(dict(scope=scope), native).get('original_native_is_air') is True:
            return fail
        drops = dict(self.saved['drops'])
        drops[str(held)] = list(wire[:2])
        if (packets := self.commit('drop', held=0, drops=drops)) is None:
            return fail
        self.last_request[skill] = flow
        return [*elapsed, *packets, build_cast_visual_probe(skill, self.actor, flow, routine=0x101, target=self.actor),
                *self.sync_carry(False), *self.spawn_flower(held, physical, wire)]

    def needs_retreat(self):
        hp, maximum = self.boss['hp']
        return not self.arrived and hp <= maximum * THRESHOLD // 100

    def holds_boss(self):
        return self.active() and (self.desire.lost() or self.needs_retreat()
                                  or self.arrived and (self.trial.pending() or self.at_coin_gate()))

    def at_coin_gate(self):
        hp, maximum = self.boss['hp']
        threshold = FINAL_THRESHOLD if self.coins.second else STAR_THRESHOLD
        return not self.coins.finished() and hp <= maximum * threshold // 100

    def begin_relocation(self, now):
        r, b = self.r, self.boss
        r._cancel_walk_query()
        at, wire = unit_position(b, now)
        direction = math.atan2(self.landing['y'] - at[1], self.landing['x'] - at[0])
        b.update(physical=at, wire=wire, step=None)
        return [*r._interrupt_boss_stage(b, now), build_npc_stop(b['actor'], wire, direction),
                self.visuals.begin(r, RETREAT, RETREAT, b['actor'], routine=0x21, direction=direction)]

    def land_relocation(self, physical, now):
        p, b = self.landing, self.boss
        wire = p['x'], p['y'], p['wire_z'], p['layer']
        direction = math.atan2(physical[1] - p['y'], physical[0] - p['x'])
        b.update(physical=(*wire[:2], p['physical_z'], wire[3]), wire=wire, step=None,
                 owned_facing_radians=direction, owned_facing_verified=True,
                 owned_facing_origin='高老大回位后面向角色', next_attack=max(b['next_attack'], now + .35))
        return [build_npc_stop(b['actor'], wire, direction), *self.visuals.end(RETREAT, 0x400)]

    def retreat(self, physical, now):
        flight = self.saved['flight']
        if self.landing is None:
            ground = self.ground('retreat', {'center': CENTER}, now)
            if ground is None:
                return []
            self.landing = ground['center']
        if flight < 2 and self.finish_at is None:
            packets = self.commit('retreat', flight=1) if flight == 0 else []
            if packets is None:
                return []
            self.finish_at = now + RETREAT_SECONDS
            return [*packets, *self.trial.sync_buffs(GUARD), *self.begin_relocation(now)]
        if flight < 2 and now < self.finish_at:
            return []
        packets = self.commit('land', flight=2) if flight < 2 else []
        if packets is None:
            return []
        self.arrived = True
        self.finish_at = None
        return packets + self.land_relocation(physical, now)

    def star_retreat(self, physical, now):
        wall = self.trial.wall_ms()
        packets = self.check_buffs()
        until = self.star.saved['until_ms']
        if wall < until:
            if RETREAT not in self.visuals.opened:
                packets.extend(self.begin_relocation(now))
            return packets
        committed = self.star.commit_phase('intro', wall + INTRO_MS)
        if committed is None:
            return packets
        return packets + committed + self.land_relocation(physical, now)

    def check_buffs(self):
        paid = (PAID,) if self.coins.paid() else ()
        return self.star.sync_buffs(GUARD, CHECKING, *paid)

    def poll(self, physical, now):
        if not self.active():
            return []
        if self.desire.lost():
            return self.desire.depart(now)
        packets = self.desire.advance(now)
        if packets is None:
            return []
        if not self.desire.lost():
            bloom = self.bloom.poll(physical, now)
            if bloom is None:
                return packets
            packets.extend(bloom)
        if self.desire.lost():
            return packets + self.desire.depart(now)
        packets.extend(self.poll_flowers(physical, now))
        if not self.arrived or self.trial.pending():
            packets.extend(self.coins.sync_player())
        if self.needs_retreat():
            return packets + self.retreat(physical, now)
        if not self.arrived:
            return packets
        if self.trial.pending():
            packets.extend(self.trial.poll(physical, now))
        else:
            if not self.coins.closed():
                packets.extend(self.coins.poll(physical, now, gate=self.at_coin_gate()))
                if self.desire.lost():
                    return packets + self.desire.depart(now)
            if self.coins.closed():
                if self.coins.second:
                    if self.coins.finished():
                        packets.extend(self.star.sync_buffs())
                    elif CHECKING not in self.star.buffs:
                        packets.extend(self.r._interrupt_boss_stage(self.boss, now))
                        packets.extend(self.check_buffs())
                elif self.star.saved['phase'] == 'retreat':
                    packets.extend(self.star_retreat(physical, now))
                else:
                    packets.extend(self.star.poll(physical, now))
            packets.extend(self.coins.sync_player())
            packets.extend(self.coins.sync_rage())
        return packets

    def open_stage(self, job, position):
        return None, []

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None

    def cleanup(self):
        for ticket, _ in self.queries.values():
            self.r.terrain.cancel_height(ticket)
        self.queries.clear()
        packets = self.clear_offer() + self.sync_carry(False) + self.visuals.clear()
        packets.extend(self.bloom.cleanup())
        packets.extend(self.desire.sync_layers(self.boss['actor'], 0))
        packets.extend(self.trial.cleanup() + self.star.cleanup() + self.coins.cleanup())
        self.finish_at = None
        packets.extend(build_npc_leave(f.actor) for f in (self.flowers or {}).values())
        self.flowers = None
        self.late_flowers = False
        return packets
