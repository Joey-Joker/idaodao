"""九华《登高远眺》，原事件12108。"""
from math import atan2, dist

from native_air_fact import project
from skill_movement_protocol import MovePoint, build_big_jump_path
from story_dialogue import SceneDialogue


CLIMB, TALK, GLIDE, DONE = range(4)
GUIDE_SLOT = '261'


def flight(actor, route, scale, position=None):
    points = [MovePoint(x, y, round(z / scale), layer) for x, y, z, layer in route]
    if position is not None:
        points[0] = MovePoint(*position)
    start, end = points[0], points[-1]
    heading = atan2(end.y - start.y, end.x - start.x)
    return build_big_jump_path(actor, points, heading, move_type=0, direction_sync=1)


class ChaoluPeak(SceneDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec)
        from story_opening import SHARED_STAGES

        routes = SHARED_STAGES[str(spec.quest)]['dragon_routes']
        self.climb, self.glide, self.guide_route = (routes[k] for k in ('94116', '94117', '94118'))
        self.panel = None
        self.in_flight = False
        if self.step >= TALK:
            self.place_guide()

    def place_guide(self):
        world = self.d.c.npcs
        x, y, z, layer = self.guide_route[-1]
        guide = world.points[GUIDE_SLOT]
        guide.update(x=x, y=y, layer=layer, position=dict(x=x, y=y, z=z))
        if GUIDE_SLOT in world.height_details:
            height = world.height_details[GUIDE_SLOT]
            height.update(physical_z=z, wire_z=round(z / height['z_factor']))
            world.heights[GUIDE_SLOT] = height['wire_z']

    def sync_panel(self):
        step = self.step
        if self.panel == step:
            return []
        previous, self.panel = self.panel, step
        counts = [0] * 32
        counts[11] = int(step == DONE)
        return self._panel_packets(min(step + 1, 3), None if previous is None else min(previous + 1, 3), counts)

    def start(self):
        packets = self.sync_panel()
        if self.step == CLIMB:
            packets.append(self.cue(694))
        return packets

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        packets = self.sync_panel()
        step = self.step
        if step == DONE:
            return [*packets, *d.c.instances._leave(f'chaolu-peak:{d.instance}'.encode())]
        if d.store.state.powers[0][0] <= 0:
            return packets
        world = d.c.npcs
        guide = world.points[GUIDE_SLOT]['actor']
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets, *due]
            self.advance()
            self.next_line = 0
            return [*packets, *self.sync_panel()]
        sample = d.entry_sample(d.scene, d.mall.actor, d.context['map_id'])
        if not sample:
            return packets
        position = sample['physical_position']
        layer = sample['position'][3]
        if step == TALK:
            if guide in world.visible and layer == 0 and dist(position, self.guide_route[-1][:3]) <= 1000:
                lines = [(3.5,[self.cue(1133)]),(4,[self.cue(299,guide)]),(2,[self.cue(316)]),
                         (4,[self.cue(303,guide),self.cue(484)]),(5.4,[self.cue(320)]),
                         (4,[self.cue(490),self.cue(307,guide)]),(3,[self.cue(324)]),
                         (4,[self.cue(311,guide)]),(5.7,[self.cue(328)]),(0.5,[self.cue(475)])]
                packets.extend((self.cue(1160), *self.dialogue(lines)))
            return packets
        route = self.climb if step == CLIMB else self.glide
        scope = d.mall.actor, d.context['map_id'], d.scene, d.instance
        air = project({'scope': scope}, sample).get('original_native_is_air')
        if layer == route[0][3] and dist(position, route[0][:3]) <= 1000:
            if air is False:
                self.in_flight = False
            elif air is True and not self.in_flight and (step == GLIDE or guide in world.visible):
                self.in_flight = True
                scale = sample['z_factor']
                if step == CLIMB:
                    packets.extend((self.cue(703), flight(guide, self.guide_route, scale)))
                else:
                    packets.append(self.cue(937))
                packets.append(flight(d.mall.actor, route, scale, sample['position']))
        if not self.in_flight or air is not False or layer != route[-1][3] or dist(position, route[-1][:3]) > 1000:
            return packets
        if step == CLIMB:
            self.place_guide()
            self.advance()
            self.in_flight = False
            return [*packets, self.cue(1030), *self.sync_panel()]
        self.in_flight = False
        return [*packets, *self.dialogue([(7.2,[self.cue(1152)]),(0.5,[self.cue(911)])])]

    def leave(self):
        return [self.cue(904)]
