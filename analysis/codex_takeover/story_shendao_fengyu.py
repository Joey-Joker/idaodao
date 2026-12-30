"""凤羽殿的原交互、黑煞引路与双魔将。"""
import copy
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_function_response, build_npc_leave, build_npc_leave_talk
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


COLD, EAGLE, FLIGHT, ANUAN, FIRST_ARRIVAL, FIRST = range(6)
GUIDE = FIRST+(1<<12)-1
PLAZA, SECOND_ARRIVAL, SECOND = range(GUIDE+1,GUIDE+4)
WATCH = SECOND+(1<<8)-1
PARLEY, BOSSES = range(WATCH+1,WATCH+3)
AFTERMATH = BOSSES+(1<<2)-1
DONE = AFTERMATH+1
OPTIONS = {1012307802:(27,10123078,COLD),1012301002:(2,10123010,EAGLE)}
AREAS = {
    ANUAN:dict(shape='AREA_SHAPE_CIRCLE',x=39382,y=132379,radius=400),
    PLAZA:dict(shape='AREA_SHAPE_RECTANGLE',x=39486,y=142946,half_x=300,half_y=1000),
}
LINES = {
    ANUAN:((0,80795,0),(2,38776,3),(0,80799,0),(2,509,0),(3,512,3),(2,516,0)),
    PARLEY:((0,80838,0),(0,856,0),(3,542,0),(0,80851,0),(0,80832,0),(4,38630,17),
             (0,80828,0),(0,38733,16),(9,38649,16),(0,80856,0),(5,38657,18),
             (4,38661,18),(10,38671,16),(0,38146,0),(24,38675,0),
             (0,80816,16),(0,80822,17),(0,80825,18),(1,38681,16),(2,38685,17)),
    AFTERMATH:((3,38709,16),(3,38703,17),(4,38713,18),(3,38717,0),(5,38722,0)),
}
FLIGHT_CUES = {1:80862,4:80867,6:80870,8:80873,10:80876,12:80884}


def guide_function(inst,req):
    from story_places import FENGYU_HALL

    state = inst.mall.store.state
    npc,fn = req['npc'],req['function_id']
    point = inst.npcs.interaction_point(npc) if inst.npcs.talking==npc else None
    slot,template,step = OPTIONS[fn]
    ctx = inst.context
    if (not inst.gameplay or req['params'] or not ctx or ctx['phase']!='active'
            or (inst.npcs.map_id,ctx['map_id'],ctx['plane_id'])!=(14605,14605,FENGYU_HALL.plane)
            or state.story_opening.get('quest')!=FENGYU_HALL.quest or state.story_opening['bits']!=step
            or state.travel['pending'] or state.powers[0][0]<=0
            or not point or (point['instance_id'],point['template_id'])!=(slot,template)):
        return [build_npc_function_response(npc,fn,error=-1)]
    draft = copy.deepcopy(state)
    draft.story_opening['bits'] = step+1
    inst.mall.store._commit(draft)
    inst.npcs.talking = None
    return [build_npc_function_response(npc,fn,error=0),build_npc_leave_talk(npc)]


