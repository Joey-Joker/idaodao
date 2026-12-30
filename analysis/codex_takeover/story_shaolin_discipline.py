"""少林《戒律难持》原事件18518。"""
from bisect import bisect_right
from copy import deepcopy
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_function_response, build_npc_leave, build_npc_leave_talk
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import SceneTracks, SceneWave


ASK, SEARCH, FIRST = range(3)
BEFORE_SECOND = FIRST+(1<<16)-1
SECOND = BEFORE_SECOND+1
BEFORE_THIRD = SECOND+(1<<10)-1
THIRD = BEFORE_THIRD+1
HUNTER = THIRD+(1<<10)-1
CLUE, CLUE_LINE, CONFRONT, LOUYUN, BARGAIN, XIAOXIAO, AFTERMATH, DONE = range(HUNTER+1,HUNTER+9)
WAVE_RANGES = ((FIRST,BEFORE_SECOND),(SECOND,BEFORE_THIRD),(THIRD,HUNTER))
SECTIONS = (ASK,SEARCH,FIRST,BEFORE_SECOND,SECOND,BEFORE_THIRD,THIRD,HUNTER,CLUE,CLUE_LINE,BARGAIN)
PANEL_SLOTS = (3,5,6,7,9,10,12,14,15,17,19)
AREAS = {
    ASK:(140556,96021,300), SEARCH:(144204,101738,1000.100098),
    BEFORE_SECOND:(149044,109509,500), BEFORE_THIRD:(154381,116763,500),
    CONFRONT:(162741,130412,300),
}
REENTRY = (None,AREAS[SEARCH],AREAS[SEARCH],AREAS[BEFORE_SECOND],AREAS[BEFORE_SECOND],
           AREAS[BEFORE_THIRD],AREAS[BEFORE_THIRD],(155377,122200),
           (161856,130526),AREAS[CONFRONT],(160859,135588))
LINES = {
    ASK: ((2,657840,0),(5.84,657843,46),(3,657847,0),(2.602,657850,46),(5,657856,0)),
    SEARCH: ((2,657905,0),(0,657908,0)),
    BEFORE_SECOND: ((7,657676,0),),
    BEFORE_THIRD: (),
    CLUE_LINE: ((0,658077,0),(0,658389,0),(4,658084,0)),
    CONFRONT: ((4,658087,0),(0,658090,0),(4,658096,0),(9.608,658099,26),
               (8.268,658108,28),(6.898,658112,28),(0,658093,0),(0,658383,0)),
    BARGAIN: ((0,658125,0),(5,658134,0),(11.874,658137,26),(2,658145,0),(5,658148,0),
              (5.393,658151,26),(5.898,658155,30),(6,658159,0),(4.126,658162,26),(4,658166,0),
              (11.272,658169,29),(5.61,658173,30),(9.382,658177,26),(9.37,658181,30),
              (3,658185,0),(0,658188,0),(3,658191,0),(7.174,658194,26),(8.777,658199,26),
              (6.688,658204,26),(5.354,658208,26),(0,658386,0)),
    AFTERMATH: ((0,658222,0),(0,658225,0),(3,658228,0),(3,658232,0),(0,658239,0),
                (0,658339,0),(4,658235,0),(5,658245,0)),
}


def question_hunter(inst,req):
    npc,func = req['npc'],req['function_id']
    state = inst.mall.store.state
    ctx = inst.context
    if (not inst.gameplay or not ctx or (ctx['map_id'],ctx['plane_id'],ctx['phase'])!=(13818,517218,'active')
            or state.story_opening['quest']!=25088 or state.story_opening['bits']!=HUNTER
            or state.travel['pending'] or state.powers[0][0]<=0 or inst.npcs.talking!=npc or req['params']):
        return [build_npc_function_response(npc,func,error=-1)]
    point = inst.npcs.interaction_point(npc)
    if not point or (point['instance_id'],point['template_id'])!=(25,20130107):
        return [build_npc_function_response(npc,func,error=-1)]
    updated = deepcopy(state)
    updated.story_opening['bits'] = CLUE
    inst.mall.store._commit(updated)
    inst.npcs.talking = None
    return [build_npc_function_response(npc,func,error=0),build_npc_leave_talk(npc)]


