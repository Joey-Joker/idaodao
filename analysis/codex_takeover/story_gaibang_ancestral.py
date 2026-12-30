"""丐祖祠原五段面板、战斗和江山辞行。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


ENTRY, FOLLOW, FIELD, PARLEY, WITHDRAW, GUARDS = range(6)
BOSS = GUARDS + (1 << 8) - 1
AFTERMATH, REBUKE, COURTYARD, MEETING, SECRET, DISMISS, COUNTDOWN, DONE = range(BOSS+1,BOSS+9)
AREAS = {
    ENTRY:dict(shape='AREA_SHAPE_CIRCLE',x=166114,y=94969,radius=1000),
    FIELD:dict(shape='AREA_SHAPE_CIRCLE',x=173864,y=93106,radius=4000),
    COURTYARD:dict(shape='AREA_SHAPE_CIRCLE',x=182195,y=89459,radius=2500),
}
LINES = {
    PARLEY:((0,3134,0),(0,2174,0),(2.265,2076,1),(.81,2084,197),(4.987,2096,2),
            (9.445,2106,45),(2.638,2116,2),(3,2124,0),(3,2871,1),(0,2134,0)),
    AFTERMATH:((2,2484,0),),
    REBUKE:((0,3127,0),(3,3114,0),(0,3118,0),(11.126,2516,45),
            (6.075,2528,49),(6.075,2858,49),(0,2548,0)),
    SECRET:((0,2540,0),(11.732,1619,47),(5.854,1633,50),(9.419,1647,47),
            (1.577,1657,50),(12.344,1669,49),(6.738,1681,49),(2.744,1687,47),
            (11.991,1699,49),(3.957,1709,47),(7.575,1721,49),(3,1733,0),
            (.63,1739,50),(2.756,2008,49),(14.053,1755,50),(1.327,1763,49),
            (.751,1771,50),(23,1779,49)),
    COUNTDOWN:((5,1787,0),),
}


class AncestralHall(SceneDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS

        stage = SCHOOLS[3]['stages'][str(spec.quest)]
        rows = battle_rows(stage['combat_points'])
        self.guards, self.boss = rows[:-1], rows[-1:]
        self.routes = stage['tracks']
        self.wave = SceneWave(dungeon,radians(269))
        self.track = None
        self.panel = None
        points = dungeon.c.npcs.points
        points['1']['story_steps'] = range(ENTRY,GUARDS)
        points['2']['story_steps'] = (PARLEY,WITHDRAW)
        points['45']['story_steps'] = range(FIELD,COURTYARD)
        points['197']['story_steps'] = range(FIELD,COURTYARD)
        for slot in ('47','48','50'):
            points[slot]['story_steps'] = range(COURTYARD,DONE)
        points['49']['story_steps'] = range(REBUKE,DONE)
        end = {}
        if self.step>=FIELD:
            end['1'] = self.routes['1'][3]
        if self.step>=SECRET:
            end.update({slot:self.routes[slot][-1] for slot in ('49','50')})
        if self.step>=COUNTDOWN:
            end['47'] = self.routes['47'][-1]
        for slot,(x,y,_,layer,*_) in end.items():
            points[slot].update(x=x,y=y,layer=layer)

    def start(self):
        return self.sync_panel()

    def sync_panel(self):
        step = self.step
        section = 1+sum(step>=p for p in (GUARDS,BOSS,AFTERMATH,MEETING))
        mask = max(0,min(step,BOSS)-GUARDS)
        counts = [mask.bit_count(),0,0,int(step>=GUARDS),int(step>=AFTERMATH),int(step>=MEETING)] + [0]*26
        fighting = 1 if GUARDS<=step<BOSS else 2 if step==BOSS else 0
        current = section,counts,fighting
        if current==self.panel:
            return []
        previous = self.panel[0] if self.panel else None
        old_fight = self.panel[2] if self.panel else 0
        packets = self._panel_packets(section,previous,counts)
        if fighting!=old_fight:
            packets.append(self.d._camp({0:(),1:self.guards,2:self.boss}[fighting]))
        self.panel = current
        return packets

    def defeated(self,row,slot):
        if row['quest']==self.spec.quest:
            step = row['bits']
            if step==BOSS and slot==2:
                row['bits'] = AFTERMATH
                return
            if GUARDS<=step<BOSS and 37<=slot<=44:
                mask, mark = step-GUARDS, 1<<(slot-37)
                if not mask&mark:
                    row['bits'] = GUARDS+(mask|mark)
                    return
        raise ValueError('丐祖祠击败与当前战斗目标不符')

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'gaibang-gaizuci:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        world,step = d.c.npcs,self.step
        if step!=AFTERMATH:
            for actor,node in d.dungeon_units.items():
                if node['visible'] and node['hp'][0]<=0:
                    packets.append(build_npc_leave(actor))
                    node['visible'] = False
        if GUARDS<=step<BOSS or step==BOSS:
            if step==BOSS and any(n['row']['boss_id']!=2 for n in d.dungeon_units.values()):
                d.dungeon_units.clear()
            if not d.dungeon_units and (sample:=d._sample()):
                rows = self.boss if step==BOSS else [r for r in self.guards
                    if not (step-GUARDS)&(1<<(r['boss_id']-37))]
                packets.extend(self.wave.spawn(rows,sample[1][2]))
            return packets
        if step!=AFTERMATH:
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
            if sample and sample[0][3]==0 and contains_row(AREAS[step],sample[0][:3]):
                self.advance()
                packets.extend(self.sync_panel())
            return packets
        if step in (FOLLOW,WITHDRAW,MEETING,DISMISS):
            if self.track is None:
                routes = {FOLLOW:{'1':self.routes['1'][:4]},WITHDRAW:{'1':self.routes['1'][3:]},
                          MEETING:{slot:self.routes[slot] for slot in ('49','50')},
                          DISMISS:{'47':self.routes['47']}}[step]
                if not all(world.points[s]['actor'] in world.visible for s in routes):
                    return packets
                self.track = SceneTracks(d,routes)
                self.started = d.clock()
            elapsed = d.clock()-self.started
            packets.extend(self.track.poll(elapsed))
            if all(elapsed>=times[-1] for times in self.track.times.values()):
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
        packets = [self.cue(427)]
        if GUARDS<=self.step<=BOSS:
            packets.append(self.d._camp())
        return packets