class FengyuHall(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS

        stage = SCHOOLS[8]['stages'][str(spec.quest)]
        self.routes = stage['tracks']
        self.waves = {}
        for start,end,points in zip((FIRST,SECOND,BOSSES),(GUIDE,WATCH,AFTERMATH),stage['combat_waves']):
            rows = battle_rows(p[:5] for p in points)
            for row,p in zip(rows,points):
                row['heading'] = radians(p[5])
            self.waves[start] = end,rows
        self.cast_slots = {FLIGHT:('2',),FIRST_ARRIVAL:tuple(map(str,range(4,16))),GUIDE:('3',),
                           SECOND_ARRIVAL:('18',*map(str,range(19,27))),WATCH:('16','17')}
        self.wave = SceneWave(dungeon,radians(270))
        self.tracks = None
        self.panel = None
        self.active_wave = None
        points = dungeon.c.npcs.points
        points['27']['story_steps'] = (COLD,EAGLE)
        points['2']['story_steps'] = (EAGLE,FLIGHT,ANUAN)
        points['3']['story_steps'] = range(FLIGHT,SECOND_ARRIVAL)
        points['18']['story_steps'] = range(SECOND_ARRIVAL,DONE)
        for stage in (FIRST_ARRIVAL,SECOND_ARRIVAL,WATCH):
            for slot in self.cast_slots[stage]:
                if slot!='18':
                    points[slot]['story_steps'] = (stage,) if stage!=WATCH else (WATCH,PARLEY,AFTERMATH)
        for step,slots in ((ANUAN,('2',)),(PLAZA,('3',)),(SECOND,('18',)),(PARLEY,('16','17'))):
            if self.step>=step:
                for slot in slots:
                    x,y,_,layer,*_ = self.routes[slot][-1]
                    points[slot].update(x=x,y=y,layer=layer)

    def start(self):
        return self.sync_panel()

    def wave_for(self,step):
        return next((first for first,(end,_) in self.waves.items() if first<=step<end),None)

    def sync_panel(self):
        step = self.step
        section = 1+sum(step>=p for p in (ANUAN,FIRST_ARRIVAL,GUIDE,SECOND_ARRIVAL,WATCH,BOSSES))
        counts = [0]*32
        for first,slots in ((FIRST,{20123019:3,20123020:4}),(SECOND,{20123020:7,20123021:8}),
                            (BOSSES,{20123004:9,20123003:10})):
            end,rows = self.waves[first]
            mask = max(0,min(step,end)-first)
            for i,row in enumerate(rows):
                counts[slots[row['template_id']]-1] += (mask>>i)&1
        for slot,when in ((1,ANUAN),(2,FIRST_ARRIVAL),(6,SECOND_ARRIVAL),(11,BOSSES)):
            counts[slot-1] = int(step>=when)
        if (section,counts)==self.panel:
            return []
        previous = self.panel[0] if self.panel else None
        packets = self._panel_packets(section,previous,counts)
        first = self.wave_for(step)
        if first!=self.active_wave:
            packets.append(self.d._camp(self.waves[first][1] if first is not None else []))
            self.active_wave = first
        self.panel = section,counts
        return packets

    def defeated(self,row,slot):
        first = self.wave_for(row['bits'])
        if row['quest']!=self.spec.quest or first is None:
            raise ValueError('凤羽殿击败不在当前战斗阶段')
        mark = next(1<<i for i,target in enumerate(self.waves[first][1]) if target['boss_id']==slot)
        mask = row['bits']-first
        if mask&mark:
            raise ValueError('凤羽殿目标已经击败')
        row['bits'] = first+(mask|mark)

    def move_cast(self,step,world):
        d = self.d
        slots = self.cast_slots[step]
        packets = []
        if self.tracks is None:
            if any(world.points[s]['actor'] not in world.visible for s in slots):
                return []
            self.tracks = SceneTracks(d,{slot:self.routes[slot] for slot in slots})
            self.started = d.clock()
            if step==FLIGHT:
                self.flight_cues = iter(FLIGHT_CUES.items())
                self.next_camera = next(self.flight_cues,None)
            opening = {FLIGHT:(80893,80803,80880),FIRST_ARRIVAL:(522,),GUIDE:(38642,),
                       SECOND_ARRIVAL:(564,),WATCH:()}[step]
            packets.extend(self.cue(c) for c in opening)
        elapsed = d.clock()-self.started
        packets.extend(self.tracks.poll(elapsed))
        if step==FLIGHT:
            times = self.tracks.times['2']
            while self.next_camera and elapsed>=times[self.next_camera[0]]:
                packets.append(self.cue(self.next_camera[1]))
                self.next_camera = next(self.flight_cues,None)
        if all(elapsed>=times[-1] for times in self.tracks.times.values()):
            self.advance()
            self.tracks = None
            if step==FLIGHT:
                packets.extend((self.cue(80900),self.cue(80799)))
            packets.extend(self.sync_panel())
        return packets

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'shendao-fengyu:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        step = self.step
        for actor,node in d.dungeon_units.items():
            if node['visible'] and node['hp'][0]<=0:
                packets.append(build_npc_leave(actor))
                node['visible'] = False
        first = self.wave_for(step)
        if first is not None:
            if not d.dungeon_units and (sample:=d._sample()):
                rows = [r for i,r in enumerate(self.waves[first][1]) if not (step-first)&(1<<i)]
                packets.extend(self.wave.spawn(rows,sample[1][2]))
            return packets
        d.dungeon_units.clear()
        if step in (COLD,EAGLE):
            return packets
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
            if step==PLAZA:
                self.advance()
                return [*packets,*self.sync_panel()]
        world = d.c.npcs
        if step in self.cast_slots:
            return [*packets,*self.move_cast(step,world)]
        lines = LINES[step]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values())<=world.visible:
            return packets
        return [*packets,*self.dialogue([(seconds,[self.cue(cue,actors.get(slot,0))])
                                        for seconds,cue,slot in lines])]

    def leave(self):
        packets = [self.cue(58)]
        if self.wave_for(self.step) is not None:
            packets.append(self.d._camp())
        return packets
