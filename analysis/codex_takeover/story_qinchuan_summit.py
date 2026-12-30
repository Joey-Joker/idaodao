"""秦川《山巅之约》，原事件18032。"""
from uuid import uuid4

from identity_fishing_regions import contains_row
from story_dialogue import WaveDialogue


INTRO, FOLLOW_FIRST, AMBUSH_FIRST, FIRST = range(4)
FOLLOW_SECOND = FIRST+(1<<8)-1
AMBUSH_SECOND, SECOND = range(FOLLOW_SECOND+1,FOLLOW_SECOND+3)
FOLLOW_THIRD = SECOND+(1<<12)-1
CHALLENGE, BOSS, APPEAL, WATCH, FAREWELL, EPILOGUE, DONE = range(FOLLOW_THIRD+1,FOLLOW_THIRD+8)
WAVES = (FIRST,SECOND,BOSS)
AREAS = {INTRO:'300857',AMBUSH_FIRST:'300858',AMBUSH_SECOND:'300859',
         CHALLENGE:'300860',WATCH:'300861',EPILOGUE:'300862'}
LINES = {
    INTRO:((2,68,0),(2,2067,0),(2,2075,0),(5,1513,0),(3,1520,3),(15,1526,1),
           (1,1666,3),(3,1538,0),(5,1544,1),(7,1550,3),(3,1556,1),(7,1562,0),
           (10,1568,1),(5,1574,3),(9,1580,1),(1,1586,1),(1,1592,2),(1,1654,0)),
    FOLLOW_FIRST:((2,1606,0),(1,1616,3),(1,1624,0),(3,1630,3),(6,1636,3),(1,1654,0)),
    AMBUSH_FIRST:((0,0,0),),
    FOLLOW_SECOND:((0,0,0),),
    AMBUSH_SECOND:((0,0,0),),
    FOLLOW_THIRD:((0,0,0),),
    CHALLENGE:((2,566,0),(2,575,0),(6,1721,0),(2,610,0),(4,603,1204),
               (4,618,3),(1,2161,0),(1,1743,0)),
    APPEAL:((2,1773,0),(2,1791,0),(1,669,1214),(6,678,1205),(3,685,1214),
            (1,696,0),(5,703,1214),(2,712,1205),(1,2103,0),(2,722,0),
            (3,731,1214),(1,738,0),(2,743,0)),
    WATCH:((2,1906,0),(5,1916,1208),(5,1932,1207),(16,1938,1208),(1,2126,1207),
           (9,1946,1207),(12,1952,1208),(11,1960,1207),(8,1968,1208),(2,2007,0),
           (1,2012,0),(3,2017,1206)),
    FAREWELL:((1,844,0),(2,872,1207),(12,883,1208),(2,891,1206),(1,895,1207),
              (1,900,0),(4,908,1206),(4,919,1207),(6,926,1206),(5,937,1206),
              (14,960,1206),(5,967,1207),(2,2153,0),(4,1258,1206),(5,1265,0),
              (2,1270,0),(3,1283,0),(2,1289,0)),
    EPILOGUE:((2,2121,0),(4,1296,0),(5,2157,0),(1,1345,0)),
}
MOVES = {
    INTRO:{1586:{1:90148,2:90149}},
    FOLLOW_FIRST:{1636:{3:90152}},
    AMBUSH_FIRST:{0:{slot:90154+slot-1184 for slot in range(1184,1192)}},
    FOLLOW_SECOND:{0:{3:90162}},
    FOLLOW_THIRD:{0:{3:90163}},
    CHALLENGE:{575:{1204:90164},1721:{3:90165}},
    APPEAL:{1773:{1205:90166},731:{1213:90167,1205:90168},743:{1214:90169}},
    WATCH:{2017:{1206:90170}},
    FAREWELL:{844:{1207:90171}},
}


def checkpoint(stage,step):
    if step>=EPILOGUE:
        return stage['areas']['300862']
    if step>=WATCH:
        return stage['areas']['300861']
    if step>=CHALLENGE:
        return stage['areas']['300860']
    if step>=AMBUSH_SECOND:
        return stage['areas']['300859']
    if step>=AMBUSH_FIRST:
        return stage['areas']['300858']
    return stage['areas']['300857']


class SummitStory(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,WAVES)
        points = dungeon.c.npcs.points
        visible = {1:(INTRO,),2:(INTRO,),3:(INTRO,FOLLOW_FIRST,AMBUSH_FIRST,FOLLOW_SECOND,FOLLOW_THIRD,CHALLENGE),
                   1204:(CHALLENGE,),1205:(APPEAL,),1213:(APPEAL,),1214:(APPEAL,),
                   1206:(WATCH,FAREWELL),1207:(WATCH,FAREWELL),1208:(WATCH,FAREWELL),1209:(EPILOGUE,)}
        visible.update((slot,(AMBUSH_FIRST,)) for slot in range(1184,1192))
        for slot,steps in visible.items():
            points[str(slot)]['story_steps'] = steps
        guide_track = {AMBUSH_FIRST:(90152,-1),FOLLOW_SECOND:(90162,0),
                       FOLLOW_THIRD:(90163,0),CHALLENGE:(90165,0)}.get(self.step)
        if guide_track:
            track,end = guide_track
            x,y,z,layer,*_ = self.stage['tracks'][str(track)][end]
            points['3'].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))
        if self.step==FAREWELL:
            x,y,z,layer,*_ = self.stage['tracks']['90170'][-1]
            points['1206'].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def panel_packets(self):
        mask = self.defeat_mask(SECOND)
        counts = [0,int(self.step>=FIRST),self.defeat_mask(FIRST).bit_count(),int(self.step>=SECOND),
                  (mask&1023).bit_count(),(mask>>10).bit_count(),0,int(self.step>=BOSS),
                  self.defeat_mask(BOSS).bit_count(),int(self.step>=FAREWELL)]+[0]*22
        steps = (FOLLOW_FIRST,FIRST,FOLLOW_SECOND,SECOND,FOLLOW_THIRD,BOSS,APPEAL)
        section = max(1,sum(self.step>=step for step in steps)) if self.step<FAREWELL else 9
        if self.step==INTRO:
            section = 8
        return self.sync_wave_panel(section,counts)

    def start(self):
        return self.panel_packets()

    def cut(self,area):
        d = self.d
        instances = d.c.instances
        target = dict(d.context['location'],x=area['x'],y=area['y'],z=0,layer=area['layer'])
        token,context = instances._reservation(self.spec.plane,target,uuid4().bytes)
        context['origin'] = dict(d.context['origin'])
        packets = [self.cue(1886),*instances._leave_designer()]
        return d.c.travel.change_instance(target,context,token,packets,replace_instance=True)

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'qinchuan-summit:{d.instance}'.encode())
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
            if self.step in (WATCH,EPILOGUE):
                landing = d.context['location']
                if (landing['x'],landing['y'],landing['layer'])!=(area['x'],area['y'],area['layer']):
                    return [*packets,*self.cut(area)]
            sample = d._sample()
            if not sample or sample[0][3]!=area['layer'] or not contains_row(area,sample[0][:3]):
                return packets
        return [*packets,*self.begin_lines(LINES[self.step],MOVES.get(self.step,{}))]

    def leave(self):
        return [self.cue(1323),self.d._camp(())]
