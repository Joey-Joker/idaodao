"""燕云《取回酬劳》，原事件 15010 的护卫与话别。"""
from copy import deepcopy
from math import dist

from native_dungeon_packets import build_unit_powers
from native_dungeon_units import position
from native_system_chat import build_system_chat
from npc_protocol import build_npc_leave
from story_dialogue import WaveDialogue
from story_yanyun_town import reached


LISTEN, AMBUSH, DEFEND = range(3)
MASK_SIZE = 1 << 14
GUARD_HP = 3121
# 护卫生命和已经击败的布点存于同一进度，重进不能补满生命或重算击败。
FAREWELL = DEFEND + MASK_SIZE * GUARD_HP
DONE = FAREWELL + 1
HIT_INTERVAL = 3
ACTIVE_ATTACKERS = 3
INTERCEPT_RADIUS = 1500
REWARD_LINES = {
    LISTEN:((7,12980,1),(5.3,12985,1),(8,13144,0),(8.3,12990,1),(11.3,12993,1),
            (2.7,12997,1),(5,13001,0),(5.4,13005,1)),
    AMBUSH:((1,13022,0),(2.8,13010,8),(3,13028,0),(1,13140,0),(1,13040,0),
            (8,13035,0),(3,13047,0),(4,13051,0)),
    FAREWELL:((4,13146,0),(1,13092,0),(3.9,13101,1),(2,13122,0),(3,13108,0)),
}


def checkpoint(stage,bits):
    return stage['ambush'] if AMBUSH <= bits < FAREWELL else stage['patron']


class YanyunReward(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,(DEFEND,))
        self.next_hit = None
        self.guard = dungeon.c.npcs.points['1']
        for row in self.waves[DEFEND]:
            dungeon.c.npcs.points[str(row['boss_id'])]['story_steps'] = (AMBUSH,)
        self.place_guard(self.active_wave(self.step) is not None)

    @property
    def step(self):
        raw = super().step
        return DEFEND + (raw-DEFEND) % MASK_SIZE if DEFEND <= raw < FAREWELL else raw

    @property
    def guard_hp(self):
        raw = super().step
        return GUARD_HP - (raw-DEFEND)//MASK_SIZE if DEFEND <= raw < FAREWELL else GUARD_HP

    def defeated(self,row,slot):
        raw = row['bits']
        if not DEFEND <= raw < FAREWELL:
            raise ValueError('当前桥段没有待击败的青龙会杀手')
        progress = DEFEND + (raw-DEFEND) % MASK_SIZE
        defeated = dict(row,bits=progress)
        super().defeated(defeated,slot)
        if defeated['bits'] == DEFEND + MASK_SIZE - 1:
            row['bits'] = FAREWELL
        else:
            row['bits'] += defeated['bits'] - progress

    def panel_packets(self):
        mask = self.defeat_mask(DEFEND)
        captain = self.stage['captain_bit']
        step = self.step
        section = 1 + int(step >= AMBUSH) + int(step >= FAREWELL)
        counts = [int(step >= AMBUSH),int(bool(mask & captain)),(mask & ~captain).bit_count(),int(step == DONE)]
        return self.sync_wave_panel(section,counts+[0]*28)

    def place_guard(self,defending):
        p = self.stage['ambush' if defending else 'patron']
        self.guard.update(x=p['x'],y=p['y'],layer=p['layer'],position={key:p[key] for key in ('x','y','z')},
                          story_hp=(self.guard_hp,GUARD_HP))
        world = self.d.c.npcs
        world.heights.pop('1',None)
        world.height_details.pop('1',None)
        if self.guard['actor'] in world.visible:
            world.visible.remove(self.guard['actor'])
            return [build_npc_leave(self.guard['actor'])]
        return []

    def start(self):
        return self.panel_packets()

    def protect(self):
        d = self.d
        if not d.dungeon_units:
            return []
        now = d.clock()
        if self.next_hit is None:
            self.next_hit = now + HIT_INTERVAL
            return []
        if now < self.next_hit:
            return []
        sample = d._sample()
        if sample is None:
            return []
        player = sample[0]
        p = self.stage['ambush']
        guard_position = p['x'],p['y'],p['z']
        attackers = []
        for unit in d.dungeon_units.values():
            if unit['hp'][0] <= 0:
                continue
            current,_ = position(unit,now)
            if unit['aggro'] and player[3] == current[3] and dist(player[:3],current[:3]) <= INTERCEPT_RADIUS:
                continue
            attackers.append((dist(current[:3],guard_position),unit['row']['boss_id'],unit))
        damage = sum(int(unit['row']['original_definition']['attributes']['nWAIGONG_ATK_MIN'])
                     for _,_,unit in sorted(attackers)[:ACTIVE_ATTACKERS])
        if damage == 0:
            self.next_hit = now + HIT_INTERVAL
            return []
        remaining = max(0,self.guard_hp-damage)
        proposed = deepcopy(d.store.state)
        if remaining:
            proposed.story_opening['bits'] += damage * MASK_SIZE
            d._commit(proposed)
            self.next_hit = now + HIT_INTERVAL
            self.guard['story_hp'] = remaining,GUARD_HP
            return [build_unit_powers(self.guard['actor'],hp=self.guard['story_hp'])]
        proposed.story_opening['bits'] = AMBUSH
        combat = proposed.travel['instance']
        combat['hp'].clear()
        combat['dead'].clear()
        d._commit(proposed)
        packets = [build_unit_powers(self.guard['actor'],hp=(0,GUARD_HP))]
        packets.extend(build_npc_leave(actor) for actor in d.dungeon_units)
        d.dungeon_units.clear()
        self.next_hit = None
        return [*packets,*self.place_guard(False),*self.panel_packets(),
                build_system_chat('丁钱重失守。重新迎战青龙会杀手。',server_time=int(d.store.wall_clock()))]

    def poll(self,combat):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step == DONE:
            return d.c.instances._leave(f'yanyun-reward:{d.instance}'.encode())
        packets = [*self.panel_packets(),*combat()]
        if d.store.state.powers[0][0] <= 0:
            return packets
        phase = self.active_wave(step)
        packets.extend(self.combat_packets(phase))
        if phase is not None:
            return [*packets,*self.protect()]
        if step == FAREWELL and self.guard['x'] != self.stage['patron']['x']:
            packets.extend(self.place_guard(False))
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            if self.step == DEFEND:
                packets.extend(self.place_guard(True))
            return [*packets,*self.panel_packets()]
        if step != AMBUSH and not reached(d,self.stage['patron']):
            return packets
        moves = {13047:self.stage['assassin_paths']} if step == AMBUSH else {}
        return [*packets,*self.begin_lines(REWARD_LINES[step],moves)]

    def leave(self):
        return [self.cue(12869),self.d._camp(())]
