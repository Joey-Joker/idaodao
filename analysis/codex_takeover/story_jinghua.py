"""移花《镜花水月》位面的问讯、飞渡和涧亭伏击。"""
from math import atan2, radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_function_response, build_npc_leave, build_npc_leave_talk
from skill_movement_protocol import MovePoint, build_big_jump_path
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import SceneTracks, SceneWave


FIRST, FIRST_FIGHT, BOTTLE, BOTTLE_LINE, CASUAL, PLAYFUL, SERIOUS, SERIOUS_FIGHT = range(1,9)
EMPTY, NERVOUS, NERVOUS_FIGHT, LETTER, CALM, CLIFF, FLIGHT, PAVILION, REVEAL, AMBUSH = range(9,19)
AFTERMATH = AMBUSH+(1<<10)-1
DONE = AFTERMATH+1

# 原菜单根、叶、人物实例及引路段。前三个对质选项的组参数1、2、3进入战斗。
QUESTIONS = {
    FIRST:(5,1012010100,1012010102,90005),
    CASUAL:(4,1012011100,1012011104,90006),
    PLAYFUL:(7,1012011000,1012011001,90007),
    SERIOUS:(3,1012010800,1012010802,90008),
    NERVOUS:(6,1012010900,1012010902,90009),
    CALM:(2,1012011200,1012011205,90010),
}
QUESTION_FUNCTIONS = {q[2] for q in QUESTIONS.values()}
SUSPECTS = {FIRST_FIGHT:5,SERIOUS_FIGHT:3,NERVOUS_FIGHT:6}

# 13557的AreaCfg 101236052及DragonJumpPoint 307301810，第0层。
TAKEOFF = dict(shape='AREA_SHAPE_CIRCLE',x=179633,y=217583,radius=360)
LANDING = (195204,213888,24220)
LANDING_AREA = dict(shape='AREA_SHAPE_CIRCLE',x=LANDING[0],y=LANDING[1],radius=1000)
PAVILION_AREA = dict(shape='AREA_SHAPE_CIRCLE',x=197588,y=213286,radius=800)

# Common_93405742，角色气泡时长取原ChatTable。
DIALOGUES = {
    0:((4,650945,0),(0,649902,0)),
    BOTTLE_LINE:((4,651859,0),(2,651866,0)),
    EMPTY:((3,650883,0),(2,651228,0)),
    LETTER:((4,650915,0),(5,651224,0)),
    REVEAL:((0,649944,0),(0,650958,0),(6.213,649947,9),(6.922,650973,10),
            (9.194,650977,9),(1,650985,0),(0,649336,0),(2.277,651004,8),
            (1.812,651015,9),(3.222,651019,8),(9.258,651023,9),
            (14.04,651027,8),(0,651816,9),(4.221,651031,9),
            (0,651832,0),(5,651035,0),(0,651069,0)),
    AFTERMATH:((0,651085,0),(0,651091,0),(2.638,651095,9),(3.2,651099,10),
              (5.006,651103,9),(1.218,651107,10),(.837,651112,9),
              (.549,651116,8),(1,651077,0),(0,651148,0),(0,651158,9),
              (1.439,651151,9),(0,651853,0),(3.034,651155,8),
              (8.32,651161,9),(7.024,651165,9),(8.362,651169,9),
              (1.589,651173,8),(0,649104,0),(5,2547,0)),
}


