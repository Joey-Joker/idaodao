"""第62回《丹青隐弈》：原秘笈菜单、双段实战与寻回曲无忆。"""
from copy import deepcopy
import json
from math import radians
from pathlib import Path
from uuid import uuid4

from native_system_chat import build_system_chat
from native_travel_catalog import tables, transfer_location
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_dialogue import SceneTracks, WaveDialogue
from story_tianlei_dream import within

MAP, QUEST, EVENT = 521727, 17205, 18755
ENTRY_FUNCTION = 1014043301
BOOK, BETRAYAL, FIRST_FIGHT, VISION, SECOND_FIGHT, ESCAPE, CHASE, MO_DAO, SEEK_QU, REUNION, QUESTION, FAREWELL, DONE = range(13)
BOOK_FUNCTIONS = (1014043500, 1014043501)
CONTINUE = 1014044109
DATA = json.loads((Path(__file__).parent/'static/wanxiang_62/painting_scene.json').read_text('utf8'))
STAGE = DATA['stage']
BETRAYAL_LINES = ((0,797995,0),(8,798008,6),(4,797818,0),(5,798998,6),
                  (0,799012,0),(3,799002,0),(5,799016,6),(3,799020,0),(0,796331,0))
VISION_LINES = ((0,799478,0),(0,799486,0),(0,799501,0),(0,799506,0),(18,797598,0),(0,799520,0),
                (0,799531,0),(0,799542,0),(0,799549,0),(4,799560,0),
                (12,799564,0),(7,799567,0),(0,799275,0),(0,799286,0))
ESCAPE_LINES = ((3,799293,8),(0,799574,0),(4,799314,0),(0,799590,0),(0,799595,0),(0,799578,0))
MO_LINES = ((6,799433,11),(3,799353,0))
REUNION_LINES = ((3,799390,0),(4.5,799396,0),(5,799399,0),(0,799403,0))


def enter(instances,req):
    state = instances.mall.store.state
    row = state.story_opening.get('wanxiang')
    actor,function = req['npc'],req['function_id']
    world = instances.npcs
    point = world.interaction_point(actor)
    if (function != ENTRY_FUNCTION or not instances.gameplay or not row or row['quest'] != QUEST
            or row['bits'] == DONE or req['params'] or world.map_id != 10097
            or instances.context or state.travel['pending'] or state.powers[0][0] <= 0
            or world.talking != actor or not point
            or (point['instance_id'],point['template_id']) != (48,10140433)):
        return [build_npc_function_response(actor,function,error=-1)]
    target = transfer_location(tables()[1][MAP])
    if row['bits'] >= CHASE:
        area = STAGE['areas']['300007' if row['bits'] >= REUNION else '300006']
        target.update({k:area[k] for k in ('x','y','z','layer')})
    instances.travel.location.update(zip(('x','y','z','layer'),world.position))
    token,context = instances._reservation(MAP,target,uuid4().bytes)
    packets = [build_npc_function_response(actor,function,error=0),build_npc_leave_talk(actor)]
    return instances.travel.change_instance(target,context,token,packets)


