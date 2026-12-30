"""丐帮《寻找江山》集贤楼原场景的离线推进。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave, build_npc_leave_talk
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


PLEAD, APPROACH, DISPUTE, FIGHT = range(4)
AFTERMATH = FIGHT + (1 << 9) - 1
MO_ARRIVES, LISTEN, DEPART, COUNTDOWN, HALL_DONE = range(AFTERMATH+1, AFTERMATH+6)
PLEA = ((3,1950,0),(1.917,1956,1),(8,1964,0),(6,1970,0),(2.032,1976,1))
QUARREL = ((1,1992,0),(6.606,2012,2),(2.975,2018,1),(4.535,2026,2),
           (1.614,2034,1),(4.286,2042,2),(1.947,2050,1),(0,2066,0))
ARRANGEMENT = ((0,2694,0),(6.222,2203,11),(2.691,2209,1),(6.903,2217,11),
               (9.104,2225,1),(10.003,2233,11),(1.884,2241,2),(3.117,2249,11))


class JixianHall(SceneDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS

        stage = SCHOOLS[3]['stages'][str(spec.quest)]
        self.enemies = battle_rows(stage['combat_points'])
        self.wave = SceneWave(dungeon,radians(90))
        self.panel = None
        self.tracks = None
        self.incoming = stage['tracks']
        self.departure = stage['departure']
        points = dungeon.c.npcs.points
        points['2']['story_steps'] = (APPROACH,DISPUTE,AFTERMATH,MO_ARRIVES,LISTEN,DEPART)
        for slot in ('3','4'):
            points[slot]['story_steps'] = (APPROACH,DISPUTE)
        points['11']['story_steps'] = (MO_ARRIVES,LISTEN,DEPART)
        if self.step>=DISPUTE:
            for slot in ('1','2','3','4'):
                self.place(slot,self.incoming[slot][-1])
        if self.step>=LISTEN:
            self.place('11',self.incoming['11'][-1])

    def place(self, slot, position):
        x,y,_,layer,*_ = position
        self.d.c.npcs.points[slot].update(x=x,y=y,layer=layer)

    def start(self):
        return self.sync_panel()

    def sync_panel(self):
        step = self.step
        section = 1 + sum(step>=threshold for threshold in (FIGHT,AFTERMATH,DEPART))
        mask = max(0,min(step,AFTERMATH)-FIGHT)
        counts = [int(step>=FIGHT),mask & 1,(mask >> 1).bit_count(),int(step>=DEPART)] + [0]*28
        if (section,counts)==self.panel:
            return []
        previous = self.panel[0] if self.panel else None
        packets = self._panel_packets(section,previous,counts)
        if section==2 and previous!=2:
            packets.append(self.d._camp(self.enemies))
        elif previous==2 and section==3:
            packets.append(self.d._camp())
        self.panel = section,counts
        return packets

    def defeated(self, row, slot):
        mask = row['bits']-FIGHT
        if row['quest']!=self.spec.quest or not 0<=mask<AFTERMATH-FIGHT or not 2<=slot<=10:
            raise ValueError('集贤楼击败目标与当前阶段不符')
        mark = 1 << (slot-2)
        if mask & mark:
            raise ValueError('集贤楼目标已经击败')
        row['bits'] = FIGHT + (mask | mark)

    def move_cast(self, routes, opening=()):
        packets = []
        if self.tracks is None:
            self.tracks = SceneTracks(self.d,routes)
            self.track_started = self.d.clock()
            packets.extend(self.cue(cue,actor) for cue,actor in opening)
        elapsed = self.d.clock()-self.track_started
        packets.extend(self.tracks.poll(elapsed))
        if all(elapsed>=times[-1] for times in self.tracks.times.values()):
            self.advance()
            self.tracks = None
            packets.extend(self.sync_panel())
        return packets

    def speak(self, lines, *, with_slot=None):
        world = self.d.c.npcs
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values())<=world.visible:
            return []
        packets = []
        if with_slot is not None:
            actor = actors[with_slot]
            if world.talking!=actor or world.interaction_point(actor) is None:
                return []
            packets.append(build_npc_leave_talk(actor))
            world.talking = None
        return [*packets,*self.dialogue([(delay,[self.cue(cue,actors.get(slot,0))])
                                         for delay,cue,slot in lines])]

    def poll(self, combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==HALL_DONE:
            return d.c.instances._leave(f'gaibang-jixian:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        step = self.step
        fighting = FIGHT<=step<AFTERMATH
        for actor,node in d.dungeon_units.items():
            if node['visible'] and node['hp'][0]<=0:
                packets.append(build_npc_leave(actor))
                node['visible'] = False
        if fighting:
            if not d.dungeon_units and (sample := d._sample()):
                remaining = [row for row in self.enemies if not (step-FIGHT) & (1 << (row['boss_id']-2))]
                packets.extend(self.wave.spawn(remaining,sample[1][2]))
            return packets
        d.dungeon_units.clear()

        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            return [*packets,*self.sync_panel()]

        world = d.c.npcs
        if step==PLEAD:
            return [*packets,*self.speak(PLEA,with_slot=1)]
        if step==APPROACH:
            return [*packets,*self.move_cast({k:self.incoming[k] for k in ('1','2','3','4')},((1982,0),))]
        if step==DISPUTE:
            return [*packets,*self.speak(QUARREL)]
        if step==AFTERMATH:
            return [*packets,*self.speak(((2.411,2084,2),(1.502,2090,1)))]
        if step==MO_ARRIVES:
            return [*packets,*self.move_cast({'11':self.incoming['11']},((2674,0),(2680,0)))]
        if step==LISTEN:
            return [*packets,*self.speak(ARRANGEMENT,with_slot=11)]
        if step==DEPART:
            wang = world.points['2']['actor']
            return [*packets,*self.move_cast(self.departure,((2269,wang),(2323,0)))]
        return [*packets,*self.dialogue(((5,[self.cue(2293)]),))]

    def leave(self):
        packets = [self.cue(36)]
        if self.panel is not None and self.panel[0] == 2:
            packets.append(self.d._camp())
        return packets


GREEN_ENTRANCE, GREEN_FOLLOW, GREEN_PAVILION, GREEN_ARRIVAL, GREEN_PARLEY, GREEN_FIGHT = range(6)
GREEN_ESCAPE = GREEN_FIGHT + (1 << 23) - 1
GREEN_ROUTE, GREEN_FAREWELL, GREEN_DONE = range(GREEN_ESCAPE+1,GREEN_ESCAPE+4)
GREEN_AREAS = {
    GREEN_ENTRANCE:dict(shape='AREA_SHAPE_CIRCLE',x=122155,y=138220,radius=1000),
    # 原跟随面板位置1151、1354，覆盖江山90006路线终点。
    GREEN_PAVILION:dict(shape='AREA_SHAPE_CIRCLE',x=115100,y=135400,radius=1000),
}
GREEN_ARRIVALS = ('5','12','13','14','19','22','23')
GREEN_LINES = {
    GREEN_PARLEY:((0,1727,0),(4.282,1169,5),(2.279,1175,4),(5.46,1181,5),
                  (13,1187,0),(5.981,1199,5),(7.605,1211,4),(5,1221,0),(0,1275,0)),
    GREEN_ESCAPE:((0,1604,0),(3,1616,0),(2.57,1622,170)),
    GREEN_FAREWELL:((3,1632,0),(5,1638,0)),
}


class BambooPavilion(SceneDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS

        stage = SCHOOLS[3]['stages'][str(spec.quest)]
        self.enemies = battle_rows(stage['combat_points'])
        self.routes = stage['tracks']
        self.wave = SceneWave(dungeon,radians(90))
        self.tracks = None
        self.panel = None
        points = dungeon.c.npcs.points
        points['4']['story_steps'] = (GREEN_ENTRANCE,GREEN_FOLLOW,GREEN_PAVILION,GREEN_ARRIVAL,GREEN_PARLEY)
        points['170']['story_steps'] = (GREEN_ESCAPE,GREEN_ROUTE,GREEN_FAREWELL)
        for slot in GREEN_ARRIVALS:
            points[slot]['story_steps'] = (GREEN_ARRIVAL,GREEN_PARLEY)
        if self.step>=GREEN_PAVILION:
            self.place('4')
        if self.step>=GREEN_PARLEY:
            for slot in GREEN_ARRIVALS:
                self.place(slot)
        if self.step>=GREEN_FAREWELL:
            self.place('170')

    def place(self,slot):
        x,y,_,layer,*_ = self.routes[slot][-1]
        self.d.c.npcs.points[slot].update(x=x,y=y,layer=layer)

    def start(self):
        return self.sync_panel()

    def sync_panel(self):
        step = self.step
        section = 1+int(step>=GREEN_ARRIVAL)+int(step>=GREEN_ESCAPE)
        mask = max(0,min(step,GREEN_ESCAPE)-GREEN_FIGHT)
        counts = [mask&1,(mask>>1).bit_count(),int(step>=GREEN_ARRIVAL)] + [0]*29
        fighting = GREEN_FIGHT<=step<GREEN_ESCAPE
        current = section,counts,fighting
        if current==self.panel:
            return []
        previous = self.panel[0] if self.panel else None
        packets = self._panel_packets(section,previous,counts)
        if fighting!=(self.panel[2] if self.panel else False):
            packets.append(self.d._camp(self.enemies if fighting else []))
        self.panel = current
        return packets

    def defeated(self,row,slot):
        mask = row['bits']-GREEN_FIGHT
        if row['quest']!=self.spec.quest or not 0<=mask<GREEN_ESCAPE-GREEN_FIGHT or not 5<=slot<=27:
            raise ValueError('绿竹楼击败与当前战斗阶段不符')
        mark = 1<<(slot-5)
        if mask&mark:
            raise ValueError('绿竹楼目标已经击败')
        row['bits'] = GREEN_FIGHT+(mask|mark)

    def move_cast(self, slots, *opening):
        packets = []
        if self.tracks is None:
            self.tracks = SceneTracks(self.d,{slot:self.routes[slot] for slot in slots})
            self.started = self.d.clock()
            packets.extend(self.cue(cue) for cue in opening)
        elapsed = self.d.clock()-self.started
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
        if self.step==GREEN_DONE:
            return d.c.instances._leave(f'gaibang-lvzhu:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        step = self.step
        for actor,node in d.dungeon_units.items():
            if node['visible'] and node['hp'][0]<=0:
                packets.append(build_npc_leave(actor))
                node['visible'] = False
        if GREEN_FIGHT<=step<GREEN_ESCAPE:
            if not d.dungeon_units and (sample:=d._sample()):
                remaining = [r for r in self.enemies if not (step-GREEN_FIGHT)&(1<<(r['boss_id']-5))]
                packets.extend(self.wave.spawn(remaining,sample[1][2]))
            return packets
        d.dungeon_units.clear()

        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            return [*packets,*self.sync_panel()]
        if step in GREEN_AREAS:
            sample = d._sample()
            if sample and sample[0][3]==0 and contains_row(GREEN_AREAS[step],sample[0][:3]):
                self.advance()
                packets.extend(self.sync_panel())
            return packets
        if step==GREEN_FOLLOW:
            return [*packets,*self.move_cast(('4',),1713)]
        if step==GREEN_ARRIVAL:
            return [*packets,*self.move_cast(GREEN_ARRIVALS)]
        if step==GREEN_ROUTE:
            return [*packets,*self.move_cast(('170',),1731)]
        lines = GREEN_LINES[step]
        world = d.c.npcs
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values())<=world.visible:
            return packets
        return [*packets,*self.dialogue([(duration,[self.cue(cue,actors.get(slot,0))])
                                         for duration,cue,slot in lines])]

    def leave(self):
        packets = [self.cue(1415)]
        if GREEN_FIGHT<=self.step<GREEN_ESCAPE:
            packets.append(self.d._camp())
        return packets


NIGHT_ENTRY = dict(shape='AREA_SHAPE_CIRCLE',x=200647,y=147404,radius=500)
NIGHT_START, NIGHT_LISTEN, NIGHT_MOVIE, NIGHT_LANDING, NIGHT_DONE = range(5)
# 原字幕906从第63秒显示5秒。
NIGHT_MOVIE_SECONDS = 68
NIGHT_LINES = {
    NIGHT_START:((1.8,873,0),(0,880,0),(1.499,883,505),(3,235,0),(2,241,0),(5,247,0)),
    # 502是青竹帮佟伍，503是执掌刑堂的骆子渔。
    NIGHT_LISTEN:((1.8,253,0),(8.199,259,503),(9.793,265,502),(7.945,271,503),
                  (7.814,277,502),(2,289,0),(12.156,283,503),(6.292,295,502),
                  (5.41,301,503),(3,305,0),(3.505,310,503)),
}


class EldersHall(SceneDialogue):
    def start(self):
        packets = self._panel_packets(1,None,[0]*32)
        if self.step<NIGHT_LANDING:
            packets.append(self.cue(542))
        return packets

    def poll(self):
        from native_travel_catalog import tables,transfer_location
        d = self.d
        if d.store.state.travel['pending'] or d.store.state.powers[0][0]<=0:
            return []
        step = self.step
        if step==NIGHT_DONE:
            return d.c.instances._leave(f'gaibang-elders:{d.instance}'.encode())
        if self.next_line:
            packets = self.play_due()
            if packets is not None:
                return packets
            self.advance()
            self.next_line = 0
            return []
        if step==NIGHT_MOVIE:
            return self.dialogue(((1,[self.cue(339)]),(NIGHT_MOVIE_SECONDS,[self.cue(320)])))
        if step==NIGHT_LANDING:
            landing = transfer_location(tables()[1][self.spec.entrance])
            if d.context['location']!=landing:
                from uuid import uuid4
                context = dict(d.context,phase='loading',location=landing)
                packets = d.c.travel.change_instance(landing,context,uuid4().hex+uuid4().hex,replace_instance=True)
                return [*d.c.instances._leave_designer(),*packets]
            return self.dialogue(((.5,[self.cue(358)]),(5,[self.cue(385)])))
        if step==NIGHT_START:
            sample = d._sample()
            if not sample or sample[0][3]!=0 or not contains_row(NIGHT_ENTRY,sample[0][:3]):
                return []
        lines = NIGHT_LINES[step]
        world = d.c.npcs
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values())<=world.visible:
            return []
        return self.dialogue([(delay,[self.cue(cue,actors.get(slot,0))]) for delay,cue,slot in lines])

    def leave(self):
        # 原385同时归还环境控制并结束场景；离场成员通知会收起倒计时。
        return [self.cue(385),self.cue(48)] if self.step<NIGHT_DONE else [self.cue(48)]


BAIT = 10501032


def give_taotao_bait(instance, request):
    import copy
    from native_purchase_store import Offer,PurchaseError
    from npc_protocol import build_npc_function_response
    from quest_protocol import build_events

    mall = instance.mall
    state = mall.store.state
    row = state.story_opening
    npc,fn = request['npc'],request['function_id']
    rejected = [build_npc_function_response(npc,fn,error=-1)]
    if (not instance.gameplay or instance.context or state.travel['pending'] or state.powers[0][0]<=0
            or request['params'] or row.get('quest') not in (28848,28849,28821)
            or instance.npcs.map_id!=10003 or instance.npcs.talking!=npc
            or any(item.template_id==BAIT for item in state.items)):
        return rejected
    point = instance.npcs.interaction_point(npc)
    if not point or (point['instance_id'],point['template_id'])!=(220,10117098):
        return rejected
    updated = copy.deepcopy(state)
    offer = Offer('story.28821',BAIT,1,'points',0,1)
    try:
        mall.store._offer(offer)
        mall.store._deliver(updated,offer,1)
    except PurchaseError:
        return rejected
    if row['quest']==28848:
        updated.story_opening['bits'] |= 1
    mall.store._commit(updated)
    mall._restore()
    instance.npcs.talking = None
    return [build_npc_function_response(npc,fn,error=0),build_npc_leave_talk(npc),
            *mall.snapshot_packets(),*([build_events([(1,(28848,0,1,None))])] if row['quest']==28848 else [])]
