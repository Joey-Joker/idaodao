"""幽夜城《暗夜墓场》，原事件 18594。"""
from copy import deepcopy
from dataclasses import replace
from math import atan2, dist

from native_dungeon_packets import build_npc_attack
from native_dungeon_units import position
from npc_protocol import build_npc_leave
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import WaveDialogue
from story_tianlei_dream import within


ARRIVAL, FOOTPRINT, FOOTPRINT_STORY, SEARCH, FIRST = range(5)
AFTER_FIRST = FIRST + (1 << 6) - 1
MOVE_SECOND, SECOND = range(AFTER_FIRST+1,AFTER_FIRST+3)
AFTER_SECOND = SECOND + (1 << 6) - 1
(MEET_QIN, BLOOD, BLOOD_STORY, LETTER, LETTER_STORY, FOLLOW, APPROACH,
 DECIDE, SISTERS) = range(AFTER_SECOND+1,AFTER_SECOND+10)
WOUNDED = SISTERS + (1 << 2) - 1
AMBUSH, RESCUE, REGROUP, FINALE, DONE = range(WOUNDED+1,WOUNDED+6)
FIGHTS = FIRST,SECOND,SISTERS
GATES = {SEARCH:'300003',MOVE_SECOND:'300004',MEET_QIN:'300005',
         APPROACH:'300002',REGROUP:'300006'}
SECTION = ((ARRIVAL,1),(FOOTPRINT,20),(FOOTPRINT_STORY,20),(SEARCH,2),(FIRST,4),
           (AFTER_FIRST,6),(SECOND,7),(AFTER_SECOND,10),(BLOOD,11),(BLOOD_STORY,12),
           (LETTER,13),(LETTER_STORY,14),(FOLLOW,30),(APPROACH,15),(DECIDE,16),
           (SISTERS,17),(WOUNDED,19),(AMBUSH,22),(REGROUP,23))
OBJECTS = {FOOTPRINT:40003,BLOOD:40004,LETTER:40005}
LINES = {
    ARRIVAL:((10.6,693693,39),(3,693696,0),(9.3,693705,39),(11,693709,0),(9.5,693713,39)),
    FOOTPRINT_STORY:((4.6,693717,2),(6,693722,0),(10.5,691375,2),(8,691378,0),
                     (5.8,691381,2),(9,691386,0),(3.7,691389,2)),
    AFTER_FIRST:((5,658417,0),(0,691973,0)),
    AFTER_SECOND:((3,658447,2),(0,691977,0),(3,691403,0)),
    MEET_QIN:((3.7,658463,2),),
    BLOOD_STORY:((1,658504,0),(4,658488,0),(8.6,658491,2),(0,658514,0),
                 (5,658494,0),(3,658497,2),(7,658500,0),(1,691748,0),(.5,658636,0)),
    LETTER_STORY:((6,658566,0),(4.1,658574,2),(4,658568,0),(14.1,658576,2),
                  (3,658570,0),(9.4,658578,2),(3,658572,0)),
    FOLLOW:((3,658590,0),(4.8,658592,2),(3,658596,0),(3,658598,2)),
    APPROACH:((5.9,658606,2),(1,658608,0),(1,658632,0),(.5,658640,0)),
    DECIDE:((5,658658,0),(4.9,658662,17),(3,658664,2),(6,658660,0),(3,658666,2),
            (.5,692052,0),(4,691179,0),(.5,692135,0),(5,691181,2)),
    WOUNDED:((.5,691783,0),(.5,691791,0),(3,691793,2),(4.6,691797,2),(5,691800,0)),
    AMBUSH:((7,691805,0),(1,691809,0),(7.1,691817,18),(6,691820,0),
            (3,691823,18),(4,691826,0),(10.2,691830,18),(0,691834,0),(3.6,691838,17),
            (0,691842,0),(9.2,691846,18),(0,691850,0),(4.5,691854,17),(0,691858,0),
            (12.5,691862,18),(0,691866,0),(6,691871,0),(14,691874,18),
            (.5,693594,0),(.5,691878,0)),
    FINALE:((5,691542,0),(13.5,691549,23),(3,691552,22),(5,691555,0),(3.1,691560,21),
            (6.6,691563,23),(.5,692041,0),(3,692039,0)),
}
MOVES = {
    ARRIVAL:{693713:{39:90002}},
    FOOTPRINT_STORY:{693717:{2:90017},693722:{2:90004},691389:{2:90013}},
    FOLLOW:{658590:{2:90005},658598:{2:90006}},
    APPROACH:{658606:{24:90007,25:90008},658632:{24:90009,25:90010}},
}
PROPS = tuple(str(slot) for slot in range(26,39))
MOVIE = ((693583,693286,693311),(693587,693290,693315),(693591,693294,693319))


