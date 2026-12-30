"""秦川《药谷龙踪》，原事件18034。"""
from identity_fishing_regions import contains_row
from story_dialogue import WaveDialogue


MEET, ASSASSIN, CHASE, AMBUSH = range(4)
CHASE_AGAIN = AMBUSH + (1 << 26) - 1
CONFRONT = CHASE_AGAIN + 1
BOSSES = CONFRONT + 1
AFTERMATH = BOSSES + (1 << 2) - 1
FAREWELL, DONE = AFTERMATH + 1, AFTERMATH + 2
WAVES = (ASSASSIN, AMBUSH, BOSSES)
SECTIONS = (MEET, ASSASSIN, CHASE, AMBUSH, CHASE_AGAIN, CONFRONT)
LINES = {
    MEET:((4,170,1129),(1,187,0),(2,207,0),(4,231,1130),(4,237,0),(1,249,1129),
          (3,259,0),(3,283,0),(5,291,1129),(6,299,1130),(1,307,0)),
    CHASE:((5,835,0),(2,859,0),(1,845,0),(2,1759,0),(5,1769,0),(3,1787,0)),
    CHASE_AGAIN:((5,1615,0),(2,1627,0),(1,1718,0)),
    CONFRONT:((1,2693,0),(4,1825,1174),(4,1833,1174),(3,1841,1174),(3,1849,1174),(1,1867,0)),
    AFTERMATH:((4,2641,0),(1,2651,0),(1,2168,0),(3,2677,1176),(1,2131,0)),
    FAREWELL:((3,2074,0),),
}
AREA_SLOTS = {CHASE:'chase', CHASE_AGAIN:'ridge', CONFRONT:'bosses'}


def checkpoint(stage, step):
    for threshold, key in ((CONFRONT,'bosses'),(CHASE_AGAIN,'ridge'),(CHASE,'chase')):
        if step >= threshold:
            return stage[key]
    return stage['areas']['300844']


class QinDragon(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,WAVES)
        points = dungeon.c.npcs.points
        for slot, steps in {1129:(MEET,),1130:(MEET,),1168:(CHASE,AMBUSH),
                            1174:(CONFRONT,),1176:(AFTERMATH,)}.items():
            points[str(slot)]['story_steps'] = steps

    def panel_packets(self):
        mask = self.defeat_mask(AMBUSH)
        boss = self.defeat_mask(BOSSES)
        counts = [int(self.step>=ASSASSIN),self.defeat_mask(ASSASSIN),int(self.step>=AMBUSH),
                  (mask & 0x7fff).bit_count(),((mask >> 15) & 0xff).bit_count(),(mask >> 23).bit_count(),
                  int(self.step>=CONFRONT),boss & 1,boss >> 1]+[0]*23
        return self.sync_wave_panel(sum(self.step>=step for step in SECTIONS),counts)

    def start(self):
        return [*self.panel_packets(),self.cue(1346)]

    def poll(self,combat):
        d = self.d
        step = self.step
        if d.store.state.travel['pending']:
            return []
        if step == DONE:
            return d.c.instances._leave(f'qinchuan-dragon:{d.instance}'.encode())
        packets = [*self.panel_packets(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        phase = self.active_wave(step)
        packets.extend(self.combat_packets(phase))
        if phase is not None:
            return packets
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            return [*packets,*self.panel_packets()]
        area = self.stage['areas']['300844'] if step==MEET else self.stage.get(AREA_SLOTS.get(step))
        if area:
            sample = d._sample()
            if not sample or sample[0][3]!=area['layer'] or not contains_row(area,sample[0][:3]):
                return packets
        moves = {299:{1130:90001},307:{1129:90002}} if step==MEET else {2168:{1176:90020}} if step==AFTERMATH else {}
        return [*packets,*self.begin_lines(LINES[step],moves)]

    def leave(self):
        return [self.cue(83),self.d._camp(())]