class WanxiangPainting(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,(),stage=STAGE)
        self.mo_walk = None
        for phase,source in zip((FIRST_FIGHT,SECOND_FIGHT),DATA['combat'],strict=True):
            attrs = DATA['npcs'][str(source['template'])]['attributes']
            enemy = dict(boss_id=source['slot'],template_id=source['template'],name=attrs['szName'],
                         level=int(attrs['nLevel']),max_hp=int(attrs['nMAX_HP']),skills=[],
                         position={k:source[k] for k in ('x','y','layer')},heading=radians(source['direction']),
                         original_definition=dict(attributes=attrs))
            self.waves[phase] = [enemy]
        visible = {4:(BOOK,),5:(BOOK,BETRAYAL),6:(BETRAYAL,),8:(ESCAPE,),
                   10:(VISION,SECOND_FIGHT),11:(CHASE,MO_DAO),12:(SEEK_QU,REUNION),13:(QUESTION,FAREWELL)}
        for slot,steps in visible.items():
            dungeon.c.npcs.points[str(slot)]['wanxiang_steps'] = steps

    @property
    def step(self):
        return self.d.store.state.story_opening['wanxiang']['bits']

    def advance(self):
        state = deepcopy(self.d.store.state)
        state.story_opening['wanxiang']['bits'] += 1
        if state.story_opening['wanxiang']['bits'] == DONE:
            state.travel['instance']['phase'] = 'complete'
        self.d.store._commit(state)
        self.next_line = 0
        self.d.c.npcs.talking = None

    def defeated(self,row,slot):
        raise ValueError('丹青隐弈只能由实际致命技能伤害事务推进')

    def prepare_death(self,proposed,node):
        d = self.d
        current,target = d.context,proposed.travel['instance']
        row = proposed.story_opening['wanxiang']
        phase,actor = row['bits'],node['actor']
        expected = {FIRST_FIGHT:(7,10140437),SECOND_FIGHT:(9,10140442)}.get(phase)
        if (not d.active() or d.store.state.travel['pending'] or expected is None
                or (current['map_id'],current['plane_id']) != (MAP,MAP)
                or target['id'] != current['id'] or target['phase'] != 'active'
                or row['quest'] != QUEST or self.step != phase or d.dungeon_units.get(actor) is not node
                or (node['row']['boss_id'],node['row']['template_id']) != expected
                or current['hp'][str(actor)][0] <= 0 or node['hp'][0] <= 0
                or target['hp'][str(actor)] != [0,node['hp'][1]] or not current['casts']):
            raise ValueError('丹青隐弈击败提案缺少当前白凝霜的致命技能伤害')
        row['bits'] += 1

    def panel_packets(self):
        step = self.step
        section = (1 if step == BOOK else 2 if step == BETRAYAL else 3 if step == FIRST_FIGHT
                   else 4 if step <= SECOND_FIGHT else 5 if step <= CHASE else 6 if step <= SEEK_QU
                   else 7 if step == REUNION else 8)
        counts = [0]*32
        for i,boundary in enumerate((BETRAYAL,FIRST_FIGHT,VISION,ESCAPE,MO_DAO,REUNION,QUESTION,DONE)):
            counts[i] = int(step >= boundary)
        previous,self.panel = self.panel,section
        phase = step if step in self.waves else None
        return [*self._panel_packets(section,previous,counts),self.d._camp(self.waves[phase] if phase is not None else ())]

    def hint(self):
        text = ('与裴瑜交谈，选择参玄秘笈。' if self.step == BOOK else
                '听裴瑜传授秘笈。' if self.step == BETRAYAL else
                '击败白凝霜。' if self.step in self.waves else
                '听裴瑜讲解《武库遗录》，完成参玄。' if self.step == VISION else
                '追上白凝霜，前往（1333，2437）寻找曲无忆的下落。' if self.step <= MO_DAO else
                '前往九水明漪（1485，1891）寻找曲无忆。' if self.step <= REUNION else
                '与曲无忆交谈，询问经过。')
        return [build_system_chat('【丹青隐弈】'+text,server_time=int(self.d.store.wall_clock()))]

    def start(self):
        if self.step == DONE:
            return []
        return [*self.panel_packets(),self.cue(789235),self.cue(789240),self.cue(797697),*self.hint()]

    def choose(self,req):
        d,world = self.d,self.d.c.npcs
        actor,function = req['npc'],req['function_id']
        expected = ((BOOK,5,10140435) if function in BOOK_FUNCTIONS else
                    (QUESTION,13,10140441) if function == CONTINUE else None)
        point = world.interaction_point(actor)
        if (expected is None or self.step != expected[0] or self.next_line or not d.active()
                or d.store.state.story_opening['wanxiang']['quest'] != QUEST or req['params']
                or d.store.state.travel['pending'] or d.store.state.powers[0][0] <= 0
                or world.talking != actor or not point or (point['instance_id'],point['template_id']) != expected[1:]):
            return [build_npc_function_response(actor,function,error=-1)]
        self.advance()
        return [build_npc_function_response(actor,function,error=0),build_npc_leave_talk(actor),*self.panel_packets(),*self.hint()]

    def poll(self):
        d,step = self.d,self.step
        if (not d.active() or d.store.state.travel['pending'] or d.store.state.story_opening['wanxiang']['quest'] != QUEST):
            return []
        if step == DONE:
            return d.c.instances._leave(f'wanxiang-painting:{d.instance}'.encode())
        sample = d._sample()
        if sample and d.checkpoint is None:
            d.checkpoint = tuple(round(v) for v in sample[0])
        if d.store.state.powers[0][0] <= 0:
            from native_dungeon_runtime import DungeonRuntime
            cleanup = self.leave() if d.dead_at is None else []
            return [*cleanup,*DungeonRuntime.poll_replies(d)]
        if self.next_line:
            packets = self.play_due()
            if packets is not None:
                return packets
            self.advance()
            return [*self.panel_packets(),*(self.hint() if self.step != DONE else [])]
        if step in self.waves:
            source = DATA['combat'][0 if step == FIRST_FIGHT else 1]
            return [*self.combat_packets(step),*self.counterattack(source['counter'])]
        packets = self.combat_packets(None)
        if step == BETRAYAL:
            return [*packets,*self.begin_lines(BETRAYAL_LINES,{798008:{6:90006}})]
        if step == VISION:
            return [*packets,*self.begin_lines(VISION_LINES,{})]
        if step == ESCAPE:
            return [*packets,*self.begin_lines((*ESCAPE_LINES,(0,796331,0)),{796331:{8:90007}})]
        if step == CHASE:
            if self.mo_walk is None:
                self.mo_walk = SceneTracks(d,{'11':self.stage['tracks']['90008']})
                self.mo_started = d.clock()
            packets += self.mo_walk.poll(d.clock()-self.mo_started)
            if (sample and within(self.stage['areas']['300006'],sample[0])
                    and d.clock()-self.mo_started >= self.mo_walk.times['11'][-1]):
                self.advance()
                packets += self.panel_packets()
            return packets
        if step == MO_DAO:
            if self.mo_walk is None:
                self.mo_walk = SceneTracks(d,{'11':self.stage['tracks']['90008']})
            packets += self.mo_walk.poll(self.mo_walk.times['11'][-1])
            return [*packets,*self.begin_lines(MO_LINES,{799353:{11:90009}})]
        if step == SEEK_QU:
            if sample and within(self.stage['areas']['300007'],sample[0]):
                self.advance()
                return [*packets,*self.panel_packets()]
        if step == REUNION:
            if sample and within(self.stage['areas']['300007'],sample[0]):
                return [*packets,*self.begin_lines(REUNION_LINES,{})]
        if step == FAREWELL:
            return [*packets,*self.begin_lines(((8.5,799224,0),),{})]
        return packets

    def leave(self):
        self.lines.clear()
        self.next_line = 0
        self.walks.clear()
        self.mo_walk = None
        return [self.cue(796331),self.cue(789308)]
