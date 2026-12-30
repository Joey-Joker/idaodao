"""开封《奇书所在》，原皇城事件16410。"""
from story_dialogue import WaveDialogue


OPENING, FIRST = range(2)
FOLLOW = FIRST+(1<<12)-1
SECOND = FOLLOW+1
LEAP = SECOND+(1<<12)-1
DUEL, MOVIE, DONE = range(LEAP+1,LEAP+4)
WAVES = (FIRST,SECOND,DUEL)
LINES = {
    OPENING:((2,272,0),(1,1560,0),(1,3811,0),(2.6,125,468),(6,137,0),(5,143,468),(6,153,0),(1,268,0)),
    FOLLOW:((0,0,0),), LEAP:((0,0,0),),
}
MOVES = {FOLLOW:{0:{468:90016}}, LEAP:{0:{468:90017}}}


def reentry(stage, step):
    if step >= LEAP:
        return stage['tracks']['90017'][-1][:4]
    if step >= SECOND:
        return stage['battle_waves'][1][0][2:4]+[0,stage['battle_waves'][1][0][4]]
    return stage['tracks']['90016'][0][:4]


class KaifengPalace(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,WAVES)
        commander = dungeon.c.npcs.points['468']
        commander['story_steps'] = (OPENING,FOLLOW,LEAP)
        if self.step>=LEAP:
            x,y,z,layer,*_ = self.stage['tracks']['90017'][0]
            commander.update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def panel_packets(self):
        counts = [self.defeat_mask(wave).bit_count() for wave in WAVES]+[0]*29
        section = 1 if self.step<SECOND else 2 if self.step<DUEL else 3
        return self.sync_wave_panel(section,counts)

    def start(self):
        packets = self.panel_packets()
        return [*packets,self.cue(1560),self.cue(3811),self.cue(93)] if self.step else packets

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'kaifeng-palace:{d.instance}'.encode())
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
        if self.step==MOVIE:
            return [*packets,*self.begin_lines(((self.stage['movie_seconds'],3746,0),),{})]
        return [*packets,*self.begin_lines(LINES[self.step],MOVES.get(self.step,{}))]

    def leave(self):
        return [self.cue(93),self.cue(3823),self.d._camp(())]
