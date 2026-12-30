"""徐海《比试脚力》，原藏月湾事件16105。"""
import copy

from identity_fishing_regions import contains_row
from native_air_fact import project
from npc_protocol import build_npc_function_response,build_npc_leave_talk
from story_chaolu_peak import flight
from story_dialogue import SceneDialogue,SceneTracks


MEET, READY, RACING, WIN, LOSS, DONE = range(6)
START_RACE = 1010913601
RUNNER = '696'
FINISHER = '816'
CUES = {3:281,4:284,5:288}


def ready_to_race(inst,request):
    npc,fn = request['npc'],request['function_id']
    state = inst.mall.store.state
    context = inst.context
    point = inst.npcs.interaction_point(npc) if inst.npcs.talking==npc else None
    if (not inst.gameplay or not context or context['phase']!='active' or request['params']
            or (inst.npcs.map_id,context['map_id'],context['plane_id'])!=(11311,11311,508315)
            or (state.story_opening.get('quest'),state.story_opening.get('bits'))!=(14423,MEET)
            or state.travel['pending'] or state.powers[0][0]<=0 or not point
            or (point['instance_id'],point['template_id'])!=(696,10109136)):
        return [build_npc_function_response(npc,fn,error=-1)]
    updated = copy.deepcopy(state)
    updated.story_opening['bits'] = READY
    inst.mall.store._commit(updated)
    inst.npcs.talking = None
    return [build_npc_function_response(npc,fn,error=0),build_npc_leave_talk(npc)]


class CangyueRace(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_opening import SHARED_STAGES

        self.stage = SHARED_STAGES[str(spec.quest)]
        self.route = self.stage['route']
        self.track = SceneTracks(dungeon,{RUNNER:self.route})
        milestones = self.stage['milestones']
        self.pending_cues = [(self.track.times[RUNNER][i],CUES[message]) for i,message in milestones]
        self.finish_time = self.pending_cues[-1][0]
        self.started = None
        self.player_won = None
        self.panel = None
        points = dungeon.c.npcs.points
        points[RUNNER]['story_steps'] = (MEET,READY,RACING,LOSS)
        points[FINISHER]['story_steps'] = (WIN,)
        if self.step==LOSS:
            self.place_runner()

    def place_runner(self):
        x,y,z,layer,*_ = self.route[-1]
        world = self.d.c.npcs
        world.points[RUNNER].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))
        if RUNNER in world.height_details:
            height = world.height_details[RUNNER]
            height.update(physical_z=z,wire_z=round(z/height['z_factor']))
            world.heights[RUNNER] = height['wire_z']

    def panel_packets(self):
        step = self.step
        counts = [int(step>=READY),0,0,int(step>=WIN),*([0]*28)]
        section = 1 if step<READY else 2
        current = section,counts
        if self.panel==current:
            return []
        previous,self.panel = self.panel,current
        return self._panel_packets(section,previous[0] if previous else None,counts)

    def start(self):
        return [*self.panel_packets(),self.cue(569)]

    def finish_sample(self):
        d = self.d
        sample = d.entry_sample(d.scene,d.mall.actor,d.context['map_id'])
        finish = self.stage['finish']
        if not sample or sample['position'][3]!=finish['layer']:
            return False
        pos = sample['physical_position']
        if abs(pos[2]-finish['z'])>self.stage['finish_height'] or not contains_row(finish,pos):
            return False
        scope = d.mall.actor,d.context['map_id'],d.scene,d.instance
        return project({'scope':scope},sample).get('original_native_is_air') is False

    def set_result(self,step):
        state = copy.deepcopy(self.d.store.state)
        state.story_opening['bits'] = step
        if step==DONE:
            state.travel['instance']['phase'] = 'complete'
        self.d.store._commit(state)

    def run(self):
        d = self.d
        world = d.c.npcs
        actor = world.points[RUNNER]['actor']
        if self.started is None:
            self.started = d.clock()
        elapsed = d.clock()-self.started
        at_finish = self.finish_sample()
        if at_finish and elapsed>=self.finish_time:
            self.set_result(WIN if self.player_won else LOSS)
        old = self.track.legs.get(RUNNER)
        packets = self.track.poll(elapsed)
        current = self.track.legs.get(RUNNER)
        if current and current!=old and current[1] and current[0]+1<len(self.route):
            leg = current[0]
            a,b = self.route[leg:leg+2]
            if b[6]:
                packets.append(flight(actor,(a[:4],b[:4]),world.height_details[RUNNER]['z_factor']))
        while self.pending_cues and elapsed>=self.pending_cues[0][0]:
            _,cue = self.pending_cues.pop(0)
            packets.append(self.cue(cue,actor))
        if not at_finish:
            return packets
        if self.player_won is None:
            self.player_won = elapsed < self.finish_time
        if elapsed>=self.finish_time:
            self.place_runner()
        return packets

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        packets = self.panel_packets()
        if self.step==DONE:
            return [*packets,*d.c.instances._leave(f'xuhai-cangyue-race:{d.instance}'.encode())]
        if d.store.state.powers[0][0]<=0 or self.step==MEET:
            return packets
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            if self.step==READY:
                self.advance()
            else:
                self.set_result(DONE)
            self.next_line = 0
            return [*packets,*self.panel_packets()]
        world = d.c.npcs
        if self.step==READY:
            actor = world.points[RUNNER]['actor']
            if actor in world.visible:
                return [*packets,*self.dialogue([
                    (1.8,[self.cue(1453)]),(3,[self.cue(1490)]),(3,[self.cue(1496)]),
                    (3,[self.cue(1504)]),(1,[self.cue(1520)]),(0.5,[self.cue(1516)]),
                    (4.2,[self.cue(380,actor)]),(2,[self.cue(388)]),
                ])]
            return packets
        if self.step==RACING:
            return [*packets,*self.run()]
        slot = FINISHER if self.step==WIN else RUNNER
        actor = world.points[slot]['actor']
        if actor not in world.visible or not self.finish_sample():
            return packets
        if self.step==WIN:
            return [*packets,*self.dialogue([
                (0.2,[self.cue(1002)]),(6.8,[self.cue(1014,actor)]),(3,[self.cue(1020)]),
                (5.2,[self.cue(1026,actor)]),(3,[self.cue(1032)]),
            ])]
        return [*packets,*self.dialogue([
            (1.8,[self.cue(1301)]),(4.6,[self.cue(1319,actor)]),(3,[self.cue(1325)]),
            (5.2,[self.cue(1331,actor)]),(4,[self.cue(1337)]),(0.5,[self.cue(1345)]),
        ])]

    def leave(self):
        return [self.cue(32)]

