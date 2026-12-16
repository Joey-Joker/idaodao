"""铸刀场的原七段面板、毒雾和神鬼夜哭演练。"""
import copy
from math import atan2, radians

from identity_fishing_regions import contains_row
from native_dungeon_packets import build_unit_dead
from native_item_effects import build_power_sync
from npc_protocol import build_npc_leave
from skill_protocol import build_cast_visual_probe
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


INTRO, FIRST = range(2)
ROAD = FIRST+(1<<12)-1
SECOND = ROAD+1
MIST = SECOND+(1<<12)-1
(TRAIL, ARRIVAL, PARLEY, BOSS, THREAT, COVER_MOVE, COVER, WITHDRAWAL,
 RETREAT, TROOP_ARRIVAL, LESSON, DEMO, READY, PRACTICE) = range(MIST+1,MIST+15)
REUNION = PRACTICE+(1<<20)-1
DONE = REUNION+1
ULTIMATE = 19140001
DEMONSTRATION = tuple(map(str,(4,*range(8,19))))
AREAS = {
    TRAIL:dict(shape='AREA_SHAPE_CIRCLE',x=101466,y=92481,radius=800),
    COVER:dict(shape='AREA_SHAPE_RECTANGLE',x=101524,y=91898,half_x=300,half_y=200),
    REUNION:dict(shape='AREA_SHAPE_CIRCLE',x=100658,y=90210,radius=300),
}
LINES = {
    INTRO:((3,74,0),), ROAD:((3,38246,0),), MIST:((0,38284,0),(20,38288,0)),
    PARLEY:((0,80803,0),(3,80864,0),(4,80869,2),(5,80885,3),(11,80889,2),
            (0,81173,2),(3,80918,3),(0,38146,0)),
    THREAT:((0,38584,0),(7,80910,5),(2,80925,0),(3,80931,6)),
    WITHDRAWAL:((0,81048,0),(2,81025,0),(3,81033,0),(8,81036,5)),
    LESSON:((0,81055,0),(6,81058,6),(2,81068,6),(3,81072,0)),
    READY:((3,81082,0),(5,81087,6),(0,81093,0),(5,81104,0)),
    REUNION:((0,81120,0),(3,81125,0),(6,81137,6),(4,81141,0),(5,81144,6),
             (6,81148,6),(6,81152,0),(8,81155,6),(4,81159,0),(3,81162,6),(5,81168,0)),
}


