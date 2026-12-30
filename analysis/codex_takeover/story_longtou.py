"""丐帮龙头阁的原引路、营救、授艺与撤离。"""
import copy
from math import atan2, dist, radians

from identity_fishing_regions import contains_row
from native_dungeon_packets import build_unit_dead
from native_item_effects import build_power_sync
from npc_protocol import build_npc_leave, build_npc_leave_talk
from skill_protocol import build_cast_visual_probe
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


MEET, FOLLOW, INFILTRATE, AMBUSH, FIRST = range(5)
ROOF = FIRST + (1 << 21) - 1
ESCORT, REJOIN, LESSON, DEMONSTRATE, RELEASE, PRACTICE = range(ROOF+1,ROOF+7)
CHASE = PRACTICE + (1 << 24) - 1
GATE_DONE = CHASE + 1
ULTIMATE = 13400001

# 私图 AreaCfg 300012、300013、300015。院内玩家观看屋顶79与81的对话。
INNER_YARD = dict(shape='AREA_SHAPE_RECTANGLE',x=192720,y=157253,half_x=3833.659424,half_y=3833.659424)
REUNION = dict(shape='AREA_SHAPE_RECTANGLE',x=184896,y=157897,half_x=500,half_y=500)
EXIT = dict(shape='AREA_SHAPE_CIRCLE',x=175384,y=157767,radius=500)

SPEECH = {
    MEET:((3.666,2622,80),(3,165,0)),
    AMBUSH:((0,2923,0),(1,2935,0),(3.545,2943,112),(3,2951,80),(0,2989,0)),
    ROOF:((0,3223,0),(7,3117,0),(4,3123,0),(7,3129,0),(3,3135,0),(7,3141,0)),
    REJOIN:((0,3233,0),(3,3303,0),(5.04,3311,81),(4.498,3319,79),
            (4,3325,0),(4,3333,81),(4,3339,0),(6.382,3347,81),(1.124,3355,79),(5,3363,81)),
    LESSON:((2.598,3473,107),(14.758,3481,81)),
    CHASE:((0,3549,0),(6.011,3653,106),(4,3649,0),(3.408,3569,106),(5,3639,0),(0,3577,0)),
}


