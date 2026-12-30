"""东越《荷塘寻人》，原事件16013。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


INTRO, ELITES = range(2)
OBSERVE = ELITES + (1 << 8) - 1
SCENE_CHANGE, COMFORT, DONE = range(OBSERVE+1,OBSERVE+4)
POND = dict(shape='AREA_SHAPE_CIRCLE',x=109529,y=325314,radius=1000)
BANK = dict(shape='AREA_SHAPE_CIRCLE',x=110551,y=321072,radius=700)
LINES = {
    INTRO: ((1.8,1659,0),(3,3841,0),(4.112,3473,2298),(4.4,3926,0),
            (5.832,2304,2299),(7.257,3479,2298),(6.408,3511,2299),(2,3519,0),(3.3,3525,0)),
    OBSERVE: ((1.695,3562,2299),(3.901,2311,2298),(5.942,3576,2299),(3.573,3609,2300)),
    SCENE_CHANGE: ((0,3935,0),(0,3613,0),(2.094,2334,2298),(3.3,3866,0),(2.635,3619,2300),
                   (4.134,2352,2299),(3.229,3627,2300),(10.473,2364,2299),
                   (.788,3945,2299),(1.73,3869,2300),(1.602,3874,2298)),
    COMFORT: ((0,1491,0),(2.834,2374,2915),(8.279,3676,2914),(3.1,2389,0),
              (7.533,2419,2914),(5.915,2409,2914),(6,3688,0),(4.602,3694,2914),
              (8.14,3718,2914),(6.743,3710,2914),(2.134,2393,2915),(5.756,3726,2914),
              (4.031,2403,2915),(4.431,3732,2914),(4,3738,0),(2,3748,0),
              (8.994,2415,2915),(2.902,3754,2915),(5.7,3760,0),(5.979,3766,2915),
              (5,3772,0),(5.559,3778,2915),(1.5,1349,0)),
}


class LotusPond(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SHARED_STAGES

        stage = SHARED_STAGES[str(spec.quest)]
        self.elites = battle_rows(stage['combat_points'])
        for row in self.elites:
            row['heading'] = radians(stage['enemy_directions'][str(row['boss_id'])])
        self.marks = {row['boss_id']:1<<i for i,row in enumerate(self.elites)}
        self.wave = SceneWave(dungeon,0)
        self.tracks = {
            OBSERVE: SceneTracks(dungeon,{k:stage['tracks'][k] for k in ('2298','2299','2300')}),
            COMFORT: SceneTracks(dungeon,{k:stage['tracks'][k] for k in ('2914','2915')}),
        }
        points = dungeon.c.npcs.points
        for slot in ('2298','2299'):
            points[slot]['story_steps'] = range(INTRO,COMFORT)
        points['2300']['story_steps'] = (OBSERVE,SCENE_CHANGE)
        for slot in ('2914','2915'):
            points[slot]['story_steps'] = (COMFORT,DONE)
        if self.step == SCENE_CHANGE:
            for slot,route in self.tracks[OBSERVE].routes.items():
                x,y,_,layer,*_ = route[-1]
                points[slot].update(x=x,y=y,layer=layer)
        self.started = None
        self.panel = None

    def start(self):
        packets = self.sync_panel()
        if self.step == INTRO:
            packets.append(self.cue(54))
        return packets

    def sync_panel(self):
        section = 1+sum(self.step>=phase for phase in (OBSERVE,SCENE_CHANGE,COMFORT))
        defeats = max(0,min(self.step,OBSERVE)-ELITES).bit_count()
        fighting = ELITES<=self.step<OBSERVE
        current = section,defeats,fighting
        if self.panel == current:
            return []
        counts = [defeats]+[0]*31
        packets = self._panel_packets(section,self.panel[0] if self.panel else None,counts)
        if fighting != (self.panel[2] if self.panel else False):
            packets.append(self.d._camp(self.elites if fighting else ()))
        self.panel = current
        return packets

    def defeated(self,row,slot):
        step = row['bits']
        if row['quest']!=self.spec.quest or not ELITES<=step<OBSERVE:
            raise ValueError('荷塘寻人的精锐与当前进度不符')
        mark = self.marks[slot]
        if (step-ELITES)&mark:
            raise ValueError('荷塘精锐已击败')
        row['bits'] += mark

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        step = self.step
        if step == DONE:
            return d.c.instances._leave(f'lotus-pond:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        if ELITES<=step<OBSERVE:
            if not d.dungeon_units and (sample:=d._sample()):
                rows = [row for row in self.elites if not (step-ELITES)&self.marks[row['boss_id']]]
                born = self.wave.spawn(rows,sample[1][2])
                if born and step==ELITES:
                    first = next(iter(d.dungeon_units))
                    born.append(self.cue(3912,first))
                packets.extend(born)
            for actor,node in d.dungeon_units.items():
                if node['visible'] and node['hp'][0]<=0:
                    packets.append(build_npc_leave(actor))
                    node['visible'] = False
            return packets

        packets.extend(build_npc_leave(actor) for actor,node in d.dungeon_units.items() if node['visible'])
        d.dungeon_units.clear()
        if self.lines or self.next_line:
            if step in self.tracks:
                packets.extend(self.tracks[step].poll(d.clock()-self.started))
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            self.started = None
            return [*packets,*self.sync_panel()]
        area = {INTRO:POND,COMFORT:BANK}.get(step)
        if area:
            sample = d._sample()
            if not sample or sample[0][3]!=0 or not contains_row(area,sample[0][:3]):
                return packets
        world = d.c.npcs
        lines = LINES[step]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values())<=world.visible:
            return packets
        self.started = d.clock()
        return [*packets,*self.dialogue([(seconds,[self.cue(cue,actors.get(slot,0))])
                                        for seconds,cue,slot in lines])]

    def leave(self):
        packets = [self.cue(36)]
        if ELITES<=self.step<OBSERVE:
            packets.append(self.d._camp(()))
        return packets
