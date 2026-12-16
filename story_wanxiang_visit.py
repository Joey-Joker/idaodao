"""万象共游的原位面与逐站演出。"""
from copy import deepcopy
from uuid import uuid4

from native_system_chat import build_system_chat
from native_travel_catalog import tables, transfer_location
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_dialogue import WaveDialogue
from story_tianlei_dream import change_view, within


MAP = 521722
ENTRY_FUNCTION = 1014037202
AUDIENCE, POOL, LODGE_APPROACH, LODGE, TOWER, FAREWELL, DONE = range(7)
STOPS = ('300004','300005','300006','300007','300008','300008')
HINTS = ('前往山门内拜见孔清瑟','随曲无忆前往永清池','在望舒小筑外与曲无忆会合',
         '随曲无忆登上望舒小筑','到东君台与曲无忆会合','听曲无忆抚琴')
LINES = (
    ((0,797995,0),(5,797999,14),(0,798004,0),(8,798008,15),(4.5,797818,0),
     (12,798015,15),(0,798018,0),(0,797765,0),(0,798095,0),(6,798023,5),
     (3,798029,14),(0,799213,0),(5,798035,5),(5,798041,14),(0,799216,0),
     (18,798047,15),(0,799220,0),(4.5,798053,0),(0,799223,0),(3,798057,15),
     (5,798061,0),(16,798064,15),(0,799228,0),(7,798068,15),(0,799231,0),
     (0,796331,0),(4,797788,0)),
    ((0,798102,0),(5,798105,0),(8,798108,0),(8,798118,18),(0,799234,0),
     (7,798125,19),(4,798129,18),(0,798766,0)),
    ((0,798790,0),(0,798793,0)),
    ((0,798861,0),(8,798865,23),(6,798869,22),(10,798873,23),(0,798877,0),
     (0,798885,0),(5,798907,0),(10,798909,0),(0,799238,0),(0,798926,0)),
    ((0,798957,0),(7.5,798961,25),(4.5,798965,25),(7,798969,0),(15,798973,25),
     (8,798978,25),(5,798982,0),(14,798985,25),(0,798988,0),(12,798992,0),
     (0,799243,0),(14,798995,25),(0,799246,0),(14,798999,25),(0,799249,0),
     (10,799010,25),(0,799252,0),(0,799014,0)),
    ((0,799028,0),(0,799039,0),(5,799059,0),(0,799046,0),(0,799062,0),
     (0,799052,0),(8,799148,0),(4,799151,0),(8,799154,0),(0,799256,0),
     (3,799157,0),(0,799160,0)),
)
MOVES = {
    AUDIENCE:{797999:{15:90005,16:90006},797788:{28:90007}},
    POOL:{798108:{18:90008,19:90009}},
    LODGE_APPROACH:{798793:{21:90010}},
    TOWER:{799014:{25:90011}},
    FAREWELL:{799039:{31:90012},799059:{26:90013}},
}
VISIBLE = {
    **{i:(AUDIENCE,) for i in range(4,18)},18:(POOL,),19:(POOL,),20:(POOL,),
    21:(LODGE_APPROACH,),22:(LODGE,),23:(LODGE,),24:(LODGE,),
    25:(TOWER,),26:(FAREWELL,),27:(FAREWELL,),28:(AUDIENCE,),29:(POOL,),
    30:(LODGE,),31:(FAREWELL,),
}


def enter(instances,req):
    from story_places import WANXIANG_VISIT
    from story_wanxiang_main import TASKS

    row = instances.mall.store.state
    progress = row.story_opening.get('wanxiang')
    spec = WANXIANG_VISIT
    actor = req['npc']
    world = instances.npcs
    point = world.interaction_point(actor)
    stage = TASKS[spec.quest]
    guide = stage['guide']
    if (not instances.gameplay or not progress or progress['quest']!=spec.quest
            or progress['bits']==DONE or req['params'] or world.map_id!=spec.world
            or instances.context or row.travel['pending'] or row.powers[0][0]<=0
            or world.talking!=actor or not point
            or (point['instance_id'],point['template_id'])!=(guide['instance'],guide['target'])):
        return [build_npc_function_response(actor,ENTRY_FUNCTION,error=-1)]
    target = transfer_location(tables()[1][spec.entrance])
    if progress['bits']:
        place = stage['areas'][STOPS[progress['bits']]]
        target.update({key:place[key] for key in ('x','y','z','layer')})
    instances.travel.location.update(zip(('x','y','z','layer'),world.position))
    token,context = instances._reservation(spec.plane,target,uuid4().bytes)
    packets = [build_npc_function_response(actor,ENTRY_FUNCTION,error=0),build_npc_leave_talk(actor)]
    return instances.travel.change_instance(target,context,token,packets)


class WanxiangVisit(WaveDialogue):
    def __init__(self,dungeon,spec):
        from story_wanxiang_main import TASKS

        super().__init__(dungeon,spec,(),stage=TASKS[spec.quest])
        for slot,steps in VISIBLE.items():
            dungeon.c.npcs.points[str(slot)]['wanxiang_steps'] = steps

    @property
    def step(self):
        return self.d.store.state.story_opening['wanxiang']['bits']

    def hint(self):
        p = self.stage['areas'][STOPS[self.step]]
        text = f"【万象共游】{HINTS[self.step]}（{round(p['x']/100)}，{round(p['y']/100)}）。"
        return [build_system_chat(text,server_time=int(self.d.store.wall_clock()))]

    def start(self):
        if self.step==DONE:
            return []
        packets = self._panel_packets(None,None,[0]*32)
        if self.step==AUDIENCE:
            packets.append(self.cue(797905))
        return [*packets,self.cue(797688),self.cue(797697),*self.hint()]

    def advance(self):
        state = deepcopy(self.d.store.state)
        state.story_opening['wanxiang']['bits'] += 1
        if state.story_opening['wanxiang']['bits']==DONE:
            state.travel['instance']['phase'] = 'complete'
        self.d.store._commit(state)
        self.next_line = 0

    def poll(self):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step==DONE:
            target = transfer_location(tables()[1][1153])
            return d.c.instances._leave(f'wanxiang-visit:{d.instance}'.encode(),destination=target)
        if d.store.state.powers[0][0]<=0:
            return []
        if self.next_line:
            deadline = self.next_line
            packets = self.play_due()
            if packets is not None:
                return packets
            self.next_line = deadline
            self.advance()
            self.next_line = 0
            return self.hint() if self.step!=DONE else []
        place = self.stage['areas'][STOPS[step]]
        if step in (LODGE_APPROACH,TOWER):
            landing = d.context['location']
            if not within(place,tuple(landing[key] for key in ('x','y','z','layer'))):
                fade = 798392 if step==LODGE_APPROACH else 798916
                return change_view(d,place,self.cue(fade),self.leave())
        sample = d._sample()
        if not sample or not within(place,sample[0]):
            return []
        return self.begin_lines(LINES[step],MOVES.get(step,{}))

    def leave(self):
        return [self.cue(652744)]
