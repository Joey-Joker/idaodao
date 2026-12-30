"""开封《叫阵寨中》，原居士林事件16405。"""
from story_dialogue import WaveDialogue


CHALLENGE = (1 << 10) - 1
DONE = CHALLENGE + 1


class Stockade(WaveDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec, (0,))
        self.answered = self.step != 0

    def start(self):
        counts = [0] * 32
        counts[0] = self.defeat_mask(0).bit_count()
        return self.sync_wave_panel(1, counts)

    def poll(self, combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step == DONE:
            return d.c.instances._leave(f'stockade:{d.instance}'.encode())
        packets = [*self.start(), *combat()]
        if d.store.state.powers[0][0] <= 0:
            return packets
        phase = self.active_wave(self.step)
        packets.extend(self.combat_packets(phase))
        if phase is not None:
            if not self.answered and d.dungeon_units:
                monk = next(actor for actor, node in d.dungeon_units.items() if node['row']['boss_id'] == 388)
                packets.append(self.cue(108, monk))
                self.answered = True
            return packets
        if not self.next_line:
            return [*packets, *self.begin_lines(((6, 112, 0), (8, 118, 0), (3, 121, 0)), {})]
        due = self.play_due()
        if due is not None:
            return [*packets, *due]
        self.advance()
        return packets

    def leave(self):
        return [self.d._camp(())]
