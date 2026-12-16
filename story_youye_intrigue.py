"""幽夜城《暗战从龙》，原事件 18595。"""
from copy import deepcopy

from native_system_chat import build_system_chat
from story_dialogue import WaveDialogue
from story_tianlei_dream import change_view, within


ARRIVAL, HISTORY, RETELLING, INVITATION, RITE, DONE = range(6)
ARRIVAL_LINES = ((3,658354,0),(0,658356,0),(3.1,658352,4),(9,658404,0),
                 (6,658366,5),(8.8,658373,4),(7.5,658370,0))
HISTORY_START = ((4.3,658378,4),(3,658382,0),(6.1,658385,4),(6.2,658389,0),
                 (2.1,658392,4),(12.3,658555,4),(6.2,658562,0))
HISTORY_END = ((5,658572,0),(12,658575,4),(13.9,658579,5),(9,658583,4),
               (3,658587,0),(11.9,658590,4))
VISITOR_LINES = ((6,658828,0),(16.1,658842,4),(6.2,658878,0),(8,658846,4),
                 (3,658882,0),(5,696691,0))
CONGLONG_LINES = ((4.7,658827,0),(2,658888,4),(10.6,658918,0),(6.5,658921,0),
                  (7.4,658894,4),(3,658915,0),(3,658898,5))
RITE_LINES = ((.5,33504,0),(5,658683,0),(10.4,692081,0),(5.9,692045,0),
              (8.1,692046,0),(3,692047,0),(3.7,692048,0),(3,692049,0),
              (3,692037,0),(3,692050,0),(4.4,692051,0),(3,692052,0),
              (16.8,692053,0),(5,692054,0),(5,658727,0))


def checkpoint(stage,step):
    return stage['rite'] if step>=RITE else stage['meeting']


class YouyeIntrigue(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.disciple = dungeon.c.role['career']==10
        self.movie_started = False
        points = dungeon.c.npcs.points
        points['4']['story_steps'] = points['5']['story_steps'] = range(RITE)
        for slot in ('6','12','13','14','15'):
            points[slot]['story_steps'] = (RITE,)
        if HISTORY <= self.step < RITE:
            for slot,track in (('4','90002'),('5','90003')):
                x,y,z,layer,*_ = self.stage['tracks'][track][-1]
                points[slot].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def panel_packets(self):
        step = self.step
        counts = [int(step>=HISTORY),int(step>=INVITATION),int(step>=RITE),int(self.disciple and step==DONE)]
        section = 1+int(step>=HISTORY)+int(step>=INVITATION)+int(self.disciple and step>=RITE)
        return self.sync_wave_panel(section,counts+[0]*28)

    def start(self):
        packets = [*self.panel_packets(),self.cue(690603)]
        if self.step==RITE:
            packets.extend((self.cue(658910),self.cue(658751)))
        return packets

    def change_room(self):
        return change_view(self.d,self.stage['rite'],self.cue(658910),(self.cue(658751),))

    def poll(self):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step==DONE:
            return d.c.instances._leave(f'youye-intrigue:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            if step==INVITATION and not self.disciple:
                state = deepcopy(d.store.state)
                state.story_opening['bits'] = DONE
                state.travel['instance']['phase'] = 'complete'
                d.store._commit(state)
                self.next_line = 0
            else:
                self.advance()
                if step==INVITATION:
                    return self.change_room()
            return self.panel_packets()
        if step==ARRIVAL:
            sample = d._sample()
            if sample is None or not within(self.stage['meeting'],sample[0]):
                return []
            return self.begin_lines(ARRIVAL_LINES,{658352:{4:90002},658366:{5:90003}})
        if step==HISTORY:
            return self.begin_lines(HISTORY_START,{})
        world = d.c.npcs
        if step==RETELLING:
            if not self.movie_started:
                self.movie_started = True
                world.talking = None
                hint = build_system_chat('影片结束后，与从龙·玄交谈，继续听她讲述。',
                                         server_time=int(d.store.wall_clock()))
                return [self.cue(658568),hint]
            xuan = world.points['4']['actor']
            if world.talking!=xuan or not world.interaction_point(xuan):
                return []
            return self.begin_lines(HISTORY_END,{})
        if step==INVITATION:
            return self.begin_lines(CONGLONG_LINES if self.disciple else VISITOR_LINES,{})
        if d.context['location']['x'] != self.stage['rite']['x']:
            return self.change_room()
        tian = world.points['6']['actor']
        if world.talking!=tian or not world.interaction_point(tian):
            return []
        return self.begin_lines(RITE_LINES,{})

    def leave(self):
        return [self.cue(652744)]
