"""燕云《夜幕之下》，原事件 12008。"""
from bisect import bisect_right
from copy import deepcopy
from math import atan2, cos, hypot, radians, sin

import entity_protocol as wire
from native_system_chat import build_system_chat
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import SceneTracks
from story_tianlei_dream import within


BRIEFING, SEARCH = range(2)
FOUND = SEARCH + (1 << 3) - 1
DONE = FOUND + 1
DISCOVERY = (37508,37510,37512)


class YanyunBenma(CollectingDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_opening import SHARED_STAGES

        self.stage = SHARED_STAGES[str(spec.quest)]
        self.panel_step = None
        self.chests = {}
        for index,data in enumerate(self.stage['chests']):
            obj = StoryObject(**data)
            entity = self.create_entity(obj)
            self.chests[entity.actor] = 1 << index, obj, entity
        self.patrols = {
            slot:SceneTracks(dungeon,{slot:route+route[-2::-1]})
            for slot,route in self.stage['patrol'].items()
        }
        self.patrol_start = dungeon.clock()
        self.headings = {}
        self.disguised = False
        self.hazard = None
        dungeon.c.npcs.points['45']['story_steps'] = (BRIEFING,)

    @property
    def searched(self):
        return min(max(0,self.step-SEARCH),7)

    @property
    def collection_object(self):
        return self.chests[self.entity.actor][1]

    def panel_packets(self):
        if self.panel_step == self.step:
            return []
        counts = [0]*32
        for i in range(3):
            counts[i+1] = int(bool(self.searched & (1 << i)))
        packets = self._panel_packets(1,1 if self.panel_step is not None else None,counts)
        self.panel_step = self.step
        return packets

    def chest_packets(self,visible):
        return [wire.build_enter(entity) if visible else wire.build_leave(entity.actor)
                for bit,_,entity in self.chests.values() if not self.searched & bit]

    def start(self):
        packets = [*self.panel_packets(),self.cue(37445)]
        if self.step == BRIEFING:
            return [*packets,self.cue(13186)]
        if self.step < FOUND:
            return [*packets,self.cue(12869),*self.chest_packets(True)]
        return packets

    def patrol(self):
        elapsed = self.d.clock()-self.patrol_start
        packets = []
        for slot,track in self.patrols.items():
            times = track.times[slot]
            phase = elapsed % times[-1]
            packets.extend(track.poll(phase))
            leg = bisect_right(times,phase)-1
            start,end = track.routes[slot][leg:leg+2]
            self.headings[slot] = atan2(end[1]-start[1],end[0]-start[0])
        return packets

    def in_zones(self,sample,zones):
        return any(abs(sample[2]-zone['z']) <= zone['height'] and within(zone,sample) for zone in zones)

    def exposure(self,sample):
        if self.in_zones(sample,self.stage['torches']):
            return 'torch'
        world = self.d.c.npcs
        x,y,z,layer = sample
        for slot,(angle,front,back,vertical) in self.stage['guards'].items():
            guard = world.points[slot]
            if guard['layer'] != layer:
                continue
            dx,dy = x-guard['x'],y-guard['y']
            distance = hypot(dx,dy)
            if distance > max(front,back):
                continue
            heading = self.headings.get(slot,guard['heading'])
            limit = front if dx*cos(heading)+dy*sin(heading) >= distance*cos(radians(angle/2)) else back
            height = world.height_details.get(slot)
            guard_z = height['physical_z'] if height else guard['position']['z']
            if limit and distance <= limit and abs(z-guard_z) <= limit*vertical/100:
                return 'guard'
        return None

    def near(self):
        if not self.disguised:
            return False
        sample = self.d._sample()
        return sample is not None and self.exposure(sample[0]) is None and super().near()

    def handle(self,mid,inner):
        if mid != wire.ACTIVATE_REQ:
            return super().handle(mid,inner)
        actor = self.d.mall.actor
        selected = wire.decode_activate(inner,actor)
        rid = next((rid for rid in selected if rid in self.chests),None)
        if rid is None:
            return None
        bit,_,entity = self.chests[rid]
        if (not SEARCH <= self.step < FOUND or self.next_line or self.searched & bit or
                self.finish_at is not None and self.entity.actor != rid):
            return [wire.build_activate_notify(rid,actor,-1)]
        self.entity = entity
        return super().handle(mid,inner)

    def advance(self):
        if self.finish_at is None:
            return super().advance()
        state = deepcopy(self.d.store.state)
        state.story_opening['bits'] = SEARCH+(self.searched | self.chests[self.entity.actor][0])
        self.d.store._commit(state)

    def departure(self):
        return self.dialogue(((3,[self.cue(13012),self.cue(13074)]),(1,[self.cue(37480)])))

    def collection_finished(self,step):
        bit = self.searched ^ (step-SEARCH)
        packets = [*self.panel_packets(),self.cue(DISCOVERY[bit.bit_length()-1])]
        if self.step == FOUND:
            return [*packets,*self.departure()]
        line = 37529 if self.searched.bit_count()==1 else 37530
        return [*packets,*self.dialogue(((3,[self.cue(line)]),))]

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step == DONE:
            return d.c.instances._leave(f'yanyun-benma:{d.instance}'.encode())
        if d.store.state.powers[0][0] <= 0:
            return self.cancel()
        motion = self.patrol()
        position = d._sample()
        if position is None:
            return motion
        sample = position[0]
        if self.step == BRIEFING:
            if self.next_line:
                due = self.play_due()
                if due is not None:
                    return [*motion,*due]
                self.advance()
                self.next_line = 0
                return [*motion,*self.panel_packets(),*self.chest_packets(True)]
            if not within(self.stage['briefing'],sample):
                return motion
            gender = bytes.fromhex(d.c.role['model'])[3]
            line, duration = ((37485,5),(37487,4),(37537,4))[gender]
            return [*motion,*self.dialogue(((1.5,[self.cue(12869)]),(6,[self.cue(37490)]),
                                            (duration,[self.cue(line)]),(4,[self.cue(13193)])))]
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*motion,*due]
            if self.step == FOUND:
                self.advance()
                self.next_line = 0
                return [*motion,*self.panel_packets()]
            self.next_line = 0
        if self.step == FOUND:
            return [*motion,*self.departure()]

        hazard = self.exposure(sample)
        if hazard:
            if self.disguised or hazard == 'guard' and self.hazard != hazard:
                motion.extend([self.cue(37455),self.cue(37458)] if hazard == 'guard' else [self.cue(37514)])
            motion.extend(self.cancel())
            self.disguised = False
        elif not self.disguised and self.in_zones(sample,self.stage['cover']):
            self.disguised = True
            motion.append(build_system_chat('【夜幕之下】已获得伪装。',server_time=int(d.store.wall_clock())))
        self.hazard = hazard
        if self.finish_at is not None:
            motion.extend(self.collect())
        return motion

    def leave(self):
        chests = self.chest_packets(False) if self.step>=SEARCH else []
        return [*self.cancel(),*chests,self.cue(1825),self.cue(13018)]
