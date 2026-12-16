"""少林《隐龙真身》，原事件18523。"""
from copy import deepcopy
from uuid import uuid4

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_chaolu_peak import flight
from story_dialogue import WaveDialogue


SEND, BODHI, LEDGE, QUESTION, DUEL, DESCEND, RESCUE, TALK, SECRET, WAKE, DONE = range(11)
REVEAL = 2013042006


def reveal(inst, request):
    npc = request['npc']
    state = inst.mall.store.state
    context = inst.context
    row = state.story_opening
    if (not inst.gameplay or not context or (context['map_id'],context['plane_id'],context['phase'])!=(13823,517223,'active')
            or row['quest'] != 25408 or row['bits'] != SECRET or request['params']
            or state.travel['pending'] or state.powers[0][0] <= 0 or inst.npcs.talking != npc):
        return [build_npc_function_response(npc,REVEAL,error=-1)]
    point = inst.npcs.interaction_point(npc)
    if not point or (point['instance_id'], point['template_id']) != (4,20130420):
        return [build_npc_function_response(npc,REVEAL,error=-1)]
    updated = deepcopy(state)
    updated.story_opening['bits'] = WAKE
    inst.mall.store._commit(updated)
    inst.npcs.talking = None
    return [build_npc_function_response(npc,REVEAL,error=0), build_npc_leave_talk(npc)]

LINES = {
    SEND: ((1, 651589, 0), (2.5, 651592, 0), (2, 651612, 2), (3, 651615, 3)),
    BODHI: ((10, 651618, 2), (10, 651621, 3), (20, 651624, 2), (3, 657471, 0), (1, 657481, 0)),
    LEDGE: ((3, 651627, 3), (16, 657461, 2), (3, 657463, 3), (7, 657474, 2),
            (2, 657711, 0), (6, 657484, 0), (.5, 657481, 0)),
    QUESTION: ((9, 657498, 0), (6, 657500, 3), (5, 657506, 0), (4, 657509, 3)),
    RESCUE: ((2, 657705, 4), (9, 657681, 0), (6, 657622, 4), (6, 657625, 0), (9, 657628, 4)),
    TALK: ((15, 657631, 0), (4, 657637, 4), (6, 657640, 0), (6, 657643, 4),
           (5, 657646, 0), (4, 657649, 4), (6, 657654, 0), (4, 657657, 4)),
    WAKE: ((4, 657590, 5), (5, 657593, 4), (2, 657596, 5), (31, 657599, 4), (14, 657602, 5),
           (12, 657605, 4), (12, 657611, 0), (6, 657608, 5), (5, 657614, 0)),
}
MOVES = {
    SEND: {651592: {2: 90008}}, BODHI: {657471: {2: 90003, 3: 90004}},
    LEDGE: {657711: {2: 90005}}, QUESTION: {657500: {3: 90006}},
    RESCUE: {657705: {4: 90002}}, WAKE: {657590: {5: 90007}},
}


class HiddenDragon(WaveDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec, (DUEL,))
        points = dungeon.c.npcs.points
        points['2']['story_before_progress'] = QUESTION
        points['3']['story_before_progress'] = DUEL
        points['4']['story_min_progress'] = RESCUE
        points['5']['story_min_progress'] = RESCUE
        self.air_leg = None
        moved = ((2,90008,BODHI), (2,90003,LEDGE), (3,90004,LEDGE), (4,90002,TALK))
        for slot, path, after in moved:
            if self.step >= after:
                x, y, z, layer, *_ = self.stage['tracks'][str(path)][-1]
                points[str(slot)].update(x=x, y=y, layer=layer, position=dict(x=x,y=y,z=z))

    def panel_packets(self):
        counts = [0] * 32
        steps = (BODHI, LEDGE, QUESTION, DUEL, DESCEND, TALK, SECRET, WAKE, DONE)
        for slot, step in zip((2,3,4,5,6,8,9,10,11), steps, strict=True):
            counts[slot-1] = int(self.step >= step)
        section = min(1+sum(self.step >= step for step in steps), 9)
        return self.sync_wave_panel(section, counts)

    def start(self):
        weather = 657719 if self.step >= DESCEND else 651435
        return [*self.panel_packets(), self.cue(657733), self.cue(651430), self.cue(weather)]

    def descend(self):
        d = self.d
        point = self.stage['valley_landing']
        landing = d.context['location']
        if (landing['x'], landing['y']) == (point['x'], point['y']):
            self.advance()
            return self.panel_packets()
        instances = d.c.instances
        target = dict(landing, x=point['x'], y=point['y'], z=0, layer=0)
        token, context = instances._reservation(self.spec.plane,target,uuid4().bytes)
        context['origin'] = dict(d.context['origin'])
        packets = [self.cue(657736), self.cue(657481), self.cue(648909), *instances._leave_designer()]
        return d.c.travel.change_instance(target, context, token, packets, replace_instance=True)

    def play_due(self):
        packets = super().play_due()
        if packets is None or self.step != LEDGE or 2 not in self.walks:
            return packets
        track, _ = self.walks[2]
        leg = track.legs.get('2')
        route = track.routes['2']
        if leg and leg[1] and leg != self.air_leg and leg[0] < len(route)-1:
            a, b = route[leg[0]:leg[0]+2]
            if b[6]:
                world = self.d.c.npcs
                packets.append(flight(world.points['2']['actor'],(a[:4],b[:4]),world.height_details['2']['z_factor']))
            self.air_leg = leg
        return packets

    def poll(self, combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step == DONE:
            return d.c.instances._leave(f'hidden-dragon:{d.instance}'.encode())
        packets = [*self.panel_packets(), *combat()]
        if d.store.state.powers[0][0] <= 0:
            return packets
        phase = self.active_wave(self.step)
        packets.extend(self.combat_packets(phase))
        if phase is not None or self.step == SECRET:
            return packets
        if self.step == DESCEND:
            return [*packets, *self.descend()]
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets, *due]
            self.advance()
            return [*packets, *self.panel_packets()]
        if self.step in (SEND, LEDGE, RESCUE):
            area = self.stage[{SEND:'delivery', LEDGE:'pavilion', RESCUE:'valley'}[self.step]]
            sample = d._sample()
            if not sample or sample[0][3] != area['layer'] or not contains_row(area, sample[0][:3]):
                return packets
        if self.step == QUESTION:
            world = d.c.npcs
            actor = world.points['3']['actor']
            if world.talking != actor or not world.interaction_point(actor):
                return packets
        return [*packets, *self.begin_lines(LINES[self.step], MOVES.get(self.step,{}))]

    def leave(self):
        return [self.cue(657481), self.cue(648909), self.d._camp(())]
