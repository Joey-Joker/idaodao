"""麒麟客栈《等价交换》，原事件 12007。"""
from story_dialogue import WaveDialogue
from story_yanyun_town import reached


ARRIVE, FIGHT = range(2)
RECONCILE = FIGHT + (1 << 4) - 1
DONE = RECONCILE + 1
CHALLENGE = ((5.066,13022,6),(6,13025,0),(5.102,13028,6),(6,13031,0),(4,13034,0))
SETTLEMENT = ((1,12975,0),(5.369,12980,10),(2.35,12977,11),(4,12983,0),(1.73,12987,2))


class YanyunInn(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,(FIGHT,))
        points = dungeon.c.npcs.points
        for slot in range(3,7):
            points[str(slot)]['story_steps'] = (ARRIVE,)
        for slot in range(7,12):
            points[str(slot)]['story_steps'] = (RECONCILE,)

    def panel_packets(self):
        count = self.defeat_mask(FIGHT).bit_count()
        step = self.step
        section = 1 + int(step >= FIGHT) + int(step >= RECONCILE)
        return self.sync_wave_panel(section,[int(step >= FIGHT),count,int(step == DONE)]+[0]*29)

    def start(self):
        return self.panel_packets()

    def poll(self,combat):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step == DONE:
            return d.c.instances._leave(f'yanyun-inn:{d.instance}'.encode())
        packets = [*self.panel_packets(),*combat()]
        if d.store.state.powers[0][0] <= 0:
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
        if not reached(d,self.stage['courtyard']):
            return packets
        lines = CHALLENGE if step == ARRIVE else SETTLEMENT
        moves = {} if step == ARRIVE else {12987:self.stage['brothers_paths']}
        return [*packets,*self.begin_lines(lines,moves)]

    def leave(self):
        return [self.cue(12869),self.d._camp(())]
