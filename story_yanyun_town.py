"""燕云《义愤之举》的绝尘镇横扫与返镇事件。"""
from math import ceil

from identity_fishing_regions import contains_row
from story_dialogue import SceneTracks, WaveDialogue


CONFER, RUSH, FIGHT = range(3)
ENEMY_TOTALS = {20102124:3,20102122:10,20102123:50}
SPLIT = FIGHT + (1 << sum(ENEMY_TOTALS.values())) - 1
SWEEP_DONE = SPLIT + 1
ASSEMBLE, MARCH, RETURN_DONE = range(3)

SWEEP_LINES = {
    CONFER:((2,13057,0),(4.789,12881,8),(5,12883,0),(3.898,12885,8)),
    RUSH:((4,12909,0),(7.121,12906,8),(3,12912,0)),
    SPLIT:((.43,13018,8),(5,13021,0),(3,13025,0),(2,13028,0),(5.934,13031,8),(3,13034,0)),
}
RETURN_LINES = ((1,33464,0),(4,33545,0),(1.706,12969,2),(4,12975,0),(2.655,12972,3),
                (6.253,12978,5),(4,12981,0),(4.272,12984,6),(2.051,12987,4),(1.936,12990,8),
                (.5,33548,0))


def reached(dungeon,area):
    sample = dungeon._sample()
    return sample and sample[0][3] == area['layer'] and contains_row(area,sample[0][:3])


class YanyunSweep(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,(FIGHT,))
        self.guide = SceneTracks(dungeon,{'8':self.stage['tracks']['90002']})
        self.guide_started = None
        self.enemy_masks = dict.fromkeys(ENEMY_TOTALS,0)
        for i,enemy in enumerate(self.waves[FIGHT]):
            self.enemy_masks[enemy['template_id']] |= 1 << i

    def start(self):
        return self.panel_packets()

    def panel_packets(self):
        mask = self.defeat_mask(FIGHT)
        counts = [int(self.step >= RUSH),int(self.step >= FIGHT),
                  *((mask & bits).bit_count() for bits in self.enemy_masks.values()),int(self.step == SWEEP_DONE)]
        section = sum(self.step >= step for step in (CONFER,RUSH,FIGHT,SPLIT))
        return self.sync_wave_panel(section,counts+[0]*26)

    def poll(self,combat):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step == SWEEP_DONE:
            return d.c.instances._leave(f'yanyun-sweep:{d.instance}'.encode())
        packets = [*self.panel_packets(),*combat()]
        if d.store.state.powers[0][0] <= 0:
            return packets
        if step >= RUSH:
            if self.guide_started is None:
                self.guide_started = d.clock()
            packets.extend(self.guide.poll(d.clock()-self.guide_started))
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
        area = self.stage[{CONFER:'confer',RUSH:'rush',SPLIT:'finish'}[step]]
        if not reached(d,area):
            return packets
        if step == SPLIT and d.clock()-self.guide_started < self.guide.times['8'][-1]:
            return packets
        return [*packets,*self.begin_lines(SWEEP_LINES[step],{})]

    def leave(self):
        return [self.cue(12869),self.d._camp(())]


class YanyunReturn(WaveDialogue):
    panel_slots = (1,)

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.panel_step = None
        routes = {slot:self.stage['tracks'][path] for slot,path in self.stage['return_tracks'].items()}
        self.route = SceneTracks(dungeon,routes)
        self.duration = ceil(max(times[-1] for times in self.route.times.values()))
        self.started = None

    def start(self):
        return self._sync_panel(step=int(self.step==RETURN_DONE))

    def poll(self):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step == RETURN_DONE:
            return d.c.instances._leave(f'yanyun-return:{d.instance}'.encode())
        if d.store.state.powers[0][0] <= 0:
            return []
        if step == MARCH:
            if self.started is None:
                self.started = d.clock()
                return [self.cue(13002),*self.route.poll(0)]
            elapsed = d.clock()-self.started
            packets = self.route.poll(elapsed)
            if elapsed >= self.duration:
                self.advance()
                packets.extend(self._sync_panel(step=1))
            return packets
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            return []
        if reached(d,self.stage['assembly']):
            return self.begin_lines(RETURN_LINES,{})
        return []

    def leave(self):
        return [self.cue(33548),self.cue(12869)]
