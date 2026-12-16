"""藏经崖静坐、追踪刀客与大无相丸。"""
from math import radians

from identity_fishing_regions import contains_row
from native_air_fact import project
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


ENTRY, MEDITATE, OBSERVE, QUESTION, CHASE, AIRBORNE, CONFRONT, DUEL, INTERROGATE, DONE = range(10)
SEAT = dict(shape='AREA_SHAPE_CIRCLE',x=168099,y=223857,radius=400)
QUESTION_AREA = dict(shape='AREA_SHAPE_CIRCLE',x=172769,y=224996,radius=300)
LANDING = dict(shape='AREA_SHAPE_CIRCLE',x=167765,y=235862,radius=300)
LINES = {
    ENTRY:((0,658725,0),(5,651072,0),(0,658716,0)),
    OBSERVE:((5,651086,0),(2,658357,0),(0,658583,0)),
    QUESTION:((0,658528,0),(6,658538,0),(2,658541,5),(0,658776,0),(0,658561,0),(2,658738,0)),
    CONFRONT:((0,658662,0),(5,658633,0),(2,658636,5),(0,658641,0),(0,658778,0)),
    INTERROGATE:((0,658413,0),(2,651136,0),(6.542,651140,9),(7,651143,0),(9.066,651146,9),
                 (0,658431,0),(4,651152,0),(0,658425,0),(4,651155,0),(5,651158,0),(5,658741,0)),
}


class CliffMystery(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS

        stage = SCHOOLS[6]['stages'][str(spec.quest)]
        self.rows = battle_rows(stage['combat_points'])
        self.speed = int(self.rows[0]['original_definition']['attributes']['nSpeed'])
        self.waypoints = stage['chase_track']
        self.query = None
        self.tracks = None
        self.panel = None
        self.wave = SceneWave(dungeon,radians(120))
        points = dungeon.c.npcs.points
        points['3']['story_steps'] = (OBSERVE,QUESTION)
        points['5']['story_steps'] = (QUESTION,CHASE,AIRBORNE,CONFRONT)
        points['9']['story_steps'] = (INTERROGATE,)
        if self.step>=CONFRONT:
            x,y = self.waypoints[-1]
            points['5'].update(x=x,y=y,layer=0)

    def start(self):
        return [*self.sync_panel(),self.cue(658443),self.cue(651052)]

    def sync_panel(self):
        step = self.step
        section = 1+sum(step>=p for p in (OBSERVE,CHASE,DUEL,INTERROGATE))
        counts = [0]*32
        for slot,when in ((3,OBSERVE),(6,CONFRONT),(7,INTERROGATE),(10,DONE)):
            counts[slot-1] = int(step>=when)
        current = section,counts
        if current==self.panel:
            return []
        previous = self.panel
        packets = self._panel_packets(section,previous[0] if previous else None,counts)
        if section!=(previous[0] if previous else 1) and section in (4,5):
            packets.append(self.d._camp(self.rows if section==4 else []))
        self.panel = current
        return packets

    def defeated(self,row,slot):
        if row['quest']!=self.spec.quest or row['bits']!=DUEL or slot!=5:
            raise ValueError('藏经崖击败与当前刀客不符')
        row['bits'] = INTERROGATE

    def chase(self):
        d = self.d
        world = d.c.npcs
        scope = d.mall.actor,d.context['map_id'],d.scene,d.instance
        sample = d.entry_sample(d.scene,d.mall.actor,d.context['map_id'])
        if not sample:
            return []
        air = project({'scope':scope},sample).get('original_native_is_air')
        packets = []
        if self.step==CHASE and air is True:
            self.advance()
        if self.tracks is None:
            if self.query is None:
                start = world.points['5']
                points = [dict(key=str(i),x=x,y=y,layer=0) for i,(x,y) in
                          enumerate(([start['x'],start['y']],*self.waypoints))]
                ticket = d.terrain.request(d.scene,d.mall.actor,d.context['map_id'],points,sample['position'][2])
                if ticket:
                    self.query = ticket,d.clock()+2,points
                return []
            ticket,deadline,points = self.query
            result = d.terrain.take(ticket)
            if result is None and d.clock()<deadline:
                return []
            self.query = None
            if not result or result['scene']!=d.scene:
                return []
            heights = {p['key']:p['physical_z'] for p in result['points'] if p['ok']}
            if any(p['key'] not in heights for p in points):
                return []
            route = [[p['x'],p['y'],heights[p['key']],0,self.speed,0,False] for p in points]
            self.tracks = SceneTracks(d,{'5':route})
            self.started = d.clock()
        elapsed = d.clock()-self.started
        packets.extend(self.tracks.poll(elapsed))
        if (self.step==AIRBORNE and air is False and sample['position'][3]==0
                and elapsed>=self.tracks.times['5'][-1] and contains_row(LANDING,sample['physical_position'])):
            self.advance()
            packets.extend(self.sync_panel())
        return packets

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'shaolin-cliff:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        step = self.step
        if step==DUEL:
            if not d.dungeon_units and (sample:=d._sample()):
                packets.extend(self.wave.spawn(self.rows,sample[1][2]))
            return packets
        packets.extend(build_npc_leave(actor) for actor,node in d.dungeon_units.items() if node['visible'])
        d.dungeon_units.clear()
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            return [*packets,*self.sync_panel()]
        if step in (ENTRY,MEDITATE,QUESTION):
            sample = d._sample()
            area = QUESTION_AREA if step==QUESTION else SEAT
            inside = sample and sample[0][3]==0 and contains_row(area,sample[0][:3])
            if step==MEDITATE:
                story = d.c.calendar.force_quick.story
                if not inside:
                    story.meditation = None
                elif story.meditated(d.store.state.story_opening,{'target':0},instance=d.instance):
                    story.meditation = None
                    self.advance()
                    packets.extend(self.sync_panel())
                return packets
            if not inside:
                return packets
        if step in (CHASE,AIRBORNE):
            return [*packets,*self.chase()]
        world = d.c.npcs
        if step==OBSERVE and world.points['3']['actor'] not in world.visible:
            return packets
        lines = LINES[step]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values())<=world.visible:
            return packets
        return [*packets,*self.dialogue([(seconds,[self.cue(cue,actors.get(slot,0))])
                                        for seconds,cue,slot in lines])]

    def leave(self):
        packets = [self.cue(658716),self.cue(648909)]
        if self.step==DUEL:
            packets.append(self.d._camp())
        return packets
