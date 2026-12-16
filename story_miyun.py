"""天香《密云不雨》18024 的观海台调查、追击和九条诚之战。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


WATCH, OBSERVE, MEETING, DEPART, FOLLOW, ARRIVAL, NINJAS = range(7)
CHALLENGE = NINJAS+(1<<16)-1
DUEL, VICTORY, DONE = range(CHALLENGE+1,CHALLENGE+4)
OBSERVATORY = dict(shape='AREA_SHAPE_CIRCLE',x=176451,y=75632,radius=300)
ENEMY_CAMP = dict(shape='AREA_SHAPE_CIRCLE',x=195775,y=56903,radius=300)

# Common_154524075，采用ChatTable 原气泡与字幕时长。
LINES = {
    WATCH:((5,37,0),(0,391,0)),
    MEETING:((0,395,0),(4.194,1168,2475),(6.083,538,2476),(2.926,221,2475),(0,2437,0),
             (0,2444,0),(6.99,229,2476),(5.969,237,2475),(6.496,245,2476),(3.739,253,2475)),
    DEPART:((5,327,0),(5.781,332,2475),(0,2454,2475),(6,576,2475),(2,596,2475),(0,1245,0)),
    ARRIVAL:((0,681,0),(3,720,2475),(10,730,3040),(4,760,2475),
             (9,770,3040),(7,778,2475),(4,784,3040),(2,790,0),(2,799,2475)),
    CHALLENGE:((4,822,3040),(3,839,0)),
    VICTORY:((7,859,0),(3,851,2475),(5,870,2475),(5,879,0),(0,904,0),(0,910,0)),
}
ROUTES = {MEETING:(2475,90470),DEPART:(2476,90464),FOLLOW:(2475,90463),ARRIVAL:(3040,90465)}


class MiyunStory(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS

        stage = SCHOOLS[7]['stages'][str(spec.quest)]
        self.paths = stage['paths']
        rows = battle_rows(stage['combat_points'])
        self.ninjas = [r for r in rows if r['boss_id']!=3040]
        self.boss, = (r for r in rows if r['boss_id']==3040)
        self.wave = SceneWave(dungeon,radians(161))
        self.ready_wave = None
        self.panel = None
        self.track_step = None
        points = dungeon.c.npcs.points
        points['2476']['story_before_progress'] = FOLLOW
        points['3040']['story_steps'] = (ARRIVAL,CHALLENGE,VICTORY)
        points['3043']['story_steps'] = (ARRIVAL,)
        for step,(slot,path) in ROUTES.items():
            if step<self.step:
                x,y,*_ = self.paths[str(path)][-1]
                points[str(slot)].update(x=x,y=y)

    def start(self):
        return self.sync_panel()

    def sync_panel(self):
        step = self.step
        counts = [0]*32
        counts[1] = int(step>=MEETING)
        counts[2] = int(step>=ARRIVAL)
        counts[3] = max(0,min(step,CHALLENGE)-NINJAS).bit_count()
        counts[4] = int(step>=VICTORY)
        section = 1 if step<MEETING else 2 if step<ARRIVAL else 3
        if (section,counts)==self.panel:
            return []
        packets = self._panel_packets(section,self.panel[0] if self.panel else None,counts)
        self.panel = section,counts
        return packets

    def defeated(self,row,slot):
        step = row['bits']
        if row['quest']!=self.spec.quest:
            raise ValueError('密云不雨战斗与当前任务不符')
        if step==DUEL and slot==self.boss['boss_id']:
            row['bits']=VICTORY
            return
        if not NINJAS<=step<CHALLENGE:
            raise ValueError('密云不雨战斗与当前阶段不符')
        mark = next(1<<i for i,r in enumerate(self.ninjas) if r['boss_id']==slot)
        if (step-NINJAS)&mark:
            raise ValueError('天风流忍者已击败')
        row['bits'] = NINJAS+((step-NINJAS)|mark)

    def walk(self,step):
        now = self.d.clock()
        slot,route = ROUTES[step]
        if self.track_step!=step:
            self.tracks = SceneTracks(self.d,{str(slot):self.paths[str(route)]})
            self.track_step,self.track_started = step,now
        elapsed = now-self.track_started
        return self.tracks.poll(elapsed),elapsed>=self.tracks.times[str(slot)][-1]

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'tianxiang-miyun:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets

        step = self.step
        active = NINJAS if NINJAS<=step<CHALLENGE else DUEL if step==DUEL else None
        if self.ready_wave is not None:
            for actor,node in d.dungeon_units.items():
                if node['visible'] and (active!=self.ready_wave or node['hp'][0]<=0):
                    packets.append(build_npc_leave(actor))
                    node['visible'] = False
            if active!=self.ready_wave:
                d.dungeon_units.clear()
                self.ready_wave = None
        if active is not None:
            if self.ready_wave is None:
                sample = d._sample()
                if sample:
                    rows = [self.boss] if active==DUEL else [
                        r for i,r in enumerate(self.ninjas) if not (step-NINJAS)&(1<<i)]
                    born = self.wave.spawn(rows,sample[1][2])
                    if born:
                        self.ready_wave = active
                        if active==DUEL:
                            next(iter(d.dungeon_units.values()))['target_is_boss'] = True
                        packets.extend(born)
            return packets

        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            return [*packets,*self.sync_panel()]

        if step in ROUTES:
            moving,arrived = self.walk(step)
            packets.extend(moving)
            if not arrived:
                return packets
        if step in (OBSERVE,FOLLOW):
            sample = d._sample()
            area = OBSERVATORY if step==OBSERVE else ENEMY_CAMP
            if sample and sample[0][3]==0 and contains_row(area,sample[0][:3]):
                self.advance()
                packets.extend(self.sync_panel())
            return packets
        world = d.c.npcs
        cues = LINES[step]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in cues if slot}
        if not set(actors.values())<=world.visible:
            return packets
        return [*packets,*self.dialogue([(duration,[self.cue(cue,actors.get(slot,0))])
                                         for duration,cue,slot in cues])]

    def leave(self):
        return [self.cue(354)]
