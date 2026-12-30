"""杭州《枯花落月》，原事件18010。"""
import copy
from bisect import bisect_right
from itertools import accumulate
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import SceneTracks, SceneWave


# 前三波各对应原入口一组守卫和巡查。阶段16位于水榭与上楼之间。
ORDER = (
    ('intro',1,1),('front1',1,18),('front2',1,18),('front3',1,18),
    ('bay',2,1),('bay_talk',2,1),('scout',3,18),
    ('water',4,1),('water_talk',4,1),('water_arrival',5,1),('water_fight',5,7),
    ('advance',16,18),('tower_talk',6,1),('tower',6,1),('roof_arrival',7,1),('roof_fight',7,5),
    ('roof',8,1),('listen',8,1),('descend',9,1),('confront',9,1),('boss_arrival',10,1),
    ('boss',10,6),('boss_farewell',10,1),('guide_arrival',11,1),('guide_talk',11,1),
    ('guide_walk',11,1),('follow',11,1),('pursuit',12,18),('guide_hill',13,1),
    ('guide_court',13,1),('follow_again',13,1),('court',14,12),
    ('chest_talk',15,1),('chest',15,1),('note',15,1),('exit_walk',15,1),('exit_talk',15,1),
    ('done',15,0),
)
STEPS = tuple(accumulate(((1 << width)-1 for _,_,width in ORDER[:-1]), initial=0))
START = dict(zip((name for name,_,_ in ORDER),STEPS,strict=True))
DONE = START['done']
WAVE_NAMES = ('front1','front2','front3','scout','water_fight','advance','roof_fight','boss','pursuit','court')
WAVE_SLOTS = {'front1':2,'front2':2,'front3':2,'scout':6,'advance':9,'roof_fight':13,'pursuit':18,'court':20}
GATES = {'bay':'300829','water':'300830','tower':'300831','roof':'300832','descend':'300835'}
MARKERS = {'bay':8703,'water':8761,'tower':9059,'roof':7518,'descend':7652}
GUIDE_TRACKS = {'guide_arrival':90380,'guide_walk':90381,'guide_hill':90382,
                'guide_court':90383,'exit_walk':90384}
LINES = {
    'intro': ((6,7184,0),),
    'bay_talk': ((5,7256,0),),
    'water_talk': ((3,7283,0),),
    'tower_talk': ((5,10927,0),),
    'listen': ((3,7567,0),(1.8,9511,0),(2.236,7606,11722),(6.472,7614,11721),
               (2,7629,11722),(3,7645,0),(0,9529,0)),
    'confront': ((4,7670,0),(7.123,7688,11721),(3.078,7694,11721),(4,7702,0),
                 (0,12544,0),(6.7,7708,11721),(4,7716,0)),
    'boss_farewell': ((5,13147,0),(0,13155,11721),(5.41,13161,11721),(1,13169,0),
                      (0,13175,0),(2,13189,0),(21,10185,11721)),
    'guide_talk': ((2,7831,11727),(2,7838,0),(9,7845,11727),(2,7853,0)),
    'chest_talk': ((3.332,10334,11727),(2,8373,0)),
    'note': ((5,8364,0),(6.179,8379,11727)),
    'exit_talk': ((5,8387,0),),
}


