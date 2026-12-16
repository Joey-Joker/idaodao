"""杭州东郊《扑朔迷离》，原事件 18948。"""
from native_system_chat import build_system_chat
from story_dialogue import WaveDialogue
from story_tianlei_dream import change_view, within


PREVIEW, FOLLOW, FIRST, SECOND, DONE = range(5)
GATES = {PREVIEW:'300009',FOLLOW:'300008',FIRST:'300004',SECOND:'300005'}
LINES = {
    PREVIEW:((.5,788745,0),(5,794387,0),(.5,694081,0)),
    FIRST:((0,798176,0),(0,794450,0),(5,794334,0),(5,794341,6),
           (5,794348,0),(1,794352,6),(5,794357,0),(8,794361,6),
           (4,794366,0),(9,794370,6),(1,794375,0),(.5,798121,0),
           (0,694615,0),(3,794169,6),(5,794174,0),(8,794178,6),
           (8,794183,0),(9,794187,6),(1,794192,0),(0,794459,0),
           (5,794199,6),(6,794204,0),(12,794208,6),(0,794462,0),
           (2,794213,0),(7,794217,6),(16,794472,6),(.5,798111,0),
           (7,798117,0),(3,794226,6),(3,794231,0),(6,794235,6),
           (15,794479,0)),
    SECOND:((0,798179,0),(4,798249,0),(6,798254,6),(3,798259,0),
            (2,798264,6),(0,798304,0),(8,794135,6),(1,794140,0),
            (.5,798313,0),(3,794147,0)),
}
MOVES = {794352:{6:90005},794169:{6:90004},794479:{6:90010}}


def checkpoint(stage, step):
    return stage['areas'][GATES[step]]


class HangzhouPuzzle(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        points = dungeon.c.npcs.points
        for slot in ('4','5','6','13','14'):
            points[slot]['story_steps'] = (FIRST,SECOND)
        points['8']['story_steps'] = (PREVIEW,FOLLOW)
        self.follow_started = False
        if self.step==SECOND:
            x,y,z,layer,*_ = self.stage['tracks']['90010'][-1]
            points['6'].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def hint(self):
        names = {PREVIEW:'到前方调查铁积木的线索',FOLLOW:'跟上杨绵绵',SECOND:'上前询问如何寻找铁积木'}
        name = names.get(self.step)
        if name is None:
            return []
        p = checkpoint(self.stage,self.step)
        message = f"【扑朔迷离】{name}（{round(p['x']/100)}，{round(p['y']/100)}）。"
        return [build_system_chat(message,server_time=int(self.d.store.wall_clock()))]

    def start(self):
        packets = [*self._panel_packets(None,None,[0]*32),self.cue(793985),self.cue(794026)]
        if self.step==PREVIEW:
            packets.append(self.cue(798274))
        return [*packets,*self.hint()]

    def follow(self,sample):
        if not self.follow_started:
            if sample is None or not within(checkpoint(self.stage,FOLLOW),sample[0]):
                return []
            packets = self.begin_lines(((0,798301,0),),{798301:{8:90008}})
            self.follow_started = bool(packets)
            return packets
        if sample is None or not within(self.stage['areas']['300007'],sample[0]):
            return []
        self.advance()
        return []

    def poll(self):
        d,step = self.d,self.step
        if d.store.state.travel['pending'] or d.store.state.powers[0][0]<=0:
            return []
        if step==DONE:
            return d.c.instances._leave(f'hangzhou-puzzle:{d.instance}'.encode())
        if self.next_line:
            deadline = self.next_line
            due = self.play_due()
            if due is not None:
                return due
            if step!=FOLLOW:
                self.next_line = deadline
                self.advance()
                self.next_line = 0
                return self.hint()
            self.next_line = 0
        spot = checkpoint(self.stage,step)
        if step==FIRST and d.context['location']['layer']!=spot['layer']:
            return change_view(d,spot,self.cue(798165),(self.cue(699289),))
        sample = d._sample()
        if step==FOLLOW:
            return self.follow(sample)
        if sample is None or not within(spot,sample[0]):
            return []
        return self.begin_lines(LINES[step],MOVES if step==FIRST else {})

    def leave(self):
        return [self.cue(699289)]

