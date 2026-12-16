"""五毒《羲和扶桑》18103 的跨层伏击、黑白双煞和绝命散研判。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


ENTER, PATROL = range(2)
CROSS = PATROL + (1 << 10) - 1
REINFORCEMENTS = CROSS + 1
DESCEND = REINFORCEMENTS + (1 << 7) - 1
COUNCIL, APPROACH, CHALLENGE, DUEL = range(DESCEND+1,DESCEND+5)
FALLEN = DUEL + (1 << 2) - 1
OBSERVE, RESULT, DONE = range(FALLEN+1,FALLEN+4)
WAVES = ((PATROL,CROSS),(REINFORCEMENTS,DESCEND),(DUEL,FALLEN))
PANEL_SLOTS = ((2,)*8+(11,)*2,(4,)*5+(12,)*2,(8,9))

# 羲和谷私图 AreaCfg 的 300003／300004／300005／300007。
AREAS = {
    ENTER: (0,dict(shape='AREA_SHAPE_CIRCLE',x=363483,y=72623,radius=300)),
    CROSS: (1,dict(shape='AREA_SHAPE_CIRCLE',x=358182,y=67949,radius=2867.229980)),
    DESCEND: (0,dict(shape='AREA_SHAPE_CIRCLE',x=351396,y=67344,radius=1200)),
    OBSERVE: (1,dict(shape='AREA_SHAPE_CIRCLE',x=346669,y=66006,radius=500)),
}
MARKERS = {CROSS:13768,DESCEND:13789,OBSERVE:13726}

# Common_120156040 的原回调和 ChatTable 时长。
LINES = {
    ENTER: ((6,1456,2),),
    COUNCIL: ((0,13378,0),(1.8,856,0),(3,13382,0),(2,13563,15),(12,13567,15),
              (5,13571,15),(2,13575,0),(2,13578,14),(10,13582,17),(0,14280,17),
              (2,13590,14),(7,13596,17),(2,13600,15),(.5,14294,0)),
    CHALLENGE: ((2,14196,0),(7,14143,26),(2,14148,14),(6,14152,26),
                (9,14156,26),(2,14160,14),(8,14164,25),(0,14265,14),(7,14168,26),(2,14172,14)),
    FALLEN: ((3,14198,25),(3,14201,26)),
    RESULT: ((0,13717,0),(3,13688,0),(5,14236,17),(3,13735,15),(2,13742,14),
             (2,13745,0),(5,13748,17),(7,13752,15),(5,13756,0),(6,13759,17),(5,2547,0)),
}


class XiheValley(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS

        stage = SCHOOLS[5]['stages'][str(spec.quest)]
        self.waves = {start:battle_rows(rows) for (start,_),rows in zip(WAVES,stage['combat_waves'],strict=True)}
        self.paths = stage['boss_tracks']
        self.wave = SceneWave(dungeon,radians(250))
        self.ready_wave = None
        self.panel = None
        self.marker = None
        self.tracks = None
        self.activated = None
        points = dungeon.c.npcs.points
        points['2']['story_steps'] = (ENTER,)
        for slot,route in self.paths.items():
            points[slot]['story_steps'] = (APPROACH,CHALLENGE)
            if self.step==CHALLENGE:
                x,y,_,layer,*_ = route[-1]
                points[slot].update(x=x,y=y,layer=layer)

    def start(self):
        return self.sync_panel()

    def sync_panel(self):
        step = self.step
        counts = [0]*32
        for slot,target in ((3,REINFORCEMENTS),(5,COUNCIL),(10,DONE)):
            counts[slot-1] = int(step>=target)
        for (start,end),slots in zip(WAVES,PANEL_SLOTS,strict=True):
            mask = max(0,min(step,end)-start)
            for i,slot in enumerate(slots):
                counts[slot-1] += bool(mask & (1<<i))
        section = 1+sum(step>=boundary for boundary in (CROSS,REINFORCEMENTS,DESCEND,DUEL,OBSERVE))
        packets = []
        if (section,counts)!=self.panel:
            packets.extend(self._panel_packets(section,self.panel[0] if self.panel else None,counts))
            self.panel = section,counts
        if step in MARKERS and self.marker!=step:
            packets.append(self.cue(MARKERS[step]))
            self.marker = step
        return packets

    def wave_at(self,step):
        return next((start for start,end in WAVES if start<=step<end),None)

    def defeated(self,row,slot):
        step = row['bits']
        start = self.wave_at(step)
        if row['quest']!=self.spec.quest or start is None:
            raise ValueError('羲和扶桑战斗与当前阶段不符')
        mark = next(1<<i for i,r in enumerate(self.waves[start]) if r['boss_id']==slot)
        mask = step-start
        if mask & mark:
            raise ValueError('羲和扶桑目标已击败')
        row['bits'] = start+(mask|mark)

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'wudu-xihe:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets

        step = self.step
        active = self.wave_at(step)
        if self.ready_wave is not None and step!=FALLEN:
            changed = active!=self.ready_wave
            for actor,node in d.dungeon_units.items():
                if node['visible'] and (changed or self.ready_wave!=DUEL and node['hp'][0]<=0):
                    packets.append(build_npc_leave(actor))
                    node['visible'] = False
            if changed:
                d.dungeon_units.clear()
                self.ready_wave = None
        if active is not None:
            if self.ready_wave is None and (sample := d._sample()):
                rows = [r for i,r in enumerate(self.waves[active]) if not (step-active)&(1<<i)]
                born = self.wave.spawn(rows,sample[1][2])
                if born:
                    self.ready_wave = active
                    if active==DUEL:
                        for node in d.dungeon_units.values():
                            node['target_is_boss'] = True
                    packets.extend(born)
            return packets

        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            return [*packets,*self.sync_panel()]

        if step in AREAS and self.activated!=step:
            sample = d._sample()
            layer,area = AREAS[step]
            if not sample or sample[0][3]!=layer or not contains_row(area,sample[0][:3]):
                return packets
            if step!=ENTER:
                if step==CROSS:
                    packets.append(self.cue(13407))
                self.advance()
                return [*packets,*self.sync_panel()]
            self.activated = step

        if step==APPROACH:
            if self.tracks is None:
                self.tracks = SceneTracks(d,self.paths)
                self.track_started = d.clock()
            elapsed = d.clock()-self.track_started
            packets.extend(self.tracks.poll(elapsed))
            if all(elapsed>=times[-1] for times in self.tracks.times.values()):
                self.advance()
            return packets

        world = d.c.npcs
        cues = LINES[step]
        if step==FALLEN:
            actors = {node['row']['boss_id']:actor for actor,node in d.dungeon_units.items()}
        else:
            actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in cues if slot}
            if not set(actors.values())<=world.visible:
                return packets
        return [*packets,*self.dialogue([(duration,[self.cue(cue,actors.get(slot,0))])
                                         for duration,cue,slot in cues])]

    def leave(self):
        return [self.cue(2099)]