class JinghuaStory(CollectingDialogue):
    objects = {BOTTLE:StoryObject(40003,10120008,'醉心花毒药',(162304,220269,17341),270,900202,1000,200)}

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS

        stage = SCHOOLS[9]['stages'][str(spec.quest)]
        self.routes = stage['guide_paths']
        rows = battle_rows(stage['combat_points'])
        self.enemies = {r['boss_id']:r for r in rows}
        # 对质后的三个伪装弟子使用剧情敌对阵营，原血量与定力照表。
        for slot in SUSPECTS.values():
            self.enemies[slot]['original_definition']['attributes'].update(dwGang='9',dwAttitude='2')
        self.wave = SceneWave(dungeon,radians(270))
        self.current_wave = None
        self.panel = None
        self.walk = None
        self.walk_step = None
        self.jump_issued = False
        self.flight_landing = None
        self.terrain_query = None
        world = dungeon.c.npcs
        for stage_id,slot in SUSPECTS.items():
            world.points[str(slot)]['story_before_progress'] = stage_id
        previous = [route for step,(_,_,_,route) in QUESTIONS.items() if self.step>step]
        if self.step>=PAVILION:
            previous.append(90011)
        if previous:
            x,y,*_ = self.routes[str(previous[-1])][-1]
            world.points['8'].update(x=x,y=y)
        # 去涧亭后的对话在两人原走位的终点发生。
        if self.step>REVEAL:
            for slot,route in (('9','90002'),('10','90003')):
                x,y,*_ = self.routes[route][-1]
                world.points[slot].update(x=x,y=y)

    def start(self):
        return [*self.sync_panel(),self.cue(649226),self.cue(649231)]

    def sync_panel(self):
        step = self.step
        counts = [0]*32
        counts[9] = sum(step>=n for n in (BOTTLE_LINE,EMPTY,LETTER))
        counts[14] = int(step>=PAVILION)
        counts[5] = int(step>=REVEAL)
        counts[6] = (max(0,min(step,AFTERMATH)-AMBUSH)).bit_count()
        counts[7] = int(step>=DONE)
        section = 1 if step<CLIFF else 2 if step<PAVILION else 3 if step<AMBUSH else 4 if step<AFTERMATH else 5
        if self.panel==(section,counts):
            return []
        previous = self.panel[0] if self.panel else None
        packets = self._panel_packets(section,previous,counts)
        self.panel = section,counts
        return packets

    def choose(self,req):
        d = self.d
        world = d.c.npcs
        step = self.step
        choice = QUESTIONS.get(step)
        rid,fn = req['npc'],req['function_id']
        point = world.interaction_point(rid) if world.talking==rid else None
        if (not choice or fn!=choice[2] or req['params'] or not point
                or (point['instance_id'],point['template_id'])!=(choice[0],choice[1]//100)
                or not self.guide_arrived(step) or d.store.state.travel['pending'] or d.store.state.powers[0][0]<=0):
            return [build_npc_function_response(rid,fn,error=-1)]
        self.advance()
        packets = [build_npc_function_response(rid,fn,error=0),build_npc_leave_talk(rid)]
        if self.step in SUSPECTS:
            world.visible.remove(rid)
            packets.append(build_npc_leave(rid))
        return [*packets,*self.sync_panel()]

    def guide_arrived(self,step):
        return (self.walk_step==step and self.d.clock()-self.walk_started>=self.walk.times['8'][-1])

    def guide(self,step,route):
        now = self.d.clock()
        if self.walk_step!=step:
            self.walk = SceneTracks(self.d,{'8':self.routes[str(route)]})
            self.walk_started,self.walk_step = now,step
        return self.walk.poll(now-self.walk_started)

    def defeated(self,row,slot):
        step = row['bits']
        if row['quest']!=self.spec.quest:
            raise ValueError('镜花水月战斗与当前任务不符')
        if SUSPECTS.get(step)==slot:
            row['bits']+=1
            return
        if not AMBUSH<=step<AFTERMATH or not 11<=slot<=20:
            raise ValueError('镜花水月战斗与当前目标不符')
        mark = 1 << (slot-11)
        if (step-AMBUSH)&mark:
            raise ValueError('沧浪岛狂徒已击败')
        row['bits'] = AMBUSH+((step-AMBUSH)|mark)

    def collection_finished(self,step):
        return self.sync_panel()

    def flight(self,sample):
        d = self.d
        physical,wire = sample
        if physical[3]!=0:
            return []
        if contains_row(LANDING_AREA,physical[:3]) and abs(physical[2]-LANDING[2])<=200:
            self.advance()
            return self.sync_panel()
        if not contains_row(TAKEOFF,physical[:3]):
            self.jump_issued = False
            return []
        if self.jump_issued:
            return []
        if self.flight_landing is None:
            if self.terrain_query is None:
                points=[dict(key='crossing',x=LANDING[0],y=LANDING[1],layer=0)]
                ticket = d.terrain.request(d.scene,d.mall.actor,d.context['map_id'],points,wire[2])
                if ticket:
                    self.terrain_query = ticket,d.clock()+2
                return []
            ticket,deadline = self.terrain_query
            result = d.terrain.take(ticket)
            if result is None and d.clock()<deadline:
                return []
            self.terrain_query = None
            if not result or result['scene']!=d.scene:
                return []
            hit = next((p for p in result['points'] if p['ok']),None)
            if hit is None:
                return []
            self.flight_landing = MovePoint(*LANDING[:2],hit['wire_z'],0)
        self.jump_issued = True
        heading = atan2(LANDING[1]-physical[1],LANDING[0]-physical[0])
        return [build_big_jump_path(d.mall.actor,(MovePoint(*wire),self.flight_landing),
                                    heading,move_type=0,direction_sync=1)]

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'yihua-jinghua:{d.instance}'.encode())
        packets = self.sync_panel()
        packets.extend(combat())
        if d.store.state.powers[0][0]<=0:
            return [*packets,*self.cancel()]

        step = self.step
        wave = AMBUSH if AMBUSH<=step<AFTERMATH else step if step in SUSPECTS else None
        if self.current_wave is not None:
            for actor,node in d.dungeon_units.items():
                if node['visible'] and (wave!=self.current_wave or node['hp'][0]<=0):
                    packets.append(build_npc_leave(actor))
                    node['visible'] = False
            if wave!=self.current_wave:
                d.dungeon_units.clear()
                self.current_wave = None
        if wave is not None:
            sample = d._sample()
            if self.current_wave is None and sample:
                slots = [i for i in range(11,21) if not (step-AMBUSH)&(1<<(i-11))] if wave==AMBUSH else [SUSPECTS[wave]]
                born = self.wave.spawn([self.enemies[i] for i in slots],sample[1][2])
                if born:
                    self.current_wave = wave
                    packets.extend(born)
            return packets

        if step==BOTTLE:
            if self.entity is None:
                packets.append(self.cue(651872))
            return [*packets,*self.collect()]
        if step in QUESTIONS:
            return [*packets,*self.guide(step,QUESTIONS[step][3])]
        if step in (CLIFF,FLIGHT,PAVILION):
            sample = d._sample()
            if step==FLIGHT or step==PAVILION and self.walk_step==FLIGHT:
                packets.extend(self.guide(FLIGHT,90011))
            if not sample or sample[0][3]!=0:
                return packets
            if step==FLIGHT:
                return [*packets,*self.flight(sample)]
            area = TAKEOFF if step==CLIFF else PAVILION_AREA
            if contains_row(area,sample[0][:3]) and (step==CLIFF or self.walk is None or self.guide_arrived(FLIGHT)):
                self.advance()
                packets.extend(self.sync_panel())
            return packets

        world = d.c.npcs
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            return [*packets,*self.sync_panel()]
        if step==REVEAL:
            if self.walk_step!=step:
                self.walk = SceneTracks(d,{slot:self.routes[route] for slot,route in (('9','90002'),('10','90003'))})
                self.walk_step,self.walk_started = step,d.clock()
            elapsed = d.clock()-self.walk_started
            packets.extend(self.walk.poll(elapsed))
            if any(elapsed<times[-1] for times in self.walk.times.values()):
                return packets
        cues = DIALOGUES[step]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in cues if slot}
        if not set(actors.values())<=world.visible:
            return packets
        return [*packets,*self.dialogue([(seconds,[self.cue(code,actors[slot] if slot else 0)])
                                         for seconds,code,slot in cues])]

    def leave(self):
        return [*super().leave(),self.cue(648909)]
