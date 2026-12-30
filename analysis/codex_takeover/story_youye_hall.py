"""幽夜城《终得一见》，原事件 18590。"""
from story_dialogue import WaveDialogue
from story_yanyun_town import reached


INTRO, HALL, COURT, FORGE, DONE = range(5)
CONGLONG_INTRO = ((3,13019,0),(4.2,13022,2),(3.8,13025,0),(10.7,13168,2),(9,13034,0),
                  (3.7,13169,2),(9.1,13040,0),(9.5,13046,0),(13.7,13171,2),(13.8,13172,2),
                  (7.7,13173,2),(9,13064,0),(5.6,13174,2),(5.4,13071,0),(5.1,13175,2),
                  (2.5,13077,0),(1.1,13184,2))
VISITOR_INTRO = ((4.7,13089,0),(8.5,13177,2),(10.6,13095,0),(3.7,13178,2),(9.1,13101,0),
                 (9.5,13104,0),(13.7,13179,2),(13.8,13180,2),(7.7,13181,2),(9,652878,0),
                 (5.6,13182,2),(5.4,652880,0),(5.1,13183,2),(2.5,13128,0),(1.1,13184,2))
LINES = {
    HALL:((0,692238,0),(1,692043,0),(0,692054,0),(8.1,692050,4),(.5,692057,0),
          (3.4,692065,0),(15,692068,4),(4.5,692072,0),(8.2,692075,4),(1,692079,0),(1.1,692082,4)),
    COURT:((1,692165,0),(9.4,692168,5),(5.5,692172,0),(9.3,692175,5)),
    FORGE:((1.8,692113,0),(5.5,692119,0),(12.7,692122,6),(6.9,692126,0),(.5,692128,0),
           (12.3,692133,6),(10,692137,6),(1.1,692141,0),(13.7,692144,6),(1.2,692148,0),
           (4.8,13202,3),(10.2,13205,6),(2.9,690362,0),(5,658275,0)),
}
MOVES = {INTRO:{13184:{2:90004}},HALL:{692082:{4:90008}},
         COURT:{692175:{5:90009}},FORGE:{692148:{3:90010}}}


class YouyeHall(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        for slot,step in ((2,INTRO),(4,HALL),(5,COURT),(6,FORGE),(3,FORGE)):
            dungeon.c.npcs.points[str(slot)]['story_steps'] = (step,)

    def panel_packets(self):
        section = min(self.step+1,4)
        counts = [0]*32
        counts[5] = int(self.step==DONE)
        return self.sync_wave_panel(section,counts)

    def start(self):
        packets = [*self.panel_packets(),self.cue(12973)]
        if self.step == HALL:
            packets.append(self.cue(692234))
        return packets

    def poll(self):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step == DONE:
            return d.c.instances._leave(f'youye-hall:{d.instance}'.encode())
        if d.store.state.powers[0][0] <= 0:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            packets = self.panel_packets()
            if step == INTRO:
                packets.append(self.cue(692234))
            return packets
        if step != INTRO and not reached(d,self.stage['stations'][step]):
            return []
        if step == INTRO:
            sequence = CONGLONG_INTRO if d.c.role['career']==10 else VISITOR_INTRO
        else:
            sequence = LINES[step]
        return self.begin_lines(sequence,MOVES[step])

    def leave(self):
        return [self.cue(692238),self.cue(692270)]
