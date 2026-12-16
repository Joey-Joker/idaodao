"""领地战守卫的离线攻击及支援。"""
import copy
from math import dist
import random

from family_league_archers import BASIC, catalog
from family_manor_battle import pvp_identity
from family_manor_guards import definitions, rules
from family_xiaoye import OFFLINE_BASIC_ATTACK
from native_dungeon_packets import build_unit_powers
from native_purchase_store import PurchaseError, transaction_lock


HEAL_SECONDS = 5
HEAL_DIVISOR = 20
DEFENCE_FACTOR = .90


class GuardCombat:
    def __init__(self, world):
        self.world = world
        self.attack_ready = {}
        self.heal_ready = 0
        self.flow = 0
        self.rng = random.Random()

    def nearby(self, position, kind):
        world = self.world
        template = definitions()[kind]['attributes']['dwNpcID']
        limit = rules()['templates'][str(template)]['alert']
        candidates = []
        for key, point in world.points.items():
            if point['definition_key'] != kind or position[3] != point['layer']:
                continue
            origin = point['x'], point['y'], point['z']
            distance = dist(position[:3], origin)
            if distance <= limit and world.manor_guard_totals.get(key, (0, 0))[0] < definitions()[kind]['hp']:
                candidates.append((distance, key))
        return [key for _, key in sorted(candidates)]

    def defending(self, side, position):
        world = self.world
        return (not side.raid and side == world.manor_guard_side and side.side == 2 and world.active()
                and bool(world._manor_guard_snapshot(side)) and bool(self.nearby(position, '2')))

    def poll(self, sample, now):
        from native_family_npc_combat import strike

        world = self.world
        side = pvp_identity(world)
        hp, maximum = world.store.state.powers[0]
        if side != world.manor_guard_side or not world.manor_guards_active or not hp:
            return []
        position = (*sample['physical_position'], sample['position'][3])
        if side.side == 2:
            if side.raid or hp == maximum or now < self.heal_ready or not self.nearby(position, '1'):
                return []
            store = world.store
            try:
                with transaction_lock(store):
                    store.assert_current_save()
                    if not world._manor_guard_snapshot(side) or not self.nearby(position, '1'):
                        return []
                    proposed = copy.deepcopy(store.state)
                    hp, maximum = proposed.powers[0]
                    if not 0 < hp < maximum:
                        return []
                    pool = (min(maximum, hp + max(1, maximum//HEAL_DIVISOR)), maximum)
                    proposed.powers[0] = pool
                    store._commit(proposed)
            except (OSError, PurchaseError) as error:
                world.emit('family_manor_guard_heal_save_failed', actor=world.mall.actor, reason=str(error))
                return []
            self.heal_ready = now+HEAL_SECONDS
            world.mall._restore()
            world.emit('family_manor_guard_healed', actor=world.mall.actor, amount=pool[0]-hp)
            return [build_unit_powers(world.mall.actor, hp=pool)]

        if side.raid:
            points = (world.manor_raid_guard_point,) if world.manor_raid_guard_point in world.entries else ()
            skill, attacks = OFFLINE_BASIC_ATTACK, None
        else:
            points = self.nearby(position, '0')
            skill, attacks = BASIC, catalog()
        for point in points:
            entry = world.entries[point]
            actor = entry['actor']
            if actor not in world.visible or now < self.attack_ready.get(actor, 0):
                continue

            def still_active():
                return (bool(world._manor_guard_snapshot(side))
                        and world.manor_guard_totals.get(point, (0, 0))[0] < entry['hp'][1])

            rng = copy.deepcopy(self.rng)
            result = strike(world, sample, actor, skill, now, self.flow+1, rng, event='family_manor',
                            encounter=side.instance, confirm=still_active, catalog_data=attacks,
                            routine=0x101, manor_side=side)
            if result is None:
                continue
            packets, ready, _ = result
            self.attack_ready[actor] = ready
            if packets:
                self.flow += 1
                self.rng = rng
            return packets
        return []
