"""天火岛两次无双之影的刷新、招式及破甲。"""
import copy
from dataclasses import dataclass, replace
from functools import cache
import json
from math import atan2, dist
from pathlib import Path
import random

from family_league import ROUND_WINDOWS, pvp_identity
from native_buff_protocol import build_buff_add, build_buff_remove
from native_story_quick_buffs import story_stealth_active
from skill_protocol import build_cast_visual_probe


SAVE_VERSION = 153
WAVES = {'336': 600, '335': 900}
LIFETIME = 290
WITHDRAWAL_BUFF = 20963
VICTORY_BUFF = 20960
SPAWN_NOTICE = 701171
ACTIVE_NOTICE = 700862
SWEEP, STRIKE, PREPARE, STORM = 99812, 99813, 99593, 99590
ARMOR_BREAK = 20961
ARMOR_BREAK_CAP = 100
ATTACK_DISTANCE = 1000
STORM_PAUSE = 8


def opened_at(week, round_no, point):
    return week + ROUND_WINDOWS[round_no - 1][2] + WAVES[point]


def active_points(week, round_no, now):
    return frozenset(point for point in WAVES
                     if 0 <= now - opened_at(week, round_no, point) < LIFETIME)


def arrival_notices(week, round_no, now, previous, damage):
    for point in active_points(week, round_no, now):
        opens = opened_at(week, round_no, point)
        if (previous is None or previous < opens) and not damage.get(point, (0, 0, 0))[2]:
            yield SPAWN_NOTICE if now == opens else ACTIVE_NOTICE


@cache
def catalog():
    return json.loads((Path(__file__).parent / 'static/social/family_league_shade_attacks.json').read_bytes())


@dataclass(frozen=True)
class Windup:
    stage: str
    direction: float
    due: float


class UnmatchedAttacks:
    def __init__(self, world):
        self.world = world
        self.flow = 0
        self.ready = 0.
        self.special_ready = 0.
        self.last = None
        self.pending = None
        self.current = None
        self.rng = random.Random()
        self.layers = 0
        self.debuff_until = 0.

    def clear_debuff(self):
        if not self.layers:
            return []
        self.layers = 0
        self.debuff_until = 0.
        actor = self.world.state['owner']
        return [build_buff_remove(actor, ARMOR_BREAK, ARMOR_BREAK)]

    def on_hit(self, actor, skill, now):
        node = catalog()['nodes'][str(skill)]
        effect = node.get('on_hit')
        if effect is None:
            return []
        layers = min(ARMOR_BREAK_CAP, (self.layers if now < self.debuff_until else 0) + 1)
        packets = self.clear_debuff()
        self.layers = layers
        duration = effect['lifetime_ms']
        self.debuff_until = now + duration/1000
        owner = self.world.state['owner']
        return [*packets, build_buff_add(owner, ARMOR_BREAK, actor, ARMOR_BREAK, duration, layers=layers)]

    def apply_debuff(self, combatant, now):
        if not self.layers or now >= self.debuff_until:
            return combatant
        stats = combatant.stats
        reduction = 500 * self.layers
        return replace(combatant, stats=replace(stats, external_defense=max(0, stats.external_defense - reduction),
                                                internal_defense=max(0, stats.internal_defense - reduction)))

    def poll(self, sample, now):
        from native_all_dungeon_attacks import inside_npc_shape
        from native_family_npc_combat import blocks_public_windup

        world = self.world
        side = pvp_identity(world)
        active = side is not None and world.store.state.powers[0][0] > 0
        packets = self.clear_debuff() if not active or now >= self.debuff_until else []
        if not active or sample is None or story_stealth_active(world.store):
            self.pending = None
            return packets
        position = (*sample['physical_position'], sample['position'][3])
        entry = world.c.active[0].entry_skills
        targets = [world.state['mobs'][actor] for actor in world.visible
                   if world.state['mobs'][actor]['point_id'] in world.league_shade_points]
        mob = next((m for m in targets if m['alive'] and not blocks_public_windup(entry, m, now)), None)
        if mob is None:
            self.pending = None
            return packets
        actor = mob['actor']
        if actor != self.current:
            self.current, self.pending, self.last = actor, None, None
            self.ready = self.special_ready = 0.
        origin = mob['physical_position']
        direction = atan2(position[1]-origin[1], position[0]-origin[0])
        moves = catalog()['nodes']
        flow = (self.flow+1) & 65535
        pending = self.pending
        if pending is not None:
            if now < pending.due:
                return packets
            if pending.stage == 'prepare':
                self.pending = Windup('pause', direction, now+STORM_PAUSE)
                self.flow += 1
                return [*packets, build_cast_visual_probe(PREPARE, actor, flow, routine=0x101,
                                                         caster_direction=pending.direction)]
            storm = moves[str(STORM)]
            if pending.stage == 'pause':
                self.pending = Windup('cast', direction, now+storm['cast_ms']/1000)
                return [*packets, build_cast_visual_probe(STORM, actor, flow, routine=0x21, caster_direction=direction)]
            if not inside_npc_shape(storm['selection'], origin, position, pending.direction):
                self.pending = None
                self.flow += 1
                self.ready = now+storm['gcd_ms']/1000
                world.emit('family_league_shade_missed', actor=world.mall.actor, npc=actor, spell=STORM)
                return [*packets, build_cast_visual_probe(STORM, actor, flow, routine=0x101,
                                                         caster_direction=pending.direction)]
            attack = self._strike(sample, now, side, actor, STORM, pending.direction)
            if attack:
                self.pending = None
            return [*packets, *attack]
        if origin[3] != position[3] or dist(origin[:3], position[:3]) > ATTACK_DISTANCE or now < self.ready:
            return packets
        if self.last == STRIKE and now >= self.special_ready:
            start = moves[str(PREPARE)]
            self.pending = Windup('prepare', direction, now+start['cast_ms']/1000)
            self.special_ready = now+start['cooldown']['length_ms']/1000
            return [*packets, build_cast_visual_probe(PREPARE, actor, flow, routine=0x21, caster_direction=direction)]
        sweep = moves[str(SWEEP)]['selection']
        skill = (SWEEP if self.last != SWEEP and dist(origin[:3], position[:3]) <= sweep['distanceMax']
                 and inside_npc_shape(sweep, origin, position, direction) else STRIKE)
        return [*packets, *self._strike(sample, now, side, actor, skill, direction)]

    def _strike(self, sample, now, side, actor, skill, direction):
        from native_family_npc_combat import strike

        world = self.world
        rng = copy.deepcopy(self.rng)
        data = catalog()
        point = world.state['mobs'][actor]['point_id']

        def still_active():
            return (pvp_identity(world, verify_result=True) == side
                    and point in active_points(side.week, side.round_no, int(world.store.wall_clock())))

        result = strike(world, sample, actor, skill, now, self.flow+1, rng, event='family_league_shade',
                        encounter=side.instance, confirm=still_active,
                        catalog_data=data, direction=direction, routine=0x101, league_side=side)
        if result is None or not result[0]:
            return []
        packets, ready, _ = result
        self.last, self.rng, self.flow = skill, rng, self.flow+1
        self.ready = max(ready, now+data['nodes'][str(skill)]['gcd_ms']/1000)
        return packets
