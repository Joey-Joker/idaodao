"""幽夜城《醒龙之宴》，原事件 18592。"""
from copy import deepcopy
from dataclasses import replace
from math import atan2, dist

from native_dungeon_packets import build_npc_attack
from native_dungeon_units import position
from npc_protocol import build_npc_leave
from story_dialogue import WaveDialogue
from story_tianlei_dream import within


(ARRIVAL, SEAT, SPEECH, APPROACH, LIU_INVITE, LIU_FIGHT, LIU_WON, YANG_INVITE,
 YANG_FIGHT, YANG_WON, XUAN_INVITE, XUAN_FIGHT, XUAN_LOST, RETURN_SEAT, TOAST, DONE) = range(16)
FIGHTS = (LIU_FIGHT,YANG_FIGHT,XUAN_FIGHT)
SECTIONS = (1,2,3,4,5,6,7,7,8,9,9,10,10,12,13,13)
PANEL = ((2,SEAT),(3,SPEECH),(4,APPROACH),(5,LIU_INVITE),(6,LIU_FIGHT),
         (7,LIU_WON),(8,YANG_FIGHT),(9,YANG_WON),(10,XUAN_FIGHT),(11,RETURN_SEAT),
         (13,TOAST),(14,DONE))
GATES = {SEAT:'300002',APPROACH:'300003',RETURN_SEAT:'300002'}
LINES = {
    ARRIVAL:((1,691044,0),(3,690410,0),(.5,690411,0),(5,658353,7),(3,658342,0),
             (5,690353,7),(0,690356,14),(3,690372,14),(0,690359,20),
             (.5,687048,0),(8,690392,7),(3,690395,0),(11,690398,7),(3,690401,0)),
    SPEECH:((.5,691083,0),(1,690503,0),(8,690506,20),(0,690509,20),(9,690512,20),
            (0,690515,0),(11,692168,20),(2,690518,20),(0,690536,0),(12,690545,20),
            (0,690539,0),(8,690558,20),(10,692174,20),(6,690562,20),(0,690982,0),
            (9,692177,20),(.5,690566,0),(4,690569,7),(0,690584,30),(4,690589,30),
            (2,690594,20),(9,690611,30),(5,690617,20),(6,690621,30),(9,690625,20),
            (4,690639,30),(7,690642,20),(3,690646,30),(11,690656,17),(10,690660,30),
            (.5,690931,0),(3,690668,0),(4,690674,7),(3,690670,0),(9,690676,7),(3,690672,0)),
    LIU_INVITE:((8,690691,0),(2,690695,17),(3,690693,0),(4,690697,17),
                (.5,687110,0),(.5,690736,0)),
    LIU_WON:((.5,692018,0),(4,692029,37),(4,692032,0)),
    YANG_INVITE:((5,692036,30),(5,692046,0),(6,692049,30),(.5,692053,0),(.5,692060,0)),
    YANG_WON:((.5,692071,0),(2,692082,30),(5,692085,0)),
    XUAN_INVITE:((2,692098,31),(3,692106,0),(4,692109,31),(.5,692156,0),(.5,692126,0)),
    XUAN_LOST:((1,692132,0),(.5,692140,0),(4,692143,0),(10,692146,36)),
    TOAST:((.5,691085,0),(4,690868,7),(3,690874,0),(5,690871,7),(3,690876,0),(3,690884,0)),
}
MOVES = {
    ARRIVAL:{690356:{14:90002},690359:{20:90003}},
    SPEECH:{690584:{30:90013},690656:{17:90015}},
    XUAN_INVITE:{692109:{31:90014}},
}


def checkpoint(stage,step):
    return stage['areas']['300003' if LIU_INVITE <= step <= XUAN_LOST else '300002']


