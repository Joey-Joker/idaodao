"""天火岛护卫弓箭手的原招式及本地出招调度。"""
import copy
from dataclasses import dataclass
from functools import cache
import json
from math import atan2, dist
from pathlib import Path
import random

from family_league import pvp_identity
from family_league_towers import TARGETS
from native_story_quick_buffs import story_stealth_active
from skill_protocol import build_cast_visual_probe


BASIC, AIM, IMPACT = 903050, 903135, 903136
GUARDS = frozenset(point for point, target in TARGETS.items() if target.kind == 'guard')
ALERT_RANGE = 600
SPECIAL_DISTANCE = 1000


@cache
def catalog():
    return json.loads((Path(__file__).parent / 'static/social/family_league_attacks.json').read_bytes())


@dataclass(frozen=True)
class Windup:
    actor: int
    landing: tuple
    direction: float
    due: float


class GuardAttacks:
    def __init__(self, world):
        self.world = world
        self.engaged = set()
        self.ready = {}
        self.special_ready = {}
        self.pending = None
        self.flow = 0
        self.rng = random.Random()

    def poll(self, sample, now):
        from native_family_npc_combat import blocks_public_windup

        world = self.world
        side = pvp_identity(world)
        if side is None or not world.store.state.powers[0][0] or story_stealth_active(world.store):
            if self.pending is not None:
                self.flow += 1
            self.pending = None
            self.engaged.clear()
            return []
        position = (*sample['physical_position'], sample['position'][3])
        moves = catalog()['nodes']
        basic = moves[str(BASIC)]['selection']
        impact = moves[str(IMPACT)]['selection']
        visible = {}
        entry = world.c.active[0].entry_skills
        for point in GUARDS:
            guard = world.entries[point]
            actor = guard['actor']
            if TARGETS[point].side == side.side or not guard['alive'] or actor not in world.visible:
                continue
            origin = world.state['mobs'][actor]['physical_position']
            distance = dist(position[:3], origin[:3])
            if (position[3] == origin[3] and distance <= basic['distanceMax']
                    and abs(position[2]-origin[2]) <= basic['height']):
                visible[actor] = distance, origin
        self.engaged.intersection_update(visible)
        dealt = world.store.state.social['league_towers'].get(str(side.instance), {})
        for actor, (distance, _) in visible.items():
            point = world.state['mobs'][actor]['point_id']
            if distance <= ALERT_RANGE or point in dealt:
                self.engaged.add(actor)
        flow = (self.flow+1) & 65535
        pending = self.pending
        if pending is not None:
            if pending.actor not in self.engaged or blocks_public_windup(entry, world.state['mobs'][pending.actor], now):
                self.pending = None
                self.flow += 1
                return []
            if now < pending.due:
                return []
            landing = pending.landing
            if dist(position[:2], landing[:2]) > impact['range'] or abs(position[2]-landing[2]) > impact['height']:
                self.pending = None
                self.flow += 1
                world.emit('family_league_guard_missed', actor=world.mall.actor, npc=pending.actor, spell=IMPACT)
                return [build_cast_visual_probe(IMPACT, pending.actor, flow, routine=0x101,
                                                caster_direction=pending.direction)]
            packets = self._strike(sample, now, side, pending.actor, IMPACT, pending.direction)
            if packets:
                self.pending = None
            return packets

        for actor in sorted(self.engaged, key=lambda rid: (visible[rid][0], rid)):
            if now < self.ready.get(actor, 0) or blocks_public_windup(entry, world.state['mobs'][actor], now):
                continue
            distance, origin = visible[actor]
            direction = atan2(position[1]-origin[1], position[0]-origin[0])
            if (distance <= SPECIAL_DISTANCE and abs(position[2]-origin[2]) <= impact['height']
                    and now >= self.special_ready.get(actor, 0)):
                if pvp_identity(world, verify_result=True) != side:
                    return []
                aim = moves[str(AIM)]
                self.pending = Windup(actor, position, direction, now+moves[str(IMPACT)]['cast_ms']/1000)
                self.special_ready[actor] = now+aim['cooldown']['length_ms']/1000
                self.ready[actor] = now+aim['gcd_ms']/1000
                return [build_cast_visual_probe(AIM, actor, flow, routine=0x101,
                                                caster_direction=direction, target=world.mall.actor),
                        build_cast_visual_probe(IMPACT, actor, flow, routine=0x21,
                                                caster_direction=direction, target=world.mall.actor)]
            packets = self._strike(sample, now, side, actor, BASIC, direction)
            if packets:
                move = moves[str(BASIC)]
                self.ready[actor] = now+max(move['gcd_ms'], move['cooldown']['length_ms'])/1000
            return packets
        return []

    def _strike(self, sample, now, side, actor, skill, direction):
        from native_family_npc_combat import strike

        world = self.world
        rng = copy.deepcopy(self.rng)
        result = strike(world, sample, actor, skill, now, self.flow+1, rng, event='family_league',
                        encounter=side.instance, confirm=lambda: pvp_identity(world, verify_result=True) == side,
                        catalog_data=catalog(), direction=direction, routine=0x101, league_side=side)
        if result is None:
            return []
        packets, _, _ = result
        if packets:
            self.flow += 1
            self.rng = rng
        return packets
