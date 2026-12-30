"""东越《三清道观》，原事件16014。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


HILL = 0
COURTYARD = HILL + (1 << 14) - 1
CHALLENGE, DUEL = range(COURTYARD+1,COURTYARD+3)
PRAISE = DUEL + (1 << 3) - 1
FOLLOW, AMBUSH, ASSASSINS = range(PRAISE+1,PRAISE+4)
AFTER = ASSASSINS + (1 << 6) - 1
OUTSIDE, REUNION, COUNCIL, DONE = range(AFTER+1,AFTER+5)

LINES = {
    CHALLENGE: ((2,67,0),(3.7,79,2295),(2,82,0),(.5,86,0)),
    PRAISE: ((2.1,1446,2294),(2,169,0)),
    AMBUSH: ((3.4,2199,2498),(.5,86,0)),
    AFTER: ((5.5,266,2294),),
    COUNCIL: ((0,2252,0),(1.5,2244,0),(4,2152,2297),(1.8,2247,2294),
              (.9,2265,2297),(6,2102,2294),(2,2106,2297),(1.5,2270,0),
              (10.2,2109,2294),(.9,2113,2297),(1.3,2116,2294),(1,2120,2297),
              (6.8,2123,2294),(5.6,2126,2297),(3.3,2129,2294),(6.7,2132,2297),
              (5.3,2036,2296),(1,1101,2297),(4.5,1111,2294),(4.4,1119,2297),
              (5.2,1127,2294),(6.1,1143,2296),(0,2257,0),(3,1184,0),(.5,1151,0)),
}


class SanqingTemple(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SHARED_STAGES

        stage = SHARED_STAGES[str(spec.quest)]
        self.waves = dict(zip((HILL,DUEL,ASSASSINS),map(battle_rows,stage['combat_waves']),strict=True))
        for rows in self.waves.values():
            for row in rows:
                row['heading'] = radians(stage['enemy_directions'][str(row['boss_id'])])
        self.wave = SceneWave(dungeon,0)
        self.areas = stage['areas']
        self.tracks = {
            PRAISE: SceneTracks(dungeon,{'2294':stage['rooftop']}),
            FOLLOW: SceneTracks(dungeon,{'2294':stage['trail']}),
            REUNION: SceneTracks(dungeon,stage['reunion']),
        }
        self.panel = self.started = None

        points = dungeon.c.npcs.points
        points['2295']['story_steps'] = (CHALLENGE,)
        points['2498']['story_steps'] = (AMBUSH,)
        for slot in ('2296','2297'):
            points[slot]['story_steps'] = (REUNION,COUNCIL)
        if self.step==FOLLOW:
            x,y,_,layer,*_ = stage['trail'][0]
            points['2294'].update(x=x,y=y,layer=layer)
        elif AMBUSH<=self.step<COUNCIL:
            x,y,_,layer,*_ = stage['trail'][-1]
            points['2294'].update(x=x,y=y,layer=layer)
        elif self.step==COUNCIL:
            for slot,route in stage['reunion'].items():
                x,y,_,layer,*_ = route[-1]
                points[slot].update(x=x,y=y,layer=layer)

    def start(self):
        return [*self.sync_panel(),self.cue(70)]

    def active_wave(self,step):
        return next((start for start,rows in self.waves.items() if start<=step<start+(1<<len(rows))-1),None)

    def sync_panel(self):
        step = self.step
        section = 1+sum(step>=phase for phase in (COURTYARD,CHALLENGE,PRAISE,AFTER,REUNION))
        hill,duel,assassins = (max(0,min(step-start,end-start))
                               for start,end in ((HILL,COURTYARD),(DUEL,PRAISE),(ASSASSINS,AFTER)))
        counts = [0]*32
        counts[:4] = hill.bit_count(),duel&1,(duel>>1).bit_count(),assassins.bit_count()
        counts[10],counts[12] = int(step>=CHALLENGE),int(step>=REUNION)
        wave = self.active_wave(step)
        current = section,counts,wave
        if self.panel == current:
            return []
        packets = self._panel_packets(section,self.panel[0] if self.panel else None,counts)
        if wave != (self.panel[2] if self.panel else None):
            packets.append(self.d._camp(self.waves[wave] if wave is not None else ()))
        self.panel = current
        return packets

    def defeated(self,row,slot):
        step = row['bits']
        start = self.active_wave(step)
        if row['quest']!=self.spec.quest or start is None:
            raise ValueError('三清道观击败与当前场次不符')
        mark = next(1<<i for i,node in enumerate(self.waves[start]) if node['boss_id']==slot)
        if (step-start)&mark:
            raise ValueError('三清道观战斗目标已击败')
        row['bits'] += mark

    def inside(self,area):
        sample = self.d._sample()
        return sample and sample[0][3]==0 and contains_row(self.areas[area],sample[0][:3])

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        step = self.step
        if step==DONE:
            return d.c.instances._leave(f'sanqing-temple:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets

        active = self.active_wave(step)
        for actor,node in tuple(d.dungeon_units.items()):
            if node['hp'][0]<=0:
                if node['visible']:
                    packets.append(build_npc_leave(actor))
                del d.dungeon_units[actor]
        if active is not None:
            if not d.dungeon_units and (sample:=d._sample()):
                rows = [row for i,row in enumerate(self.waves[active]) if not (step-active)&(1<<i)]
                born = self.wave.spawn(rows,sample[1][2])
                for node in d.dungeon_units.values():
                    node['target_is_boss'] = node['row']['boss_id']==2295
                packets.extend(born)
            return packets

        world = d.c.npcs
        track = self.tracks.get(step)
        if track is not None and self.started is not None:
            elapsed = d.clock()-self.started
            packets.extend(track.poll(elapsed))
        if step in (COURTYARD,OUTSIDE):
            if self.inside('300867' if step==COURTYARD else '300868'):
                self.advance()
                packets.extend(self.sync_panel())
            return packets
        if step in (FOLLOW,REUNION):
            if self.started is None:
                if all(world.points[slot]['actor'] in world.visible for slot in track.routes):
                    self.started = d.clock()
            elif elapsed>=max(t[-1] for t in track.times.values()) and self.inside('300868'):
                self.advance()
                self.started = None
                packets.extend(self.sync_panel())
            return packets
        if self.lines or self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            self.started = None
            return [*packets,*self.sync_panel()]

        lines = LINES[step]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values())<=world.visible:
            return packets
        self.started = d.clock()
        return [*packets,*self.dialogue([(duration,[self.cue(cue,actors.get(slot,0))])
                                        for duration,cue,slot in lines])]

    def leave(self):
        packets = [self.cue(1151)]
        if self.active_wave(self.step) is not None:
            packets.append(self.d._camp(()))
        return packets