class BladeYard(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS

        stage = SCHOOLS[8]['stages'][str(spec.quest)]
        self.routes = stage['tracks']
        self.waves = {}
        for start,end,points in zip((FIRST,SECOND,BOSS,PRACTICE),(ROAD,MIST,THREAT,REUNION),stage['combat_waves']):
            rows = battle_rows(p[:5] for p in points)
            for row,p in zip(rows,points):
                row['heading'] = radians(p[5])
            self.waves[start] = end,rows
        self.wave = SceneWave(dungeon,radians(90))
        self.active_wave = None
        self.tracks = None
        self.panel = None
        self.cast_slots = {
            ARRIVAL:('2','3'), COVER_MOVE:('6',), RETREAT:('5',), TROOP_ARRIVAL:DEMONSTRATION,
        }
        points = dungeon.c.npcs.points
        points['2']['story_steps'] = (ARRIVAL,PARLEY)
        points['3']['story_steps'] = (ARRIVAL,PARLEY,BOSS)
        points['5']['story_steps'] = range(THREAT,TROOP_ARRIVAL)
        points['6']['story_steps'] = range(THREAT,DONE)
        for slot in DEMONSTRATION:
            points[slot]['story_steps'] = (TROOP_ARRIVAL,LESSON,DEMO)
        if self.step>=PARLEY:
            for slot in ('2','3'):
                self.place(slot)
        if self.step>=COVER:
            self.place('6')
        if self.step>=LESSON:
            for slot in DEMONSTRATION:
                self.place(slot)

    def place(self,slot):
        x,y,_,layer,*_ = self.routes[slot][-1]
        self.d.c.npcs.points[slot].update(x=x,y=y,layer=layer)

    def start(self):
        packets = self.sync_panel()
        if TRAIL<=self.step<=REUNION:
            packets.append(self.cue(81199))
        if PRACTICE<=self.step<REUNION:
            packets.extend(self.practice_packets())
        return packets

    def wave_for(self,step):
        return next((first for first,(end,_) in self.waves.items() if first<=step<end),None)

    def sync_panel(self):
        step = self.step
        section = 1+sum(step>=p for p in (ROAD,MIST,PARLEY,THREAT,LESSON,REUNION))
        counts = [0]*32
        for first,slots in ((FIRST,{20123011:1,20123012:2}),(SECOND,{20123011:3,20123012:4}),
                            (PRACTICE,{20123013:12,20123014:13,20123015:14})):
            end,rows = self.waves[first]
            mask = max(0,min(step,end)-first)
            for i,r in enumerate(rows):
                counts[slots[r['template_id']]-1] += (mask>>i)&1
        for slot,when in ((6,ARRIVAL),(7,THREAT),(9,WITHDRAWAL),(16,DONE)):
            counts[slot-1] = int(step>=when)
        if (section,counts)==self.panel:
            return []
        previous = self.panel[0] if self.panel else None
        packets = self._panel_packets(section,previous,counts)
        first = self.wave_for(step)
        if first!=self.active_wave:
            packets.append(self.d._camp(self.waves[first][1] if first is not None else []))
            self.active_wave = first
        self.panel = section,counts
        return packets

    def defeated(self,row,slot):
        first = self.wave_for(row['bits'])
        if row['quest']!=self.spec.quest or first is None:
            raise ValueError('铸刀场击败不在当前战斗阶段')
        mark = next(1<<i for i,target in enumerate(self.waves[first][1]) if target['boss_id']==slot)
        mask = row['bits']-first
        if mask&mark:
            raise ValueError('铸刀场目标已经击败')
        row['bits'] = first+(mask|mark)

    def practice_packets(self):
        d = self.d
        return [d.c.active[0].learn_packet,build_power_sync(d.store.actor,{4:d.store.state.powers[4]})]

    def play_routes(self,slots):
        d = self.d
        world = d.c.npcs
        if self.tracks is None:
            if any(world.points[s]['actor'] not in world.visible for s in slots):
                return []
            self.tracks = SceneTracks(d,{slot:self.routes[slot] for slot in slots})
            self.started = d.clock()
        elapsed = d.clock()-self.started
        packets = self.tracks.poll(elapsed)
        if all(elapsed>=times[-1] for times in self.tracks.times.values()):
            self.advance()
            self.tracks = None
            packets.extend(self.sync_panel())
        return packets

    def demonstrate(self):
        d = self.d
        world = d.c.npcs
        nuan = world.points['6']
        victim = world.points[DEMONSTRATION[0]]
        actors = [world.points[s]['actor'] for s in DEMONSTRATION]
        if not {nuan['actor'],*actors}<=world.visible:
            return []
        d.flow = (d.flow+1)&65535
        direction = atan2(victim['y']-nuan['y'],victim['x']-nuan['x'])
        cast = build_cast_visual_probe(ULTIMATE,nuan['actor'],d.flow,routine=0x101,
                                       caster_direction=direction,targets=actors)
        return self.dialogue(((2,[self.cue(81180,nuan['actor']),cast]),
                              (1,[build_unit_dead(a,timestamp=int(d.store.wall_clock())) for a in actors])))

    def finish_line(self,step):
        if step!=READY:
            self.advance()
            return self.sync_panel()
        d = self.d
        state = copy.deepcopy(d.store.state)
        current,maximum = state.powers[4]
        state.powers[4] = max(current,min(500,maximum)),maximum
        state.story_opening['bits'] = PRACTICE
        d.store._commit(state)
        d.effect.powers[4] = state.powers[4]
        return [*self.sync_panel(),*self.practice_packets()]

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'shendao-zhudaochang:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        step = self.step
        for actor,node in d.dungeon_units.items():
            if node['visible'] and node['hp'][0]<=0:
                packets.append(build_npc_leave(actor))
                node['visible'] = False
        first = self.wave_for(step)
        if first is not None:
            if not d.dungeon_units and (sample:=d._sample()):
                rows = [r for i,r in enumerate(self.waves[first][1]) if not (step-first)&(1<<i)]
                packets.extend(self.wave.spawn(rows,sample[1][2]))
            return packets
        d.dungeon_units.clear()

        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            packets.extend(self.finish_line(step))
            self.next_line = 0
            return packets
        if step in AREAS:
            sample = d._sample()
            if not sample or sample[0][3]!=0 or not contains_row(AREAS[step],sample[0][:3]):
                return packets
            if step!=REUNION:
                self.advance()
                return [*packets,*self.sync_panel()]
        if step in self.cast_slots:
            return [*packets,*self.play_routes(self.cast_slots[step])]
        if step==DEMO:
            return [*packets,*self.demonstrate()]
        world = d.c.npcs
        lines = LINES[step]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values())<=world.visible:
            return packets
        return [*packets,*self.dialogue([(seconds,[self.cue(cue,actors.get(slot,0))])
                                        for seconds,cue,slot in lines])]

    def leave(self):
        packets = [self.cue(58)]
        if self.wave_for(self.step) is not None:
            packets.append(self.d._camp())
        return packets
