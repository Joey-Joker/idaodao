"""天火岛炮位、补给及收回火炮。"""
from dataclasses import dataclass
from math import dist, radians

from family_league_archers import catalog
from family_league_cannon_hit import FIRE, cast as fire_cannon
from family_league import EVENT, ROUND_WINDOWS, pvp_identity
from fashion_skill_protocol import build_skill_change
from intro_protocol import build_generic_event
from native_buff_protocol import build_buff_add, build_buff_remove
from native_purchase_store import PurchaseError
from native_skill_target_point import decode as decode_target_point
from npc_terrain import HEIGHT_QUERY_SECONDS
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from skill_protocol import build_cast_visual_probe
from skill_support import build_cast_failure


PICKUP, FORM, UNFORM, DROP = 903068, 903069, 903102, 903128
SUPPORT = 903126
COMMANDS = frozenset((PICKUP, FORM, FIRE, UNFORM, DROP))
CARRY_BUFF, FORM_BUFF = 20930, 20928
BUFF_INSTANCE = 0x43410000
MARKERS = (20953, 20950, 20951)
SUPPLY_SECONDS = 300
PICKUP_SECONDS, PICKUP_COOLDOWN = 3, 5
PICKUP_REACH = 500
MAX_INPUT_HISTORY = 256


@dataclass(frozen=True)
class Point:
    id: int
    template: int
    slot: int
    side: int
    x: int
    y: int
    z: int

    @property
    def position(self):
        return self.x, self.y, self.z


# ResRespawnPointCfg, Cache/otherbin.sfc 108324767; panel slots 103–120.
POINTS = {182+i: Point(182+i, 20171101+i, 103+i, side, x, y, z)
          for i, (side, x, y, z) in enumerate((
    (2, 124268, 119839, 27170), (2, 121544, 118808, 27176), (2, 118548, 121451, 27174),
    (2, 119071, 124523, 27175), (2, 120107, 119980, 27176),
    (1, 79275, 84166, 27169), (1, 82813, 85656, 27174), (1, 84732, 84569, 27156),
    (1, 86087, 83041, 27169), (1, 84686, 79609, 27170),
    (0, 112779, 100398, 25888), (0, 117690, 100537, 27060), (0, 100645, 112494, 26223),
    (0, 100708, 114767, 26889), (0, 90419, 104396, 27131), (0, 87328, 104074, 27921),
    (0, 104388, 90606, 26358), (0, 103948, 86518, 27435),
))}


class Supply:
    def __init__(self, starts, closes):
        self.starts, self.closes = starts, closes
        self.batch = -1
        self.serial = 0
        self.placed = {}

    def place(self, point):
        self.serial += 1
        self.placed[point.id] = self.serial

    def advance(self, now):
        batch = int(now - self.starts) // SUPPLY_SECONDS
        if batch <= self.batch:
            return
        self.batch = batch
        # The client gives the base interval. Initial base and neutral drops
        # use the start and the first five-minute tick in the local match.
        for point in POINTS.values():
            if (point.side or batch > 0) and point.id not in self.placed:
                self.place(point)

    def restore(self, point):
        if point.side:
            for candidate in (point, *POINTS.values()):
                if candidate.side == point.side and candidate.id not in self.placed:
                    self.place(candidate)
                    break


_supplies = {}


def supply(social, context, now):
    with social.lock:
        rounds = _supplies.setdefault(social.root, {})
        for instance in [key for key, row in rounds.items() if row.closes <= now]:
            del rounds[instance]
        instance = context['id']
        if instance not in rounds:
            _, _, starts, _, closes = ROUND_WINDOWS[context['league_match'].get('round', 1) - 1]
            rounds[instance] = Supply(context['created'] + starts, context['created'] + closes)
        stock = rounds[instance]
        stock.advance(now)
        return stock


def panel_rows(points):
    return [(p.slot, (p.x, p.y, int(p.id in points), *(0,)*7))
            for p in POINTS.values()]


def supply_notices(stock, previous, side):
    if stock.batch == previous:
        return []
    notices = [(690746, 690773)[side - 1]]
    if stock.batch > 0:
        notices.append((690545, 690649)[side - 1])
    return [build_generic_event(1, EVENT, notice) for notice in notices]


