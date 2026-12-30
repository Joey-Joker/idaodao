"""天泪《步云登月》，原事件 18583。"""
from math import dist

import entity_protocol as wire
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import WaveDialogue
from story_tianlei_dream import change_view, within


INVITE, TALK, INCENSE, WAIT, SEEK, MEMORY, ASK, WAKE, COOPERATE, EPILOGUE, DONE = range(11)
AREAS = {INVITE:'room',INCENSE:'incense_area',SEEK:'question',COOPERATE:'cooperate'}
SECTIONS = (1,2,3,3,4,5,6,7,8,9,9)
VIEWS = {SEEK:'dream_landing',MEMORY:'memory_landing',ASK:'dream_landing',WAKE:'room'}
FADE = {SEEK:673296,MEMORY:672965,ASK:673175,WAKE:672933}
LINES = {
    INVITE:((4,672179,0),(3,672183,2),(4,672188,0)),
    TALK:((4,672191,2),(6,672194,0),(3,672197,2),(4,672200,0),(9,672203,2),
          (8,672207,2),(10,672210,0),(6,672213,2),(9,672216,0),(2,672219,2),
          (6,672222,0),(2,672225,2)),
    INCENSE:((0,0,0),),
    WAIT:((4,673294,0),),
    SEEK:((5,672953,0),(7,672960,3)),
    MEMORY:((1,672976,0),(3,672982,5),(2,672987,4),(4,672991,5),(3,672995,4),
            (7,673003,5),(4,673007,4),(2,673011,5),(8,673015,4),(13,673019,5),
            (6,673023,4),(6,673027,5),(2,673031,4),(13,673038,5),(3,673162,4),
            (9,673167,5),(2,673171,4),(1,673178,0)),
    ASK:((12,673189,3),(6,673200,0),(2,673203,3),(4,673208,0),(18,673211,3),
         (1,673228,0),(1,673269,0),(6,673215,0),(6,673218,0),(6,673251,0),
         (2,672884,3),(1,673272,0),(9,672888,0),(10,672891,3),(2,672895,0),
         (15,672898,3),(2,672902,0),(2,672905,3),(4,672909,0),(2,672912,3),
         (2,672916,0),(10,672919,3),(2,672923,0),(6,672926,3),(3,672930,0)),
    WAKE:((2,672612,6),(5,672618,0),(9,672621,6),(6,672642,11),(2,672031,0),
          (12,672033,11),(2,672037,0)),
    COOPERATE:((0,0,0),),
    EPILOGUE:((11,672040,11),(5,672056,10),(6,672060,7),(12,672064,11),
              (3,672068,10),(7,672072,9),(9,672076,11),(10,672083,11),(5,672080,0),
              (10,672087,11),(4,672091,9),(3,672095,11),(2,672099,0),(7,672102,8),
              (2,672106,6),(19,672110,11),(5,672114,0)),
}
ROOM_ACTORS = {11:90008,12:90009,13:90010,9:90011,10:90012,7:90013,8:90014}
MOVES = {INVITE:{672179:{2:90002}},TALK:{672225:{2:90003}},SEEK:{672960:{3:90004}},
         MEMORY:{673003:{4:90005},673007:{4:90006}},
         ASK:{673189:{3:90007},673203:{3:90016},673228:{3:90018}},
         WAKE:{672642:{k:ROOM_ACTORS[k] for k in (11,12,13)},672037:{k:ROOM_ACTORS[k] for k in (7,8,9,10)}},
         EPILOGUE:{672087:{6:90015}}}


def checkpoint(stage,step):
    return stage[VIEWS.get(step,'room')]


class TianleiBuyun(WaveDialogue,CollectingDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.incense = self.create_entity(StoryObject(**self.stage['incense']))
        self.view = min(('room','dream_landing','memory_landing'),key=self.distance_to)
        points = dungeon.c.npcs.points
        for slot,steps in {2:(INVITE,TALK,INCENSE,WAIT),3:(SEEK,ASK),4:(MEMORY,),5:(MEMORY,),
                           6:(WAKE,COOPERATE,EPILOGUE)}.items():
            points[str(slot)]['story_steps'] = steps
        for slot,path in ROOM_ACTORS.items():
            points[str(slot)]['story_steps'] = WAKE,COOPERATE,EPILOGUE
            if self.step >= COOPERATE:
                self.place_actor(slot,path)
        if self.step in (TALK,INCENSE,WAIT):
            self.place_actor(2,90002 if self.step==TALK else 90003)
        if self.step == ASK:
            self.place_actor(3,90004)

    def place_actor(self,slot,path):
        x,y,z,layer,*_ = self.stage['tracks'][str(path)][-1]
        self.d.c.npcs.points[str(slot)].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def distance_to(self,view):
        p = self.d.context['location']
        landing = self.stage[view]
        return dist((p['x'],p['y']),(landing['x'],landing['y']))

    def panel_packets(self):
        step = self.step
        counts = [0]*32
        for slot,following in ((2,TALK),(3,INCENSE),(5,SEEK),(6,MEMORY),(7,ASK),
                               (8,WAKE),(9,COOPERATE),(10,EPILOGUE),(11,DONE)):
            counts[slot-1] = int(step >= following)
        return self.sync_wave_panel(SECTIONS[step],counts)

    def start(self):
        packets = [*self.panel_packets(),self.cue(651430)]
        if self.view == 'memory_landing':
            return [*packets,self.cue(672965)]
        if self.view == 'dream_landing':
            return [*packets,self.cue(673181 if self.step==ASK else 671770),self.cue(673265)]
        packets.append(wire.build_enter(self.incense))
        if self.step >= WAKE:
            return [*packets,self.cue(672936),self.cue(672609)]
        return [*packets,self.cue(651435)]

    def poll(self):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step == DONE:
            return d.c.instances._leave(f'tianlei-buyun:{d.instance}'.encode())
        if d.store.state.powers[0][0] <= 0:
            return []
        if step in VIEWS and VIEWS[step] != self.view:
            depart = [wire.build_leave(self.incense.actor)] if self.view == 'room' else []
            return change_view(d,checkpoint(self.stage,step),self.cue(FADE[step]),depart)
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            return [] if self.step in VIEWS else self.panel_packets()
        if step in AREAS:
            sample = d._sample()
            if sample is None or not within(self.stage[AREAS[step]],sample[0]):
                return []
        return self.begin_lines(LINES[step],MOVES.get(step,{}))

    def leave(self):
        packets = [self.cue(673178),self.cue(648909)]
        if self.view == 'room':
            packets.append(wire.build_leave(self.incense.actor))
        return packets
