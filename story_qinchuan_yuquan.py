"""秦川《玉泉灵踪》，原事件18030。"""
from identity_fishing_regions import contains_row
from story_dialogue import WaveDialogue


OPENING, FIRST = range(2)
ENTER = FIRST+(1<<7)-1
SECOND = ENTER+1
CHASE = SECOND+(1<<11)-1
GUARDS = CHASE+1
QUESTION = GUARDS+(1<<10)-1
LIAN, SEARCH, ESCORT = range(QUESTION+1,QUESTION+4)
CONFRONT = ESCORT+(1<<10)-1
LAN, REPORT, DONE = range(CONFRONT+1,CONFRONT+4)
WAVES = (FIRST,SECOND,GUARDS,LIAN,ESCORT,LAN)
PANELS = ((OPENING,FIRST,ENTER),(ENTER,None,SECOND),(SECOND,SECOND,CHASE),
          (CHASE,None,GUARDS),(GUARDS,GUARDS,QUESTION),(QUESTION,None,LIAN),
          (LIAN,LIAN,SEARCH),(SEARCH,None,ESCORT),(ESCORT,ESCORT,CONFRONT),
          (CONFRONT,LAN,REPORT))
AREAS = {ENTER:'300844',CHASE:'300845',QUESTION:'300846',SEARCH:'300847'}
LINES = {
    OPENING:((3,37,0),(1,845,0)),
    ENTER:((3,694,0),(1,704,0)),
    CHASE:((2,173,0),(2,712,0),(5,178,1161),(2,184,0),(2,729,0),(1,783,0)),
    QUESTION:((2,248,0),(3,257,1161),(0,0,0)),
    SEARCH:((5,277,0),(2,742,0),(3,295,0),(1,794,0),(1,783,0)),
    CONFRONT:((2,759,0),(2,361,1148),(6,366,1174),(4,371,1148),(2,382,1174),
              (6,387,1148),(2,392,1175),(2,398,1174),(4,472,1148),(4,463,1148),(0,1151,0)),
    REPORT:((6,468,1174),(3,534,0),(7,539,1174),(4,544,1175),(3,550,1174),
            (4,556,1174),(5,561,0)),
}


def checkpoint(stage, step):
    if step>=SEARCH:
        return stage['areas']['300847']
    if step>=QUESTION:
        return stage['areas']['300846']
    if step>=GUARDS:
        return stage['areas']['300845']
    if step>=ENTER:
        return stage['areas']['300844']
    return stage['entrance_area']


class YuquanStory(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,WAVES)
        points = dungeon.c.npcs.points
        self.moves_for_step = {
            OPENING:{37:{slot:90148+slot-1129 for slot in range(1129,1136)}},
            ENTER:{694:{slot:90155+slot-1136 for slot in range(1136,1148)}},
            CHASE:{783:{int(slot):track for slot,track in self.stage['first_guard_tracks'].items()}},
            QUESTION:{0:{1161:90177}},
            SEARCH:{295:{slot:90179+slot-1162 for slot in self.stage['escort_slots']}},
            CONFRONT:{361:{1174:90191,1175:90192},398:{1148:90178}},
            REPORT:{468:{1148:90193}},
        }
        visible = {1148:(SEARCH,CONFRONT,REPORT),1157:(CHASE,),1161:(CHASE,QUESTION),
                   1174:(CONFRONT,REPORT),1175:(CONFRONT,REPORT)}
        for step,cues in self.moves_for_step.items():
            for bindings in cues.values():
                for slot in bindings:
                    visible.setdefault(slot,(step,))
        for slot,steps in visible.items():
            points[str(slot)]['story_steps'] = steps
        if self.step>=REPORT:
            for slot,track in ((1148,90178),(1174,90191),(1175,90192)):
                x,y,z,layer,*_ = self.stage['tracks'][str(track)][-1]
                points[str(slot)].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def panel_packets(self):
        counts = [0]*32
        section = 1
        for position,(start,wave,end) in enumerate(PANELS,1):
            if self.step>=start:
                section = position
            counts[position] = self.defeat_mask(wave).bit_count() if wave is not None else int(self.step>=end)
        return self.sync_wave_panel(section,counts)

    def start(self):
        packets = self.panel_packets()
        if self.step:
            packets.extend((self.cue(845),self.cue(1151)))
        return packets

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'qinchuan-yuquan:{d.instance}'.encode())
        packets = [*self.panel_packets(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        phase = self.active_wave(self.step)
        packets.extend(self.combat_packets(phase))
        if phase is not None:
            return packets
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            return [*packets,*self.panel_packets()]
        if self.step in AREAS:
            area = self.stage['areas'][AREAS[self.step]]
            sample = d._sample()
            if not sample or sample[0][3]!=area['layer'] or not contains_row(area,sample[0][:3]):
                return packets
        return [*packets,*self.begin_lines(LINES[self.step],self.moves_for_step.get(self.step,{}))]

    def leave(self):
        return [self.cue(584),self.d._camp(())]
