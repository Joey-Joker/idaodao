"""五毒月陨天华与最后告别的原演出、战斗和返程。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


ELDER, ALARM, TRAIL, AMBUSH, FIGHT = range(5)
OBSERVE = FIGHT + (1 << 13) - 1
MOVIE, RECKONING, MOON_DONE = range(OBSERVE+1,OBSERVE+4)
MOON_AREAS = {
    ELDER:(1,dict(shape='AREA_SHAPE_CIRCLE',x=293481,y=28476,radius=300)),
    TRAIL:(0,dict(shape='AREA_SHAPE_CIRCLE',x=324582,y=16294,radius=300)),
    OBSERVE:(0,dict(shape='AREA_SHAPE_CIRCLE',x=344357,y=22029,radius=300)),
}
MOON_ROUTES = {ALARM:('7',),TRAIL:('41','42','43')}
# 字幕2510从86秒显示7秒。以这组原字幕的末帧作为离线完成时间。
MOON_MOVIE_SECONDS = 93
MOON_LINES = {
    ELDER:((0,14049,0),(0,14412,0),(2,14319,0),(3,14322,5),(7,13911,5),
           (4,14059,0),(2,14063,5),(2,14067,0),(8,14070,5)),
    ALARM:((4,14084,7),(2,14416,5),(0,14422,7),(7,14089,7),(0,14425,7),
           (3,14093,7),(3,14098,5),(6,14102,7),(7,14107,5),(6,14111,0),
           (8,14114,5),(0,14391,6),(2,14118,6),(0,14033,0)),
    AMBUSH:((0,14128,0),(0,14405,0),(2,14131,43),(4,14138,41)),
    MOVIE:((0,46,0),(1,14445,0),(0,58,0),(MOON_MOVIE_SECONDS,14260,0),(.5,14269,0)),
    RECKONING:((1.8,14428,45),(2,14285,0),(0,14270,0),(15,14282,45),
               (4,14289,0),(5,14298,45),(5,14302,0)),
}


class Moonfall(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS

        stage = SCHOOLS[5]['stages'][str(spec.quest)]
        self.enemies = battle_rows(stage['combat_points'])
        self.wave = SceneWave(dungeon,radians(263))
        self.wave_ready = False
        self.panel = None
        self.paths = stage['tracks']
        self.track_step = None
        self.marker = None
        self.entered = False
        points = dungeon.c.npcs.points
        for slot in ('2','3','4','5','6'):
            points[slot]['story_steps'] = (ELDER,ALARM)
        points['7']['story_steps'] = (ALARM,)
        for slot in ('41','42','43'):
            points[slot]['story_steps'] = (TRAIL,AMBUSH,FIGHT)
        for slot in ('44','45'):
            points[slot]['story_min_progress'] = OBSERVE
        if self.step>=AMBUSH:
            for slot in MOON_ROUTES[TRAIL]:
                x,y,_,layer,*_ = self.paths[slot][-1]
                points[slot].update(x=x,y=y,layer=layer)

    def start(self):
        return [self.cue(14335),self.cue(14338),*self.sync_panel()]

    def sync_panel(self):
        step = self.step
        kills = max(0,min(step,OBSERVE)-FIGHT)
        counts = [0]*32
        counts[1],counts[3],counts[6] = int(step>=ALARM),int(step>=AMBUSH),int(step==MOON_DONE)
        counts[4],counts[5] = (kills>>11).bit_count(),(kills & ((1<<11)-1)).bit_count()
        section = 1+sum(step>=n for n in (TRAIL,FIGHT,OBSERVE))
        packets = []
        if (section,counts)!=self.panel:
            packets.extend(self._panel_packets(section,self.panel[0] if self.panel else None,counts))
            self.panel = section,counts
        if step in (ELDER,TRAIL,OBSERVE) and step!=self.marker:
            packets.append(self.cue({ELDER:14409,TRAIL:14157,OBSERVE:14367}[step]))
            self.marker = step
        return packets

    def defeated(self,row,slot):
        step = row['bits']
        if row['quest']!=self.spec.quest or not FIGHT<=step<OBSERVE:
            raise ValueError('月陨天华战斗与当前阶段不符')
        mask = step-FIGHT
        mark = next(1<<i for i,r in enumerate(self.enemies) if r['boss_id']==slot)
        if mask & mark:
            raise ValueError('月陨天华目标已击败')
        row['bits'] = FIGHT+(mask|mark)

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==MOON_DONE:
            return d.c.instances._leave(f'wudu-moonfall:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets

        step = self.step
        fighting = FIGHT<=step<OBSERVE
        if self.wave_ready:
            for actor,node in d.dungeon_units.items():
                if node['visible'] and (not fighting or node['hp'][0]<=0):
                    packets.append(build_npc_leave(actor))
                    node['visible'] = False
            if not fighting:
                d.dungeon_units.clear()
                self.wave_ready = False
        if fighting:
            if not self.wave_ready and (sample := d._sample()):
                rows = [r for i,r in enumerate(self.enemies) if not (step-FIGHT)&(1<<i)]
                born = self.wave.spawn(rows,sample[1][2])
                if born:
                    self.wave_ready = True
                    packets.extend(born)
            return packets

        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            return [*packets,*self.sync_panel()]
        if step in MOON_ROUTES:
            if self.track_step!=step:
                self.tracks = SceneTracks(d,{key:self.paths[key] for key in MOON_ROUTES[step]})
                self.track_step,self.track_started = step,d.clock()
            elapsed = d.clock()-self.track_started
            packets.extend(self.tracks.poll(elapsed))
            if any(elapsed<times[-1] for times in self.tracks.times.values()):
                return packets
        if step in MOON_AREAS and not (step==ELDER and self.entered):
            layer,area = MOON_AREAS[step]
            sample = d._sample()
            if not sample or sample[0][3]!=layer or not contains_row(area,sample[0][:3]):
                return packets
            if step!=ELDER:
                self.advance()
                return [*packets,*self.sync_panel()]
            self.entered = True
        cues = MOON_LINES[step]
        world = d.c.npcs
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in cues if slot}
        if not set(actors.values())<=world.visible:
            return packets
        return [*packets,*self.dialogue([(duration,[self.cue(cue,actors.get(slot,0))])
                                         for duration,cue,slot in cues])]

    def leave(self):
        return [self.cue(3487),self.cue(2099)]


PARTING, DEPART, COUNTDOWN, FAREWELL_DONE = range(4)
FAREWELL_AREA = dict(shape='AREA_SHAPE_CIRCLE',x=347550,y=131385,radius=300)
FAREWELL_LINES = ((1.8,13635,0),(5.8,13639,0),(2,13563,2),(12,13567,3),(9,13574,2),
                  (13,13578,3),(3,13582,3),(6,13586,2),(2,13590,3),(6,13594,3),
                  (6,13598,2),(2,13602,0),(2,13605,6),(2,13609,2))


class LastFarewell(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_opening import SCHOOLS
        self.paths = SCHOOLS[5]['stages'][str(spec.quest)]['tracks']
        self.tracks = None
        if self.step>=COUNTDOWN:
            for slot,route in self.paths.items():
                x,y,_,layer,*_ = route[-1]
                dungeon.c.npcs.points[slot].update(x=x,y=y,layer=layer)

    def start(self):
        return [*self._panel_packets(1,None,[0]*32),self.cue(13382)]

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==FAREWELL_DONE:
            return d.c.instances._leave(f'wudu-farewell:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            self.next_line = 0
            if self.step==FAREWELL_DONE:
                return self._panel_packets(1,1,[1]+[0]*31)
            return []
        if self.step==DEPART:
            packets = []
            if self.tracks is None:
                self.tracks = SceneTracks(d,self.paths)
                self.track_started = d.clock()
                packets.append(self.cue(13621))
            elapsed = d.clock()-self.track_started
            packets.extend(self.tracks.poll(elapsed))
            if all(elapsed>=times[-1] for times in self.tracks.times.values()):
                self.advance()
            return packets
        if self.step==COUNTDOWN:
            return self.dialogue(((5,[self.cue(2547)]),(.5,[self.cue(2658)])))
        sample = d._sample()
        if not sample or sample[0][3]!=0 or not contains_row(FAREWELL_AREA,sample[0][:3]):
            return []
        world = d.c.npcs
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in FAREWELL_LINES if slot}
        if not set(actors.values())<=world.visible:
            return []
        return self.dialogue([(duration,[self.cue(cue,actors.get(slot,0))])
                              for duration,cue,slot in FAREWELL_LINES])

    def leave(self):
        return [self.cue(2099)]
