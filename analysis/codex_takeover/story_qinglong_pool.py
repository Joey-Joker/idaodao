"""东越《湖光山色》，原青龙潭事件16006。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import SceneTracks, SceneWave


INTRO, FIRST = range(2)
BRAVADO = FIRST + (1 << 9) - 1
SECOND = BRAVADO + 1
RELIEF = SECOND + (1 << 9) - 1
THIRD = RELIEF + 1
BOSS_INTRO = THIRD + (1 << 9) - 1
BOSS, ASK, BAG, WRAP, DONE = range(BOSS_INTRO+1,BOSS_INTRO+6)
ENTRY = dict(shape='AREA_SHAPE_CIRCLE',x=153502,y=249195,radius=1000)
POOL = dict(shape='AREA_SHAPE_CIRCLE',x=159485,y=254543,radius=919.436523)
BUNDLE_BANK = (156732,255204)

DISPLAY = (14825,7017,14837,11811,14843)
LINES = {
    INTRO: ((0,24818,0),(3.227,18181,1799),(0,24850,0),(0,24822,0),
            (5.455,16747,1819),(1,24650,0),(4.464,16780,1800),(1.474,16800,1771),
            (7.051,18541,1819),(.5,21535,0)),
    BRAVADO: ((.795,18549,1819),),
    RELIEF: ((7,8874,0),),
    BOSS_INTRO: ((0,21682,0),(2.648,21706,1762),(.5,21693,0)),
    ASK: ((5,11851,0),(5,13527,0)),
    WRAP: ((0,24834,0),(0,24838,0),(5,11861,0),(3,15381,0)),
}


class QinglongPool(CollectingDialogue):
    objects = {BAG: StoryObject(40057,10106016,'包袱',(156756,255160,972),268,900202,2000,200)}

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SHARED_STAGES

        stage = SHARED_STAGES[str(spec.quest)]
        self.waves = dict(zip((FIRST,SECOND,THIRD,BOSS),map(battle_rows,stage['combat_waves']),strict=True))
        self.marks = {}
        for rows in self.waves.values():
            for index,row in enumerate(rows):
                slot = row['boss_id']
                row['heading'] = radians(stage['enemy_directions'][str(slot)])
                self.marks[slot] = 1 << index
        self.wave = SceneWave(dungeon,0)
        self.track = SceneTracks(dungeon,{'1762':stage['boss_path']})
        self.panel = self.started = None
        points = dungeon.c.npcs.points
        points['1771']['story_steps'] = (INTRO,)
        points['1819']['story_steps'] = range(INTRO,SECOND)
        points['1762']['story_steps'] = (BOSS_INTRO,)

    def start(self):
        return self.sync_panel()

    def active_wave(self,step):
        return next((start for start,rows in self.waves.items() if start<=step<start+(1<<len(rows))-1),None)

    def sync_panel(self):
        step = self.step
        phase = sum(step>=p for p in (BRAVADO,RELIEF,BOSS_INTRO,ASK))
        wave = self.active_wave(step)
        counts = [max(0,min(step-start,(1<<len(rows))-1)).bit_count() for start,rows in self.waves.items()]
        counts += [int(step>=WRAP)]+[0]*27
        current = phase,counts,wave
        if self.panel == current:
            return []
        previous = self.panel
        self.panel = current
        packets = self._panel_packets(1,1 if previous else None,counts)
        if (previous is None or previous[0]!=phase) and step not in (RELIEF,ASK):
            packets.append(self.cue(DISPLAY[phase]))
        if wave != (previous[2] if previous else None):
            packets.append(self.d._camp(self.waves[wave] if wave is not None else ()))
        return packets

    def defeated(self,row,slot):
        step = row['bits']
        start = self.active_wave(step)
        if row['quest']!=self.spec.quest or start is None or all(n['boss_id']!=slot for n in self.waves[start]):
            raise ValueError('青龙潭击败与当前波次不符')
        mark = self.marks[slot]
        if (step-start)&mark:
            raise ValueError('青龙潭战斗目标已击败')
        row['bits'] += mark

    def collection_finished(self,step):
        return self.sync_panel()

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        step = self.step
        if step == DONE:
            return d.c.instances._leave(f'qinglong-pool:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets

        for actor,node in tuple(d.dungeon_units.items()):
            if node['hp'][0]<=0:
                if node['visible']:
                    packets.append(build_npc_leave(actor))
                del d.dungeon_units[actor]
        active = self.active_wave(step)
        if active is not None:
            if not d.dungeon_units and (sample:=d._sample()):
                rows = [row for row in self.waves[active] if not (step-active)&self.marks[row['boss_id']]]
                born = self.wave.spawn(rows,sample[1][2])
                if born and active==BOSS:
                    next(iter(d.dungeon_units.values()))['target_is_boss'] = True
                packets.extend(born)
            return packets

        if step == BAG:
            return [*packets,*self.collect()]
        if self.lines or self.next_line:
            if step==BOSS_INTRO:
                elapsed = d.clock()-self.started
                packets.extend(self.track.poll(elapsed))
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            if step==BOSS_INTRO and elapsed<self.track.times['1762'][-1]:
                return packets
            self.advance()
            self.next_line = 0
            self.started = None
            return [*packets,*self.sync_panel()]
        if step == INTRO:
            sample = d._sample()
            if not sample or sample[0][3]!=0 or not any(contains_row(a,sample[0][:3]) for a in (ENTRY,POOL)):
                return packets
        world = d.c.npcs
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in LINES[step] if slot}
        if not set(actors.values())<=world.visible:
            return packets
        self.started = d.clock()
        return [*packets,*self.dialogue([(duration,[self.cue(cue,actors.get(slot,0))])
                                        for duration,cue,slot in LINES[step]])]

    def leave(self):
        packets = [*super().leave(),self.cue(19948)]
        if self.step==INTRO and self.started is not None:
            packets.append(self.cue(24822))
        if self.step==WRAP and self.started is not None:
            packets.append(self.cue(24838))
        if self.active_wave(self.step) is not None:
            packets.append(self.d._camp(()))
        return packets