def checkpoint(stage,step):
    if step <= FOOTPRINT_STORY:
        obj = stage['objects'][0]
        return dict(x=obj['position'][0],y=obj['position'][1],layer=obj['layer']) if step else None
    if step < MOVE_SECOND:
        slot = '300003'
    elif step < AFTER_SECOND:
        slot = '300004'
    elif step <= FOLLOW:
        slot = '300005'
    elif step < REGROUP:
        slot = '300002'
    else:
        slot = '300006'
    return stage['areas'][slot]


class YouyeCemetery(WaveDialogue,CollectingDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,FIGHTS)
        self.objects = {step:StoryObject(**row)
                        for step,row in zip(OBJECTS,self.stage['objects'],strict=True)}
        self.next_attack = None
        self.counter = 0
        self.opened_wave = None
        gender = int(dungeon.c.role['model'][:8],16)
        self.movie = MOVIE[gender]
        self.movie_active = False
        points = dungeon.c.npcs.points
        appearances = {39:(ARRIVAL,),40:(FOOTPRINT,),
                       2:(FOOTPRINT,FOOTPRINT_STORY,*range(AFTER_SECOND,REGROUP)),
                       17:range(DECIDE,REGROUP),18:(AMBUSH,RESCUE),
                       19:range(REGROUP,DONE),20:range(REGROUP,DONE),
                       21:range(REGROUP,DONE),22:range(REGROUP,DONE),23:range(REGROUP,DONE),
                       24:(APPROACH,DECIDE),25:(APPROACH,DECIDE)}
        for slot,steps in appearances.items():
            points[str(slot)]['story_steps'] = steps
        for slot in PROPS:
            points[slot]['story_steps'] = (RESCUE,)
        self.place_qin()

    def place_qin(self):
        step = self.step
        if AFTER_SECOND <= step <= FOLLOW:
            track = '90016'
        elif APPROACH <= step < REGROUP:
            track = '90006'
        else:
            return
        x,y,z,layer,*_ = self.stage['tracks'][track][-1]
        self.d.c.npcs.points['2'].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def panel_packets(self):
        step = self.step
        counts = [0]*32
        for slot,mark in ((20,FOOTPRINT),(21,FOOTPRINT_STORY),(3,FIRST),(7,SECOND),
                          (11,BLOOD),(12,BLOOD_STORY),(13,LETTER),(14,LETTER_STORY),
                          (30,FOLLOW),(15,APPROACH),(16,DECIDE),(17,SISTERS),
                          (19,WOUNDED),(22,AMBUSH),(23,REGROUP),(24,DONE)):
            counts[slot-1] = int(step >= mark)
        counts[4] = self.defeat_mask(FIRST).bit_count()
        counts[7] = self.defeat_mask(SECOND).bit_count()
        section = next(panel for mark,panel in reversed(SECTION) if step >= mark)
        return self.sync_wave_panel(section,counts)

    def cue(self,number,actor=0):
        if number in (658504,691748,691809,691866):
            actor = 400
        return super().cue(number,actor)

    def start(self):
        return [*self.panel_packets(),self.cue(692398),self.cue(691971)]

    def collection_finished(self,step):
        return self.panel_packets()

    def project_sisters(self,combatant):
        if self.step == SISTERS and combatant.actor_id in self.d.dungeon_units:
            return replace(combatant,hp_floor=1)
        return combatant

    def fight_response(self,phase):
        d = self.d
        units = d.dungeon_units
        sample = d._sample()
        if sample is None or not any(node['aggro'] for node in units.values()):
            self.next_attack = None
            return []
        entry=d.c.active[0].entry_skills
        scope=(d.mall.actor,d.context['map_id'],d.c.npcs.scene,d.context['id'])
        from native_conglong_targetability import active_entry
        if entry is not None and active_entry(entry,scope,d.clock()):return []
        now = d.clock()
        if self.next_attack is None:
            self.next_attack = now+2.5
            return []
        if now < self.next_attack:
            return []
        player = sample[0]
        entry = d.c.active[0].entry_skills
        sisters = phase == SISTERS
        eligible = []
        for node in units.values():
            if (not sisters and not node['aggro']) or entry.controlled(node['actor'],include_npc_suppression=False):
                continue
            origin,_ = position(node,now)
            attrs = node['row']['original_definition']['attributes']
            if player[3] == origin[3] and dist(player[:3],origin[:3]) <= int(attrs['nAlertRange']):
                eligible.append((node,origin,attrs))
        if not eligible:
            return []
        node,origin,attrs = eligible[self.counter % len(eligible)]
        hp,maximum = d.store.state.powers[0]
        amount = int(attrs['nWAIGONG_ATK_MIN'])
        if sisters:
            amount = max(amount,(maximum+7)//8)
        after = max(int(sisters),hp-amount)
        loss = sisters and after == 1
        proposed = deepcopy(d.store.state)
        proposed.powers[0] = after,maximum
        if loss:
            proposed.story_opening['bits'] = WOUNDED
        skill = self.stage['pair_skills'][str(node['row']['boss_id'])] if sisters else 62105
        flow = (d.flow+1)&65535
        direction = atan2(player[1]-origin[1],player[0]-origin[0])
        packets = list(build_npc_attack(skill,node['actor'],flow,routine=0x101,direction=direction,
                                        target=d.mall.actor,damage=hp-after,current_hp=after,maximum_hp=maximum))
        d._commit(proposed)
        d.flow = flow
        self.counter += 1
        self.next_attack = now+2.5
        if loss:
            packets.extend(build_npc_leave(actor) for actor in units)
            units.clear()
            packets.extend(self.panel_packets())
        elif after == 0:
            self.next_attack = None
            for unit in units.values():
                unit['aggro'] = False
            packets.extend(d._player_defeated(now=now))
        return packets

    def rescue(self):
        world = self.d.c.npcs
        if any(world.points[slot]['actor'] not in world.visible for slot in PROPS):
            return []
        prepare,play,finish = self.movie
        self.movie_active = True
        return self.begin_lines(((0,prepare,0),(.5,693276,0),(0,play,0),
                                 (self.stage['movie_seconds'],693298,0),(.5,693302,0),
                                 (0,693305,0),(0,finish,0),(0,693323,0),(1,691991,0)),{})

    def poll(self,combat):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step == DONE:
            return d.c.instances._leave(f'youye-cemetery:{d.instance}'.encode())
        packets = [*self.panel_packets(),*combat()]
        if d.store.state.powers[0][0] <= 0:
            return [*packets,*self.cancel()]
        phase = self.active_wave(step)
        packets.extend(self.combat_packets(phase))
        if phase is not None:
            if phase == FIRST and self.opened_wave != FIRST and d.dungeon_units:
                self.opened_wave = FIRST
                packets.append(self.cue(658411,next(iter(d.dungeon_units))))
            return [*packets,*self.fight_response(phase)]
        self.next_attack = None
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            if step == RESCUE:
                self.movie_active = False
            return [*packets,*self.panel_packets()]
        if step == AFTER_SECOND:
            self.place_qin()
        if step in GATES:
            sample = d._sample()
            if sample is None or not within(self.stage['areas'][GATES[step]],sample[0]):
                return packets
            if step != APPROACH and step != MEET_QIN:
                self.advance()
                return [*packets,*self.panel_packets()]
        if step in OBJECTS:
            return [*packets,*self.collect()]
        if step == RESCUE:
            return [*packets,*self.rescue()]
        return [*packets,*self.begin_lines(LINES[step],MOVES.get(step,{}))]

    def leave(self):
        packets = CollectingDialogue.leave(self)
        if self.movie_active:
            packets.extend((self.cue(self.movie[-1]),self.cue(693323),self.cue(691991)))
        return [*packets,self.cue(691724),self.cue(693049),self.cue(691989),self.d._camp(())]
