"""平阳驿站《异域奇蛇》，原事件16103。"""
from math import radians

from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


OPEN, FIRST = range(2)
SECOND = FIRST + (1 << 12) - 1
REINFORCEMENTS = SECOND + (1 << 8) - 1
THIRD = REINFORCEMENTS + 1
CHALLENGE = THIRD + (1 << 10) - 1
BOSS, FAREWELL, DONE = range(CHALLENGE + 1,CHALLENGE + 4)
WAVES = (FIRST,SECOND,THIRD,BOSS)
TRACK_ACTORS = {CHALLENGE:'673',FAREWELL:'674'}
SPEECHES = {
    OPEN: ((1.8,1791,0),(5.703,5845,673),(6.204,5385,672),(3,5425,0),
           (3.526,5393,672),(3,5389,0),(4.91,5414,673)),
    REINFORCEMENTS: ((4.668,5491,673),(2,5496,0)),
    CHALLENGE: ((7.543,5506,673),),
    FAREWELL: ((.2,5516,0),(4,5957,0),(6.369,5529,672),(2,5550,0),
               (4,5564,0),(4.746,5570,674),(2,5964,0),(3,5861,0)),
}


class SnakeRescue(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SHARED_STAGES

        self.stage = SHARED_STAGES[str(spec.quest)]
        self.waves = dict(zip(WAVES,map(battle_rows,self.stage['battle_waves']),strict=True))
        self.marks = {}
        for start,rows in self.waves.items():
            for index,row in enumerate(rows):
                slot = row['boss_id']
                self.marks[slot] = start,1 << index
                row['heading'] = radians(self.stage['enemy_directions'][str(slot)])
        self.spawn_wave = SceneWave(dungeon,0)
        self.tracks = {phase:SceneTracks(dungeon,{slot:self.stage['routes'][slot]})
                       for phase,slot in TRACK_ACTORS.items()}
        self.panel = None
        self.started = None
        points = dungeon.c.npcs.points
        points['673']['story_before_progress'] = BOSS
        points['674']['story_min_progress'] = FAREWELL

    def active_wave(self,step):
        return next((start for start,rows in self.waves.items() if start<=step<start+(1 << len(rows))-1),None)

    def start(self):
        step = self.step
        # 原客户端把第二、第三波都登记在面板2，目标仍使用各自的计数槽。
        section = 1 if step<SECOND else 2 if step<CHALLENGE else 4
        counts = [min(max(0,step-start),(1<<len(rows))-1).bit_count() for start,rows in self.waves.items()]
        counts.extend([0]*28)
        active = self.active_wave(step)
        state = section,counts,active
        if state==self.panel:
            return []
        previous,self.panel = self.panel,state
        packets = self._panel_packets(section,previous[0] if previous else None,counts)
        if active != (previous[2] if previous else None):
            packets.append(self.d._camp(self.waves[active] if active is not None else ()))
        return packets

    def defeated(self,row,slot):
        start,mark = self.marks[slot]
        step = row['bits']
        if row['quest']!=self.spec.quest or self.active_wave(step)!=start or (step-start)&mark:
            raise ValueError('平阳驿站击败记录与当前剧情波次不符')
        row['bits'] += mark

    def speak(self,step):
        d = self.d
        world = d.c.npcs
        if self.started is None:
            actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in SPEECHES[step] if slot}
            if not set(actors.values()) <= world.visible:
                return []
            self.started = d.clock()
            return self.dialogue([(delay,[self.cue(cue,actors.get(slot,0))])
                                  for delay,cue,slot in SPEECHES[step]])
        elapsed = d.clock()-self.started
        track = self.tracks.get(step)
        packets = track.poll(elapsed) if track else []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
        if track and elapsed < track.times[TRACK_ACTORS[step]][-1]:
            return packets
        self.advance()
        self.next_line = 0
        self.started = None
        return [*packets,*self.start()]

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return [*self.start(),*d.c.instances._leave(f'xuhai-snake:{d.instance}'.encode())]
        packets = [*self.start(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        for actor,node in tuple(d.dungeon_units.items()):
            if node['hp'][0]<=0:
                if node['visible']:
                    packets.append(build_npc_leave(actor))
                del d.dungeon_units[actor]
        step = self.step
        sample = d._sample()
        if (start := self.active_wave(step)) is not None:
            if not d.dungeon_units and sample and sample[0][3]==0:
                remaining = [row for i,row in enumerate(self.waves[start]) if not (step-start)&(1 << i)]
                spawned = self.spawn_wave.spawn(remaining,sample[1][2])
                packets.extend(spawned)
                if spawned and step==FIRST:
                    packets.append(self.cue(5439))
        elif self.started is not None or sample and sample[0][3]==0:
            packets.extend(self.speak(step))
        return packets

    def leave(self):
        return [self.cue(2802),self.d._camp(())]