class DragonGate(SceneDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS

        stage = SCHOOLS[3]['stages'][str(spec.quest)]
        self.waves = {FIRST:(ROOF,battle_rows(stage['combat_points'])),
                      PRACTICE:(CHASE,battle_rows(stage['practice_points']))}
        self.wave = SceneWave(dungeon,radians(180))
        self.routes = stage['tracks']
        self.escort = {'79':self.routes['90082']+self.routes['90086'],
                       '81':self.routes['90083']+self.routes['90085']}
        self.tracks = None
        self.panel = None
        self.active_wave = None
        self.trigger_slot = {MEET:'80',LESSON:'81'}
        self.regions = {INFILTRATE:INNER_YARD,ROOF:INNER_YARD,REJOIN:REUNION,CHASE:EXIT}
        points = dungeon.c.npcs.points
        points['80']['story_steps'] = (MEET,FOLLOW,INFILTRATE,AMBUSH)
        points['112']['story_steps'] = (AMBUSH,)
        for slot in ('79','81'):
            points[slot]['story_steps'] = (ROOF,ESCORT,REJOIN,LESSON,DEMONSTRATE,RELEASE)
        for slot in ('107','108','109','110'):
            points[slot]['story_steps'] = (LESSON,DEMONSTRATE)
        points['106']['story_steps'] = (CHASE,)
        if self.step>=INFILTRATE:
            self.restore_position('80',self.routes['90081'])
        if self.step>=REJOIN:
            for slot,route in self.escort.items():
                self.restore_position(slot,route)

    def restore_position(self, slot, route):
        x,y,_,layer,*_ = route[-1]
        self.d.c.npcs.points[slot].update(x=x,y=y,layer=layer)

    def start(self):
        packets = self.sync_panel()
        if PRACTICE<=self.step<CHASE:
            packets.extend(self.practice_packets())
        return packets

    def wave_for(self, step):
        for first,(last,rows) in self.waves.items():
            if first<=step<last:
                return first,rows
        return None

    def practice_target(self, actor, position):
        if not PRACTICE<=self.step<CHASE:
            return None
        d = self.d
        eligible = [node for node in d.dungeon_units.values() if node['visible'] and node['hp'][0]>0
                    and node['physical'][3]==position[3]]
        if actor not in (0,d.mall.actor):
            return next((node for node in eligible if node['actor']==actor),None)
        return min(eligible,key=lambda node:dist(node['physical'][:3],position[:3]),default=None)

    def sync_panel(self):
        step = self.step
        section = 1+sum(step>=k for k in (FIRST,ROOF,LESSON,CHASE))
        first = max(0,min(step,ROOF)-FIRST)
        second = max(0,min(step,CHASE)-PRACTICE)
        counts = [int(step>=FIRST), (first>>20)&1, (first&((1<<20)-1)).bit_count(),
                  int(step>=LESSON), int(step>=PRACTICE), second.bit_count(), int(step==GATE_DONE)] + [0]*25
        if (section,counts)==self.panel:
            return []
        previous = self.panel[0] if self.panel else None
        packets = self._panel_packets(section,previous,counts)
        wave = self.wave_for(step)
        if wave!=self.active_wave:
            packets.append(self.d._camp(wave[1] if wave else []))
            self.active_wave = wave
        self.panel = section,counts
        return packets

    def defeated(self, row, slot):
        wave = self.wave_for(row['bits'])
        if row['quest']!=self.spec.quest or wave is None:
            raise ValueError('龙头阁击败不在当前战斗阶段')
        first,rows = wave
        mark = next(1<<i for i,target in enumerate(rows) if target['boss_id']==slot)
        mask = row['bits']-first
        if mask&mark:
            raise ValueError('龙头阁目标已经击败')
        row['bits'] = first+(mask|mark)

    def move(self, routes, *opening):
        packets = []
        if self.tracks is None:
            self.tracks = SceneTracks(self.d,routes)
            self.started = self.d.clock()
            packets.extend(self.cue(cue) for cue in opening)
        elapsed = self.d.clock()-self.started
        packets.extend(self.tracks.poll(elapsed))
        if all(elapsed>=times[-1] for times in self.tracks.times.values()):
            if self.step==RELEASE:
                d = self.d
                state = copy.deepcopy(d.store.state)
                current,maximum = state.powers[4]
                state.powers[4] = max(current,min(500,maximum)),maximum
                state.story_opening['bits'] = PRACTICE
                d.store._commit(state)
                d.effect.powers[4] = state.powers[4]
                packets.extend(self.practice_packets())
            else:
                self.advance()
            self.tracks = None
            packets.extend(self.sync_panel())
        return packets

    def practice_packets(self):
        d = self.d
        return [d.c.active[0].learn_packet,build_power_sync(d.store.actor,{4:d.store.state.powers[4]}),
                self.cue(4710)]

    def speak(self, step):
        d = self.d
        world = d.c.npcs
        lines = SPEECH[step]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values())<=world.visible:
            return []
        packets = []
        if step in self.trigger_slot:
            actor = world.points[self.trigger_slot[step]]['actor']
            if world.talking!=actor or world.interaction_point(actor) is None:
                return []
            packets.append(build_npc_leave_talk(actor))
            world.talking = None
        return [*packets,*self.dialogue([(delay,[self.cue(cue,actors.get(slot,0))]) for delay,cue,slot in lines])]

    def demonstrate(self):
        d = self.d
        world = d.c.npcs
        point = world.points['81']
        targets = [world.points[str(slot)] for slot in range(107,111)]
        crowd = [p['actor'] for p in targets]
        if not {point['actor'],*crowd}<=world.visible:
            return []
        d.flow = (d.flow+1)&65535
        direction = atan2(targets[0]['y']-point['y'],targets[0]['x']-point['x'])
        cast = build_cast_visual_probe(ULTIMATE,point['actor'],d.flow,routine=0x101,
                                       caster_direction=direction,targets=crowd)
        return self.dialogue(((2,[cast]),
                              (1,[build_unit_dead(actor,timestamp=int(d.store.wall_clock())) for actor in crowd]),
                              (6.058,[self.cue(3505,point['actor'])]),(3,[self.cue(3511)])))

    def poll(self, combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==GATE_DONE:
            return d.c.instances._leave(f'gaibang-longtou:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        step = self.step
        wave = self.wave_for(step)
        for actor,node in d.dungeon_units.items():
            if node['visible'] and node['hp'][0]<=0:
                packets.append(build_npc_leave(actor))
                node['visible'] = False
        if wave:
            if not d.dungeon_units and (sample := d._sample()):
                first,rows = wave
                remaining = [row for i,row in enumerate(rows) if not (step-first)&(1<<i)]
                packets.extend(self.wave.spawn(remaining,sample[1][2]))
            return packets
        d.dungeon_units.clear()

        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            return [*packets,*self.sync_panel()]
        if step in self.regions:
            sample = d._sample()
            if not sample or sample[0][3]!=0 or not contains_row(self.regions[step],sample[0][:3]):
                return packets
        if step==FOLLOW:
            return [*packets,*self.move({'80':self.routes['90081']})]
        if step==INFILTRATE:
            self.advance()
            return packets
        if step==ESCORT:
            return [*packets,*self.move(self.escort)]
        if step==DEMONSTRATE:
            return [*packets,*self.demonstrate()]
        if step==RELEASE:
            return [*packets,*self.move(dict.fromkeys(self.escort,self.routes['90087']),3517,3525)]
        return [*packets,*self.speak(step)]

    def leave(self):
        packets = [self.cue(2866)]
        if self.wave_for(self.step):
            packets.append(self.d._camp())
        return packets
