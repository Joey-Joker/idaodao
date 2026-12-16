"""落花小筑的伏兵、花紫青与黑煞引路。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


ENTRY, AMBUSH, FIGHT = range(3)
ARRIVAL = FIGHT+(1<<12)-1
PARLEY, BOSS, OBSERVE, EAGLE, FAREWELL, DONE = range(ARRIVAL+1,ARRIVAL+7)
COURTYARD = dict(shape='AREA_SHAPE_CIRCLE',x=78830,y=143466,radius=600)
LINES = {
    PARLEY:((0,856,0),(3,38658,0),(8,38861,13),(0,38866,13),(0,38781,0),(5,38649,0),
            (4,38653,13),(2,38664,14),(0,38558,0)),
    OBSERVE:((0,38668,0),(0,38636,0),(5,38678,0),(6,38682,13),(5,38688,13),(5,38693,0),
             (12,38697,13),(6,38701,13),(6,38707,13),(4,38712,14),(3,38716,0),
             (4,38720,14),(2,38724,0),(0,38728,0)),
    FAREWELL:((0,38737,0),(3,38742,0),(2,38770,0),(0,38747,0),(5,38442,0)),
}


class FallingFlowerCottage(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS

        stage = SCHOOLS[8]['stages'][str(spec.quest)]
        points = stage['combat_points']
        rows = battle_rows(p[:5] for p in points)
        for row,p in zip(rows,points):
            row['heading'] = radians(p[5])
        self.enemies, self.boss = rows[:-1],rows[-1:]
        self.slots = tuple(str(r['boss_id']) for r in self.enemies)
        self.routes = stage['tracks']
        self.wave = SceneWave(dungeon,radians(90))
        self.tracks = None
        self.panel = None
        points = dungeon.c.npcs.points
        for slot in self.slots:
            points[slot]['story_steps'] = (AMBUSH,)
        points['13']['story_steps'] = (ARRIVAL,PARLEY,OBSERVE)
        points['14']['story_steps'] = range(ARRIVAL,DONE)
        points['17']['story_steps'] = (EAGLE,FAREWELL)
        slots = ('13','14') if self.step>=PARLEY else ()
        if self.step>=FAREWELL:
            slots += ('17',)
        for slot in slots:
            x,y,_,layer,*_ = self.routes[slot][-1]
            points[slot].update(x=x,y=y,layer=layer)

    def start(self):
        return [*self.sync_panel(),*([self.cue(5054)] if self.step==ENTRY else [])]

    def sync_panel(self):
        step = self.step
        section = 1+sum(step>=p for p in (FIGHT,ARRIVAL,OBSERVE))
        counts = [0]*32
        mask = max(0,min(step,ARRIVAL)-FIGHT)
        kill_slots = {20123016:3,20123017:4,20123018:5}
        for i,row in enumerate(self.enemies):
            counts[kill_slots[row['template_id']]-1] += (mask>>i)&1
        for slot,when in ((2,AMBUSH),(7,DONE),(8,OBSERVE)):
            counts[slot-1] = int(step>=when)
        fighting = 1 if FIGHT<=step<ARRIVAL else 2 if step==BOSS else 0
        current = section,counts,fighting
        if current==self.panel:
            return []
        previous = self.panel[0] if self.panel else None
        old_fight = self.panel[2] if self.panel else 0
        packets = self._panel_packets(section,previous,counts)
        if fighting!=old_fight:
            packets.append(self.d._camp({0:(),1:self.enemies,2:self.boss}[fighting]))
        self.panel = current
        return packets

    def defeated(self,row,slot):
        if row['quest']==self.spec.quest:
            step = row['bits']
            if step==BOSS and slot==13:
                row['bits'] = OBSERVE
                return
            if FIGHT<=step<ARRIVAL:
                mark = 1<<(self.slots.index(str(slot)))
                mask = step-FIGHT
                if not mask&mark:
                    row['bits'] = FIGHT+(mask|mark)
                    return
        raise ValueError('落花小筑击败与当前目标不符')

    def move_cast(self,step,world):
        slots = {AMBUSH:self.slots, ARRIVAL:('13','14'), EAGLE:('17',)}[step]
        d = self.d
        packets = []
        if self.tracks is None:
            if any(world.points[slot]['actor'] not in world.visible for slot in slots):
                return []
            self.tracks = SceneTracks(d,{slot:self.routes[slot] for slot in slots})
            self.started = d.clock()
            if step==AMBUSH:
                packets.extend(self.cue(c) for c in (38260,38267,37684))
        elapsed = d.clock()-self.started
        packets.extend(self.tracks.poll(elapsed))
        if all(elapsed>=times[-1] for times in self.tracks.times.values()):
            self.advance()
            self.tracks = None
            packets.extend(self.sync_panel())
        return packets

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'shendao-bieyuan:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        world,step = d.c.npcs,self.step
        for actor,node in d.dungeon_units.items():
            if node['visible'] and node['hp'][0]<=0:
                packets.append(build_npc_leave(actor))
                node['visible'] = False
        if FIGHT<=step<ARRIVAL or step==BOSS:
            if not d.dungeon_units and (sample:=d._sample()):
                rows = self.boss if step==BOSS else [r for i,r in enumerate(self.enemies) if not (step-FIGHT)&(1<<i)]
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
        if step==ENTRY:
            sample = d._sample()
            if sample and sample[0][3]==0 and contains_row(COURTYARD,sample[0][:3]):
                self.advance()
                packets.extend(self.sync_panel())
            return packets
        if step in (AMBUSH,ARRIVAL,EAGLE):
            return [*packets,*self.move_cast(step,world)]
        lines = LINES[step]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values())<=world.visible:
            return packets
        return [*packets,*self.dialogue([(seconds,[self.cue(cue,actors.get(slot,0))])
                                        for seconds,cue,slot in lines])]

    def leave(self):
        packets = [self.cue(58)]
        if FIGHT<=self.step<ARRIVAL or self.step==BOSS:
            packets.append(self.d._camp())
        return packets