class DisciplineTrial(CollectingDialogue):
    objects = {CLUE:StoryObject(40002,12000008,'僧衣碎片',(161856,130526,30099),270,900201,1000,200)}

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS

        stage = SCHOOLS[6]['stages'][str(spec.quest)]
        self.groups = {}
        for start,record in zip((FIRST,SECOND,THIRD,LOUYUN,XIAOXIAO),stage['combat_waves'],strict=True):
            self.groups[start] = rows = battle_rows([row[:5] for row in record])
            for target,source in zip(rows,record,strict=True):
                target['heading'] = radians(source[5])
        self.wave = SceneWave(dungeon,0.)
        self.walk = None
        self.panel = None
        self.hunter_called = False
        self.tracks = stage['tracks']
        points = dungeon.c.npcs.points
        for slot in ('45','46'):
            points[slot]['story_steps'] = (ASK,)
        points['25']['story_steps'] = (HUNTER,)
        points['26']['story_steps'] = (CONFRONT,LOUYUN,BARGAIN)
        points['28']['story_steps'] = (CONFRONT,)
        points['29']['story_steps'] = (BARGAIN,XIAOXIAO)
        points['30']['story_steps'] = range(CONFRONT,DONE)
        if self.step >= XIAOXIAO:
            x,y,_,layer = self.tracks['30'][-1][:4]
            points['30'].update(x=x,y=y,layer=layer)

    def combat_phase(self,step):
        for start,end in WAVE_RANGES:
            if start<=step<end:
                return start
        return step if step in (LOUYUN,XIAOXIAO) else None

    def defeated(self,row,slot):
        step = row['bits']
        phase = self.combat_phase(step)
        if row['quest']==self.spec.quest and phase is not None:
            for index,enemy in enumerate(self.groups[phase]):
                if enemy['boss_id']==slot:
                    mark = 1<<index
                    if not (step-phase)&mark:
                        row['bits'] = phase+((step-phase)|mark)
                        return
                    break
        raise ValueError('戒律难持击败与当前战斗或阶段不符')

    def sync_panel(self):
        step = self.step
        section = bisect_right(SECTIONS,step)
        values = [int(step>=SEARCH),int(step>=FIRST),
                  (max(0,min(step,BEFORE_SECOND)-FIRST)).bit_count(),int(step>=SECOND),
                  (max(0,min(step,BEFORE_THIRD)-SECOND)).bit_count(),int(step>=THIRD),
                  (max(0,min(step,HUNTER)-THIRD)).bit_count(),
                  int(step>=CLUE),int(step>=CLUE_LINE),int(step>=BARGAIN),int(step>=AFTERMATH)]
        counts = [0]*32
        for slot,value in zip(PANEL_SLOTS,values,strict=True):
            counts[slot-1] = value
        phase = self.combat_phase(step)
        current = section,counts,phase
        if current == self.panel:
            return []
        packets = self._panel_packets(section,self.panel[0] if self.panel else None,counts)
        if phase != (self.panel[2] if self.panel else None):
            packets.append(self.d._camp(self.groups[phase] if phase is not None else ()))
        self.panel = current
        return packets

    def start(self):
        packets = [*self.sync_panel(),self.cue(657826),self.cue(657831)]
        if self.step>=CLUE_LINE:
            packets.append(self.cue(658077))
        return packets

    def collection_finished(self,step):
        return self.sync_panel()

    def spawn(self,step,phase):
        d = self.d
        sample = d._sample()
        if not sample:
            return []
        mask = step-phase
        enemies = [row for index,row in enumerate(self.groups[phase]) if not mask & 1<<index]
        packets = self.wave.spawn(enemies,sample[1][2])
        if packets and phase in (FIRST,SECOND,THIRD) and any(e['template_id']==20130023 for e in enemies):
            packets.append(self.cue({FIRST:657874,SECOND:657889,THIRD:657637}[phase]))
        return packets

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        step = self.step
        if step==DONE:
            return d.c.instances._leave(f'shaolin-discipline:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return [*packets,*self.cancel()]
        phase = self.combat_phase(step)
        for actor,node in tuple(d.dungeon_units.items()):
            if node['visible'] and node['hp'][0]<=0:
                packets.append(build_npc_leave(actor))
                node['visible'] = False
        if phase is None:
            d.dungeon_units.clear()
        if phase is not None:
            if not d.dungeon_units:
                packets.extend(self.spawn(step,phase))
            return packets
        if step == CLUE:
            return [*packets,*self.collect()]
        world = d.c.npcs
        if self.walk:
            packets.extend(self.walk.poll(d.clock()-self.walk_started))
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.walk = None
            self.next_line = 0
            return [*packets,*self.sync_panel()]
        sample = world._refresh_native_position()
        if step == HUNTER:
            point = world.points['25']
            if (point['actor'] in world.visible and sample and sample['position'][3]==0 and
                    (sample['physical_position'][0]-point['x'])**2+(sample['physical_position'][1]-point['y'])**2<=500**2
                    and not self.hunter_called):
                self.hunter_called = True
                packets.extend((self.cue(657680),self.cue(657683),self.cue(657688)))
            return packets
        if step in AREAS:
            x,y,radius = AREAS[step]
            area = dict(shape='AREA_SHAPE_CIRCLE',x=x,y=y,radius=radius)
            if not sample or sample['position'][3]!=0 or not contains_row(area,sample['physical_position']):
                return packets
        lines = LINES[step]
        if not lines:
            self.advance()
            return [*packets,*self.sync_panel()]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values()) <= world.visible:
            return packets
        moving = {ASK:'46',BARGAIN:'30'}.get(step)
        if moving is not None:
            self.walk = SceneTracks(d,{moving:self.tracks[moving]})
            self.walk_started = d.clock()
            packets.extend(self.walk.poll(0))
        return [*packets,*self.dialogue([(duration,[self.cue(cue,actors.get(slot,0))])
                                         for duration,cue,slot in lines])]

    def leave(self):
        return [*super().leave(),self.cue(657688),self.cue(658093),self.cue(658239),self.cue(466562),
                self.cue(648909),*([self.d._camp()] if self.combat_phase(self.step) is not None else [])]