class YouyeBanquet(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,FIGHTS)
        self.next_attack = None
        points = dungeon.c.npcs.points
        for slot,steps in {
            9:range(XUAN_INVITE),
            17:(ARRIVAL,SEAT,SPEECH,APPROACH,LIU_INVITE),
            18:(ARRIVAL,SEAT),
            20:range(XUAN_LOST+1),
            30:range(SPEECH,XUAN_INVITE),
            31:(XUAN_INVITE,),
            36:range(XUAN_LOST,DONE+1),
            37:(LIU_WON,),
        }.items():
            points[str(slot)]['story_steps'] = steps
        if self.step > ARRIVAL:
            self.place_after_track(20,90003)
        if self.step > SPEECH:
            self.place_after_track(17,90015)
            self.place_after_track(30,90013)

    def place_after_track(self,slot,track):
        x,y,z,layer,*_ = self.stage['tracks'][str(track)][-1]
        self.d.c.npcs.points[str(slot)].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def panel_packets(self):
        step = self.step
        counts = [0]*32
        for slot,mark in PANEL:
            counts[slot-1] = int(step >= mark)
        return self.sync_wave_panel(SECTIONS[step],counts)

    def start(self):
        return [*self.panel_packets(),self.cue(691981),self.cue(692184)]

    def project_xuan(self,combatant):
        if self.step == XUAN_FIGHT and combatant.actor_id in self.d.dungeon_units:
            return replace(combatant,hp_floor=1)
        return combatant

    def spar(self,step):
        d = self.d
        if not d.dungeon_units:
            self.next_attack = None
            return []
        entry=d.c.active[0].entry_skills
        scope=(d.mall.actor,d.context['map_id'],d.c.npcs.scene,d.context['id'])
        from native_conglong_targetability import active_entry
        if entry is not None and active_entry(entry,scope,d.clock()):return []
        node, = d.dungeon_units.values()
        sample = d._sample()
        if sample is None or not node['aggro']:
            return []
        now = d.clock()
        if self.next_attack is None:
            self.next_attack = now + 2.5
            return []
        if now < self.next_attack:
            return []
        entry = d.c.active[0].entry_skills
        if entry.controlled(node['actor'],include_npc_suppression=False):
            return []
        player = sample[0]
        enemy,_ = position(node,now)
        attrs = node['row']['original_definition']['attributes']
        limit = int(attrs['nChaseRange' if step == XUAN_FIGHT else 'nAlertRange'])
        if player[3] != enemy[3] or dist(player[:3],enemy[:3]) > limit:
            return []
        hp,maximum = d.store.state.powers[0]
        amount = int(attrs['nWAIGONG_ATK_MIN'])
        if step == XUAN_FIGHT:
            # 败阵由实际交手触发，气血成长后也能在有限回合内进入原剧情。
            amount = max(amount,(maximum+7)//8)
        after = max(int(step == XUAN_FIGHT),hp-amount)
        loss = step == XUAN_FIGHT and after == 1
        proposed = deepcopy(d.store.state)
        proposed.powers[0] = after,maximum
        if loss:
            proposed.story_opening['bits'] = XUAN_LOST
        flow = (d.flow+1)&65535
        skill = self.stage['spar_skills'][str(node['row']['boss_id'])]
        packets = list(build_npc_attack(skill,node['actor'],flow,routine=0x101,
                       direction=atan2(player[1]-enemy[1],player[0]-enemy[0]),target=d.mall.actor,
                       damage=hp-after,current_hp=after,maximum_hp=maximum))
        d._commit(proposed)
        self.next_attack = now + 2.5
        d.flow = flow
        if loss:
            self.next_attack = None
            d.dungeon_units.clear()
            packets.extend((build_npc_leave(node['actor']),*self.panel_packets()))
        elif after == 0:
            self.next_attack = None
            node['aggro'] = False
            packets.extend(d._player_defeated(now=now))
        return packets

    def poll(self,combat):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step == DONE:
            return d.c.instances._leave(f'youye-banquet:{d.instance}'.encode())
        packets = [*self.panel_packets(),*combat()]
        if d.store.state.powers[0][0] <= 0:
            self.next_attack = None
            return packets
        phase = self.active_wave(step)
        packets.extend(self.combat_packets(phase))
        if phase is not None:
            return [*packets,*self.spar(step)]
        self.next_attack = None
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            return [*packets,*self.panel_packets()]
        if step in GATES:
            sample = d._sample()
            if sample is not None and within(self.stage['areas'][GATES[step]],sample[0]):
                self.advance()
                packets.extend(self.panel_packets())
            return packets
        return [*packets,*self.begin_lines(LINES[step],MOVES.get(step,{}))]

    def leave(self):
        return [self.cue(690566),self.cue(691141),self.d._camp(())]
