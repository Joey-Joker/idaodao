"""燕云《黄雀在后》，原事件 15011。"""
from dataclasses import replace

from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_packets import build_unit_powers
from native_dungeon_runtime import actor_id
from story_dialogue import WaveDialogue
from story_yanyun_town import reached


RALLY, APPROACH, BATTLE = range(3)
INTERROGATE = BATTLE + (1 << 4) - 1
SEARCH, DONE = range(INTERROGATE + 1, INTERROGATE + 3)
ARRAY_MARK = 2451
MARK_INSTANCE = 1
LINES = {
    RALLY:((1.5,12869,0),(5,13132,16),(1,13329,16)),
    APPROACH:((1.8,13022,0),(4,13301,1897),(2,13308,0),(1,13162,0)),
    INTERROGATE:((3,13191,0),(5,13186,1897),(4,13195,0)),
    SEARCH:((2,13199,1883),(1.8,13204,0),(3,13213,0),(14.6,13217,1883),
            (3,13224,0),(4.1,13235,1884),(11,13241,1883),(2,13315,0),
            (3,13269,0),(1,13262,0),(1,13319,0)),
}


class YanyunValley(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,(BATTLE,))
        points = dungeon.c.npcs.points
        for row in self.waves[BATTLE]:
            points[str(row['boss_id'])]['story_steps'] = (APPROACH,)
        points['1897']['story_steps'] = APPROACH,INTERROGATE
        points['1883']['story_steps'] = points['1884']['story_steps'] = (SEARCH,)
        self.published_mark = None
        self.player_hp = dungeon.store.state.powers[0][0]

    def array_eye(self):
        if self.active_wave(self.step) is None:
            return None
        mask = self.defeat_mask(BATTLE)
        for i,row in enumerate(self.waves[BATTLE]):
            if not mask & (1 << i):
                return actor_id(self.d.instance,row['boss_id'])
        raise ValueError('风飞谷战斗仍在进行，但全部阵眼均已击败')

    def project_guard(self,combatant):
        if (combatant.actor_id in self.d.dungeon_units and self.active_wave(self.step) is not None
                and combatant.actor_id != self.array_eye()):
            return replace(combatant,hp_floor=combatant.hp,dingli_locked=True)
        return combatant

    def reflect(self,proposed,plan):
        if plan['target'] == self.array_eye() or not plan['incoming_damage']:
            return
        hp,maximum = proposed.powers[0]
        proposed.powers[0] = max(0,hp-plan['incoming_damage']),maximum

    def mark_packets(self,next_mark):
        previous = self.published_mark
        if previous == next_mark:
            return []
        self.published_mark = next_mark
        packets = [build_buff_remove(previous,ARRAY_MARK,MARK_INSTANCE)] if previous else []
        if next_mark:
            packets.extend((build_buff_add(next_mark,ARRAY_MARK,next_mark,MARK_INSTANCE,0,run_forever=True),
                            self.cue(13326,next_mark)))
        return packets

    def reflected_health(self):
        d = self.d
        hp = d.store.state.powers[0]
        previous,self.player_hp = self.player_hp,hp[0]
        if hp[0] >= previous:
            return []
        packets = [build_unit_powers(d.mall.actor,hp=hp)]
        if hp[0] == 0 and d.dead_at is None:
            packets.extend(d._player_defeated())
        return packets

    def panel_packets(self):
        step = self.step
        section = 1 + int(step >= BATTLE) + int(step >= SEARCH)
        counts = [int(step >= BATTLE),self.defeat_mask(BATTLE).bit_count(),int(step == DONE)]
        return self.sync_wave_panel(section,counts+[0]*29)

    def start(self):
        return [*self.panel_packets(),self.cue(13305)]

    def poll(self,combat):
        d, step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step == DONE:
            return d.c.instances._leave(f'yanyun-valley:{d.instance}'.encode())
        packets = [*self.panel_packets(),*self.reflected_health(),*combat()]
        if d.store.state.powers[0][0] <= 0:
            return packets
        phase = self.active_wave(step)
        packets.extend(self.combat_packets(phase))
        marked = self.array_eye()
        packets.extend(self.mark_packets(marked if marked in d.dungeon_units else None))
        if phase is not None:
            return packets
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            return [*packets,*self.panel_packets()]
        if not reached(d,self.stage['muster' if step == RALLY else 'valley']):
            return packets
        moves = {}
        if step == RALLY:
            moves[13329] = self.stage['charge']
        elif step == APPROACH:
            moves[13301] = self.stage['advance_guard']
        return [*packets,*self.begin_lines(LINES[step],moves)]

    def leave(self):
        return [*self.mark_packets(None),self.cue(12869),self.d._camp(())]