class LingfengBay(CollectingDialogue):
    objects = {START['chest']:StoryObject(40111,10507003,'箱子',(235954,288045,11480),280,900202,2000,200)}

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SHARED_STAGES

        stage = SHARED_STAGES[str(spec.quest)]
        self.areas = stage['areas']
        self.paths = stage['tracks']
        self.waves = dict(zip(WAVE_NAMES,map(battle_rows,stage['combat_waves']),strict=True))
        self.marks = {}
        for name,rows in self.waves.items():
            for index,row in enumerate(rows):
                slot = row['boss_id']
                row['heading'] = radians(stage['enemy_directions'][str(slot)])
                self.marks[slot] = name,1 << index
        self.wave = SceneWave(dungeon,0)
        tracks = {key:{'11727':path} for key,path in GUIDE_TRACKS.items()}
        tracks.update(zip(('water_arrival','roof_arrival','boss_arrival'),stage['wave_routes'],strict=True))
        self.tracks = {key:SceneTracks(dungeon,{slot:self.paths[str(path)] for slot,path in routes.items()})
                       for key,routes in tracks.items()}
        self.panel = self.started = self.marked = None
        points = dungeon.c.npcs.points
        for key in ('water_arrival','roof_arrival','boss_arrival'):
            for slot in self.tracks[key].routes:
                points[slot]['story_steps'] = (START[key],)
        points['11721']['story_steps'] = (START['listen'],START['descend'],START['confront'],
                                         START['boss_arrival'],START['boss_farewell'])
        points['11722']['story_steps'] += (START['listen'],START['descend'])
        points['11727']['story_steps'] = range(START['guide_arrival'],DONE)
        step = self.step
        for threshold,path in (('exit_talk',90384),('follow_again',90383),('guide_court',90382),
                               ('follow',90381),('guide_talk',90380)):
            if step >= START[threshold]:
                x,y,z,layer,*_ = self.paths[str(path)][-1]
                points['11727'].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))
                break

    @property
    def name(self):
        return ORDER[bisect_right(STEPS,self.step)-1][0]

    def sync_panel(self):
        step = self.step
        name,section,_ = ORDER[bisect_right(STEPS,step)-1]
        counts = [0]*32
        for key,slot in WAVE_SLOTS.items():
            progress = max(0,min(step-START[key],(1 << len(self.waves[key]))-1)).bit_count()
            counts[slot-1] += min(progress,16) if key=='pursuit' else progress
        for key,slots in (('water_fight',{20107076:8,20107025:22}),
                          ('boss',{20107028:16,20107026:11,20107027:17})):
            rows = self.waves[key]
            mask = max(0,min(step-START[key],(1 << len(rows))-1))
            for index,row in enumerate(rows):
                if mask & (1 << index):
                    counts[slots[row['template_id']]-1] += 1
        for key,slot in (('bay_talk',5),('water_talk',7),('roof_arrival',12),('listen',25),
                         ('confront',24),('pursuit',23),('note',21)):
            counts[slot-1] = max(counts[slot-1],int(step >= START[key]))
        if step >= START['guide_hill']:
            counts[24] = int(step >= START['court'])
        active = name if name in self.waves else None
        current = section,counts,active
        if current == self.panel:
            return []
        previous,self.panel = self.panel,current
        packets = self._panel_packets(section,previous[0] if previous else None,counts)
        if active != (previous[2] if previous else None):
            packets.append(self.d._camp(self.waves[active] if active is not None else ()))
        return packets

    def start(self):
        return self.sync_panel()

    def defeated(self,row,slot):
        name,mark = self.marks[slot]
        start = START[name]
        step = row['bits']
        if (row['quest'] != self.spec.quest or not start <= step < start+(1 << len(self.waves[name]))-1
                or (step-start) & mark):
            raise ValueError('灵峰湾击败与当前战斗目标不符')
        row['bits'] += mark

    def play_lines(self,name):
        points = self.d.c.npcs.points
        return self.dialogue([(seconds,[self.cue(cue,points[str(slot)]['actor'] if slot else 0)])
                              for seconds,cue,slot in LINES[name]])

    def collection_finished(self,step):
        return self.play_lines('note')

    def gate(self,name):
        if name in GATES:
            return self.areas[GATES[name]]
        path = '90381' if name=='follow' else '90383'
        x,y,z,layer,*_ = self.paths[path][-1]
        return dict(shape='AREA_SHAPE_CIRCLE',x=x,y=y,z=z,layer=layer,radius=1000)

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        name = self.name
        if name=='done':
            return d.c.instances._leave(f'lingfeng-bay:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0] <= 0:
            return packets
        for actor,node in tuple(d.dungeon_units.items()):
            if node['hp'][0] <= 0:
                if node['visible']:
                    packets.append(build_npc_leave(actor))
                del d.dungeon_units[actor]

        if name in self.waves:
            mask = self.step-START[name]
            if name=='pursuit' and mask.bit_count() >= 16:
                proposed = copy.deepcopy(d.store.state)
                proposed.story_opening['bits'] = START['guide_hill']
                d.store._commit(proposed)
                packets.extend(build_npc_leave(actor) for actor,n in d.dungeon_units.items() if n['visible'])
                d.dungeon_units.clear()
            elif not d.dungeon_units and (sample := d._sample()):
                remaining = [row for index,row in enumerate(self.waves[name]) if not mask & (1 << index)]
                born = self.wave.spawn(remaining,sample[1][2])
                packets.extend(born)
                if born and name=='scout':
                    captain = next((n['actor'] for n in d.dungeon_units.values() if n['row']['template_id']==20107076),0)
                    packets.append(self.cue(7590,captain))
                if born and name=='advance':
                    captain = next((n['actor'] for n in d.dungeon_units.values() if n['row']['template_id']==20107076),0)
                    packets.append(self.cue(7360,captain))
                if name=='boss':
                    for n in d.dungeon_units.values():
                        n['target_is_boss'] = n['row']['boss_id']==11721
            return packets

        if name in self.tracks:
            track = self.tracks[name]
            if self.started is None:
                self.started = d.clock()
                if name=='water_arrival':
                    actor = d.c.npcs.points['11714']['actor']
                    packets.extend(self.cue(i) for i in (9469,9478,9488))
                    packets.append(self.cue(7252,actor))
                elif name=='guide_hill':
                    packets.append(self.cue(8928,d.c.npcs.points['11727']['actor']))
            elapsed = d.clock()-self.started
            packets.extend(track.poll(elapsed))
            if elapsed >= max(t[-1] for t in track.times.values()):
                if name=='water_arrival':
                    packets.extend((self.cue(7307,d.c.npcs.points['11714']['actor']),self.cue(9495)))
                self.advance()
                self.started = None
            return packets

        if name in GATES or name in ('follow','follow_again'):
            if name in MARKERS and self.marked!=name:
                self.marked = name
                packets.append(self.cue(MARKERS[name]))
            area = self.gate(name)
            sample = d._sample()
            if sample and sample[0][3] == area['layer'] and contains_row(area,sample[0][:3]):
                self.advance()
            return packets
        if name=='chest':
            return [*packets,*self.collect()]
        if self.lines or self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            return packets
        return [*packets,*self.play_lines(name)]

    def leave(self):
        return [*super().leave(),self.cue(8411),self.d._camp(())]


def reentry(step,stage):
    name = ORDER[bisect_right(STEPS,step)-1][0]
    if name in WAVE_NAMES:
        rows = stage['combat_waves'][WAVE_NAMES.index(name)]
        row = next(r for i,r in enumerate(rows) if not (step-START[name]) & (1 << i))
        return tuple(row[2:])
    if step >= START['chest_talk']:
        return 235954,288045,0
    if step >= START['guide_arrival']:
        path = '90383' if step >= START['guide_court'] else '90381' if step >= START['guide_walk'] else '90380'
        x,y,_,layer,*_ = stage['tracks'][path][-1]
        return x,y,layer
    field = next((area for point,area in reversed(tuple(GATES.items())) if step >= START[point]),'300782')
    area = stage['areas'][field]
    return area['x'],area['y'],area['layer']
