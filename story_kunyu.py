"""移花《琨玉秋霜》在南部海滩的追击与拦截。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


FOES = (13,14,15,*range(100,112))
PURSUIT = 1 << len(FOES)
CHALLENGE, DUEL, RESCUE, DONE = range(PURSUIT+1,PURSUIT+5)

# 原 AreaCfg 158490823，第0层对齐。
INTERCEPT = dict(shape='AREA_SHAPE_CIRCLE',x=128131,y=222065,radius=800)
RESCUE_AREA = dict(shape='AREA_SHAPE_CIRCLE',x=126379,y=221223,radius=500)


class KunyuPursuit(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS

        stage = SCHOOLS[9]['stages'][str(spec.quest)]
        self.routes = stage['chase_paths']
        self.enemies = {row['boss_id']:row for row in battle_rows(stage['combat_points'])}
        self.wave = SceneWave(dungeon,radians(270))
        self.panel = None
        self.tracks = None
        self.walk_step = None
        world = dungeon.c.npcs
        world.points['6']['story_before_progress'] = DUEL
        for slot in ('7','8','9','10','11'):
            world.points[slot]['story_min_progress'] = RESCUE
        if self.step>=CHALLENGE:
            self.place_at_end({5:90003,6:90002})

    def place_at_end(self,assignments):
        for slot,route in assignments.items():
            x,y,*_ = self.routes[str(route)][-1]
            self.d.c.npcs.points[str(slot)].update(x=x,y=y)

    def start(self):
        return [*self.sync_panel(),self.cue(651028),self.cue(649231)]

    def sync_panel(self):
        marks = min(self.step,PURSUIT)-1 if self.step else 0
        counts = [0]*32
        counts[9] = (marks&7).bit_count()
        counts[1] = (marks>>3).bit_count()
        counts[3] = int(self.step>=RESCUE)
        section = 2 if self.step>=PURSUIT else 1
        status = (section,counts)
        if status==self.panel:
            return []
        packets = self._panel_packets(section,self.panel[0] if self.panel else None,counts)
        self.panel = status
        return packets

    def defeated(self,row,slot):
        step = row['bits']
        if row['quest']!=self.spec.quest:
            raise ValueError('琨玉秋霜战斗与当前任务不符')
        if step==DUEL and slot==6:
            row['bits']=RESCUE
            return
        if not 1<=step<PURSUIT or slot not in FOES:
            raise ValueError('琨玉秋霜战斗与当前目标不符')
        mark = 1 << FOES.index(slot)
        if (step-1)&mark:
            raise ValueError('沧浪岛来敌已击败')
        row['bits'] = 1+((step-1)|mark)

    def tracks_for(self,step,assignments):
        now = self.d.clock()
        if self.walk_step!=step:
            self.tracks = SceneTracks(self.d,{str(slot):self.routes[str(route)] for slot,route in assignments.items()})
            self.walk_step,self.walk_started = step,now
        elapsed = now-self.walk_started
        return self.tracks.poll(elapsed),all(elapsed>=times[-1] for times in self.tracks.times.values())

    def waves(self,sample,slots):
        d = self.d
        if not d.dungeon_units and sample:
            return self.wave.spawn([self.enemies[slot] for slot in slots],sample[1][2])
        return []

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'yihua-kunyu:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        step = self.step
        for actor,node in d.dungeon_units.items():
            if node['visible'] and node['hp'][0]<=0:
                node['visible'] = False
                packets.append(build_npc_leave(actor))
        if step in (PURSUIT,RESCUE):
            d.dungeon_units.clear()
        if d.store.state.powers[0][0]<=0:
            return packets
        sample = d._sample()
        if 1<=step<PURSUIT:
            slots = [slot for i,slot in enumerate(FOES) if not (step-1)&(1<<i)]
            return [*packets,*self.waves(sample,slots)]
        if step==DUEL:
            return [*packets,*self.waves(sample,(6,))]
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            return [*packets,*self.sync_panel()]
        if step==PURSUIT:
            track,finished = self.tracks_for(step,{5:90003,6:90002})
            packets.extend(track)
            if not finished or not sample or sample[0][3]!=0 or not contains_row(INTERCEPT,sample[0][:3]):
                return packets
        if step==RESCUE:
            if not sample or sample[0][3]!=0 or not contains_row(RESCUE_AREA,sample[0][:3]):
                return packets
            track,finished = self.tracks_for(step,{5:90004,7:90006,8:90007,9:90011,11:90012})
            packets.extend(track)
            if not finished:
                return packets

        # Common_59824251 的字幕、ChatTable 气泡及原镜头回调。
        gender = d.c.profile['_role_gender']
        lines = {
            0:((2,649651,0),(0,649661,0),(3.036,649655,5),(0,649262,0)),
            PURSUIT:((0,650829,0),(0,649853,0),(1,650610,0),(6,650606,0),(0,650974,0)),
            CHALLENGE:((0,82,0),(0,650835,0),(6,649866,0),(3.528,649869,6),
                       (5.296,649889,5),(0,649902,0)),
            RESCUE:((0,651013,0),(6,650842,0),(0,651177,0),(0,651440,9),
                    ((13.274,12.954,12.954)[gender],(651192,651199,651206)[gender],9),
                    (5,651339,0),(9.17,651341,9),(0,651974,0),(1.107,651224,5),
                    (10.717,651228,9),(3,651233,0),(9.682,651236,9),(1.834,651241,5),
                    (0,651245,5),(1,651249,0),(.905,651461,5),(0,651932,0),
                    (2.365,651261,9),(0,651266,7),(0,651326,0),(0,651413,7),
                    (1.179,651274,7),(0,651278,0),(17.274,651961,9),(0,651964,9),
                    (4.496,651293,8),(3.035,651297,7),(2,651307,0),(0,651310,0),(5.038,651332,7)),
        }[step]
        world = d.c.npcs
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values())<=world.visible:
            return packets
        if step==0:
            packets.append(self.cue(649078))
        return [*packets,*self.dialogue([(seconds,[self.cue(cue,actors.get(slot,0))]) for seconds,cue,slot in lines])]

    def leave(self):
        return [self.cue(919)]