class CannonCrew:
    height_keys = frozenset(str(point) for point in POINTS)

    def __init__(self, world):
        self.world = world
        self.visible = {}
        self.carried = None
        self.pending = None
        self.formed = False
        self.unform = None
        self.shot = None
        self.ready = {}
        self.seen = {}

    def release(self):
        self.pending = None
        if self.carried is None:
            return []

        stock, point, serial = self.carried
        packets = self._unform() if self.formed else []
        self.carried = None
        world = self.world
        with world.c.social.lock:
            stock.restore(point)
        return [*packets, build_skill_change(FORM, forget=True, source_type=1),
                build_skill_change(DROP, forget=True, source_type=1),
                build_buff_remove(world.mall.actor, CARRY_BUFF, BUFF_INSTANCE+4*serial)]

    def _unform(self):
        self.formed = False
        self.shot = self.unform = None
        serial = self.carried[2]
        return [build_skill_change(FIRE, forget=True, source_type=1),
                build_skill_change(UNFORM, forget=True, source_type=1),
                build_buff_remove(self.world.mall.actor, FORM_BUFF, BUFF_INSTANCE+4*serial+1)]

    def close(self):
        packets = [*self.release(), *(build_npc_leave(actor) for actor in sorted(self.visible))]
        self.visible.clear()
        return packets

    def _near(self, sample, point):
        if sample is None or sample['position'][3] != 0:
            return False
        x, y, z = sample['physical_position']
        ground = self.world.heights[str(point.id)]['physical_z']
        return dist((x, y), point.position[:2]) <= PICKUP_REACH and abs(z-ground) <= 500

    def _poll_fire(self, sample, now):
        world = self.world
        ticket, point, flow, deadline = self.shot
        answer = world.terrain.take(ticket)
        if answer is None and now < deadline:
            return []
        self.shot = None
        fail = [build_cast_failure(FIRE, flow)]
        if sample is None or answer is None:
            return fail
        row, = answer['points']
        if not row['ok'] or point['terrain_layer'] != sample['position'][3]:
            return fail
        landing = point['x'], point['y'], row['physical_z'], point['terrain_layer']
        moves = catalog()
        move = moves['nodes'][str(FIRE)]
        if dist(sample['physical_position'], landing[:3]) > move['selection']['distanceMax']:
            return fail
        try:
            packets = fire_cannon(world, flow, sample, landing, move, moves)
        except (OSError, PurchaseError) as error:
            world.emit('family_league_cannon_save_failed', actor=world.mall.actor, reason=str(error))
            return fail
        if packets is None:
            return fail
        self.ready[FIRE] = now + move['cooldown']['length_ms'] / 1000
        return packets

    def poll(self, sample, now):
        world = self.world
        side = pvp_identity(world)
        if side is None:
            return self.close(), []
        stock = supply(world.c.social, world.store.state.travel['instance'], world.store.wall_clock())
        packets = self.release() if not world.store.state.powers[0][0] else []
        if self.unform is not None and now >= self.unform[1]:
            packets.append(build_cast_visual_probe(UNFORM, world.mall.actor, self.unform[0], routine=0x101))
            packets.extend(self._unform())
        if self.shot is not None:
            packets.extend(self._poll_fire(sample, now))
        if self.pending is not None:
            actor, point, serial, flow, origin, due = self.pending
            close = self._near(sample, point) and dist(sample['physical_position'], origin) <= 150
            available = stock.placed.get(point.id) == serial
            if not available or not close:
                self.pending = None
                packets.append(build_cast_failure(PICKUP, flow))
            elif now >= due:
                if pvp_identity(world, verify_result=True) != side:
                    return [*packets, build_cast_failure(PICKUP, flow), *self.close()], []
                self.pending = None
                del stock.placed[point.id]
                self.carried = stock, point, serial
                self.ready[PICKUP] = now + PICKUP_COOLDOWN
                packets.extend((build_cast_visual_probe(PICKUP, world.mall.actor, flow, routine=0x101, target=actor),
                                build_buff_add(world.mall.actor, CARRY_BUFF, world.mall.actor, BUFF_INSTANCE+4*serial, 0,
                                               run_forever=True),
                                build_skill_change(FORM, forget=False, source_type=1),
                                build_skill_change(DROP, forget=False, source_type=1)))
                world.emit('family_league_cannon_collected', actor=world.mall.actor, point=point.id, instance=side.instance)
        if sample is None:
            return packets, []
        pos = sample['physical_position']
        from native_world_mob_runtime import VIEW_RADIUS

        nearby = [(POINTS[point_id], serial) for point_id, serial in stock.placed.items()
                  if sample['position'][3] == 0 and dist(POINTS[point_id].position[:2], pos[:2]) <= VIEW_RADIUS]
        wanted = {world._actor_id(point.id, serial): (point, serial) for point, serial in nearby
                  if str(point.id) in world.heights}
        packets.extend(build_npc_leave(actor) for actor in sorted(self.visible.keys() - wanted.keys()))
        for actor in sorted(wanted.keys() - self.visible.keys()):
            point, serial = wanted[actor]
            npc = NpcSpawn(actor, point.template, point.x, point.y, world.heights[str(point.id)]['wire_z'], name='火炮',
                           direction=radians(270), level=90, instance_id=point.id, hp=(1, 1), camp=9, nature=2)
            packets.extend((build_npc_spawn(npc),
                            build_buff_add(actor, 20927, actor, BUFF_INSTANCE+4*serial+2, 0, statuses=((25, 1),),
                                           run_forever=True),
                            build_buff_add(actor, MARKERS[point.side], actor, BUFF_INSTANCE+4*serial+3, 0, run_forever=True)))
        self.visible = wanted
        missing = [dict(key=str(point.id), x=point.x, y=point.y, layer=0) for point, _ in nearby
                   if str(point.id) not in world.heights]
        return packets, missing

    def request(self, req):
        from world_mob_combat import WorldCombatRejected, request_target

        world = self.world
        skill, flow = req['spell_id'], req['request_flow']
        key = skill, req['sequence_id'], flow
        fail = [build_cast_failure(skill, flow)]
        with world.c.social.lock:
            side = pvp_identity(world, verify_result=True)
            if side is None or not world.store.state.powers[0][0]:
                return fail
            if key in self.seen:
                return []
            now = world.clock()
            if now < self.ready.get(skill, 0) or skill == SUPPORT:
                return fail
            if skill != PICKUP:
                packets = self._carried_request(req, now)
                if packets is None:
                    return fail
                self._remember(key)
                return packets
            if self.pending is not None or self.carried is not None:
                return fail
            try:
                actor = request_target(req)
            except WorldCombatRejected:
                return fail
            if actor not in self.visible:
                return fail
            point, serial = self.visible[actor]
            sample = world._sample()
            stock = supply(world.c.social, world.store.state.travel['instance'], world.store.wall_clock())
            if (point.side not in (0, side.side) or stock.placed.get(point.id) != serial
                    or not self._near(sample, point)):
                return fail
            self._remember(key)
            self.pending = actor, point, serial, flow, tuple(sample['physical_position']), world.clock()+PICKUP_SECONDS
            return [build_cast_visual_probe(PICKUP, world.mall.actor, flow, routine=0x21, target=actor)]

    def _remember(self, key):
        self.seen[key] = None
        if len(self.seen) > MAX_INPUT_HISTORY:
            del self.seen[next(iter(self.seen))]

    def _carried_request(self, req, now):
        world = self.world
        actor = world.mall.actor
        skill, flow = req['spell_id'], req['request_flow']
        if self.carried is None:
            return None
        if skill == DROP:
            self.ready[DROP] = now + 3
            return [build_cast_visual_probe(DROP, actor, flow, routine=0x101), *self.release()]
        if skill == FORM and not self.formed:
            self.ready[FORM] = now + 15
            self.formed = True
            serial = self.carried[2]
            return [build_cast_visual_probe(FORM, actor, flow, routine=0x101),
                    build_buff_add(actor, FORM_BUFF, actor, BUFF_INSTANCE+4*serial+1, 0, statuses=((54, 1),),
                                   run_forever=True),
                    build_skill_change(FIRE, forget=False, source_type=1),
                    build_skill_change(UNFORM, forget=False, source_type=1)]
        if not self.formed or self.unform is not None or self.shot is not None:
            return None
        if skill == UNFORM:
            self.unform = flow, now + 3
            self.ready[UNFORM] = now + 10
            return [build_cast_visual_probe(UNFORM, actor, flow, routine=0x21)]
        if skill != FIRE:
            return None
        try:
            point = decode_target_point(req)
        except ValueError:
            return None
        sample = world._sample()
        if (sample is None or sample['position'][3] != point['terrain_layer']
                or dist(sample['physical_position'][:2], (point['x'], point['y'])) >
                catalog()['nodes'][str(FIRE)]['selection']['distanceMax']):
            return None
        probe = dict(key='league-cannon', x=point['x'], y=point['y'], layer=point['terrain_layer'])
        ticket = world.terrain.request(world.scene, actor, world.map_id, [probe], sample['position'][2])
        if ticket is None:
            return None
        self.shot = ticket, point, flow, now + HEIGHT_QUERY_SECONDS
        return []
