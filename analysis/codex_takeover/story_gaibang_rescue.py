"""丐帮龙口台的伏击、季末炎与江山会合。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


RESCUE_ENTRY, RESCUE_APPROACH, RESCUE_OPENING, RESCUE_AMBUSH = range(4)
RESCUE_THREAT = RESCUE_AMBUSH + (1 << 24) - 1
(RESCUE_ARRIVAL, RESCUE_ANSWER, RESCUE_DESCENT, RESCUE_BOSS, RESCUE_REPORT,
 RESCUE_DONE) = range(RESCUE_THREAT+1, RESCUE_THREAT+7)
AREAS = {
    RESCUE_ENTRY: dict(shape='AREA_SHAPE_CIRCLE', x=91592, y=65112, radius=1000),
    RESCUE_APPROACH: dict(shape='AREA_SHAPE_CIRCLE', x=101490, y=64954, radius=2733.749268),
    RESCUE_THREAT: dict(shape='AREA_SHAPE_RECTANGLE', x=99813, y=64941,
                          half_x=4978.471680, half_y=4000.110107),
}
LINES = {
    RESCUE_OPENING: ((0,1305,0),(0,1316,0),(3,1248,0),(1.674,1254,1),
                     (3,1264,0),(4.649,1270,2),(0,1278,0)),
    RESCUE_THREAT: ((0,833,0),(5.371,1328,2)),
    RESCUE_ANSWER: ((4.44,234,2),(2,310,3),(0,1278,0)),
    RESCUE_REPORT: ((1.861,982,3),(3,257,0),(.872,263,3),(5,1089,0),
                    (4,1093,3),(5,869,0)),
}


class DragonMouthRescue(SceneDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS

        stage = SCHOOLS[3]['stages'][str(spec.quest)]
        self.brigands, self.boss = battle_rows(stage['combat_points'][:-1]), battle_rows(stage['combat_points'][-1:])
        self.elite_mask = sum(1<<(r['boss_id']-171) for r in self.brigands if r['template_id']==20117038)
        self.routes = stage['tracks']
        self.wave = SceneWave(dungeon,radians(269))
        self.track = None
        self.panel = None
        points = dungeon.c.npcs.points
        points['1']['story_steps'] = range(RESCUE_OPENING,RESCUE_BOSS)
        points['2']['story_steps'] = range(RESCUE_OPENING,RESCUE_BOSS)
        points['3']['story_steps'] = range(RESCUE_ARRIVAL,RESCUE_DONE)
        if self.step>=RESCUE_ANSWER:
            x,y,_,layer,*_ = self.routes['3'][-1]
            points['3'].update(x=x,y=y,layer=layer)

    def start(self):
        return self.sync_panel()

    def sync_panel(self):
        step = self.step
        mask = max(0,min(step,RESCUE_THREAT)-RESCUE_AMBUSH)
        counts = [(mask&self.elite_mask).bit_count(),(mask&~self.elite_mask).bit_count(),
                  int(step>=RESCUE_REPORT)] + [0]*29
        section = 1+int(step>=RESCUE_THREAT)
        fighting = (1 if RESCUE_AMBUSH<=step<RESCUE_THREAT else 2 if step==RESCUE_BOSS else 0)
        current = section,counts,fighting
        if self.panel==current:
            return []
        previous = self.panel[0] if self.panel else None
        old_fight = self.panel[2] if self.panel else 0
        packets = self._panel_packets(section,previous,counts)
        if fighting!=old_fight:
            packets.append(self.d._camp({0:(),1:self.brigands,2:self.boss}[fighting]))
        self.panel = current
        return packets

    def defeated(self,row,slot):
        if row['quest']==self.spec.quest:
            step = row['bits']
            if step==RESCUE_BOSS and slot==2:
                row['bits'] = RESCUE_REPORT
                return
            if RESCUE_AMBUSH<=step<RESCUE_THREAT and 171<=slot<=194:
                mask, mark = step-RESCUE_AMBUSH, 1<<(slot-171)
                if not mask&mark:
                    row['bits'] = RESCUE_AMBUSH+(mask|mark)
                    return
        raise ValueError('龙口台击败与当前战斗目标不符')

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==RESCUE_DONE:
            return d.c.instances._leave(f'gaibang-longkoutai:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        world, step = d.c.npcs, self.step
        for actor,node in d.dungeon_units.items():
            if node['visible'] and node['hp'][0]<=0:
                packets.append(build_npc_leave(actor))
                node['visible'] = False
        if RESCUE_AMBUSH<=step<RESCUE_THREAT or step==RESCUE_BOSS:
            if not d.dungeon_units and (sample:=d._sample()):
                rows = self.boss if step==RESCUE_BOSS else [r for r in self.brigands
                    if not (step-RESCUE_AMBUSH)&(1<<(r['boss_id']-171))]
                packets.extend(self.wave.spawn(rows,sample[1][2]))
            return packets
        d.dungeon_units.clear()

        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            return [*packets,*self.sync_panel()]
        if step in AREAS:
            sample = d._sample()
            if not sample or sample[0][3]!=0 or not contains_row(AREAS[step],sample[0][:3]):
                return packets
            if step!=RESCUE_THREAT:
                self.advance()
                return [*packets,*self.sync_panel()]
        if step in (RESCUE_ARRIVAL,RESCUE_DESCENT):
            slot = '3' if step==RESCUE_ARRIVAL else '2'
            if self.track is None:
                if world.points[slot]['actor'] not in world.visible:
                    return packets
                self.track = SceneTracks(d,{slot:self.routes[slot]})
                self.started = d.clock()
                if step==RESCUE_ARRIVAL:
                    packets.extend((self.cue(857),self.cue(860)))
            elapsed = d.clock()-self.started
            packets.extend(self.track.poll(elapsed))
            if elapsed>=self.track.times[slot][-1]:
                self.advance()
                self.track = None
                packets.extend(self.sync_panel())
            return packets
        lines = LINES[step]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values())<=world.visible:
            return packets
        return [*packets,*self.dialogue([(duration,[self.cue(cue,actors.get(slot,0))])
                                        for duration,cue,slot in lines])]

    def leave(self):
        packets = [self.cue(56)]
        if RESCUE_AMBUSH<=self.step<RESCUE_THREAT or self.step==RESCUE_BOSS:
            packets.append(self.d._camp())
        return packets
