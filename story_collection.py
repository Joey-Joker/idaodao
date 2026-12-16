"""私有剧情位面中按原实体模板操作机关。"""
from dataclasses import dataclass
import hashlib
import math

import entity_protocol as wire
from skill_protocol import request_body
from story_dialogue import SceneDialogue


@dataclass(frozen=True)
class StoryObject:
    instance: int
    template: int
    name: str
    position: tuple
    direction: int
    skill: int
    duration_ms: int
    radius: int
    layer: int = 0


class CollectingDialogue(SceneDialogue):
    def __init__(self,dungeon,scene):
        super().__init__(dungeon,scene)
        self.entity = self.finish_at = None

    @property
    def collection_object(self):
        return self.objects[self.step]

    def near(self):
        sample = self.d.c.npcs._refresh_native_position()
        obj = self.collection_object
        return sample is not None and sample['position'][3] == self.entity.layer and math.dist(sample['physical_position'],obj.position) <= obj.radius

    def cancel(self):
        if self.finish_at is None:
            return []
        self.finish_at = None
        return [wire.build_collect_phase(self.collection_object.skill,self.d.mall.actor,self.entity.actor,0x200)]

    def handle(self, mid, inner):
        d = self.d
        if mid == 0x17c and self.finish_at is not None:
            if int.from_bytes(inner[16:24],'big') != d.mall.actor or request_body(mid,inner) != b'\0':
                raise ValueError('剧情机关取消请求不符')
            return self.cancel()
        if mid != wire.ACTIVATE_REQ:
            return None
        return self.activate(wire.decode_activate(inner,d.mall.actor))

    def activate(self,selected):
        d = self.d
        if self.entity is None or self.entity.actor not in selected:
            return None
        rid = self.entity.actor
        if (selected != (rid,) or not d.active() or d.store.state.travel['pending'] or
                d.store.state.powers[0][0] <= 0 or d.c.movement.moving or not self.near()):
            return [wire.build_activate_notify(rid,d.mall.actor,-1)]
        if self.finish_at is not None:
            return []
        obj = self.collection_object
        self.finish_at = d.clock()+obj.duration_ms/1000
        return [wire.build_collect_phase(obj.skill,d.mall.actor,rid,2,obj.duration_ms)]

    def create_entity(self,obj):
        d=self.d
        digest = hashlib.sha256(f'story:{d.scene}:{d.mall.actor}:{obj.instance}'.encode()).digest()
        rid = (3<<48) | int.from_bytes(digest[:6],'big')
        return wire.InteractEntity(obj.template,rid,obj.instance,*obj.position,0,layer=obj.layer,name=obj.name,
                                   direction=math.radians(obj.direction),owners=(d.mall.actor,))

    def collect(self):
        d,step = self.d,self.step
        obj = self.collection_object
        if self.entity is None:
            self.entity = self.create_entity(obj)
            return [wire.build_enter(self.entity)]
        if self.finish_at is None:
            return []
        if not self.near() or d.store.state.powers[0][0] <= 0:
            return self.cancel()
        if d.clock() < self.finish_at:
            return []
        rid = self.entity.actor
        self.advance()
        self.entity = self.finish_at = None
        return [wire.build_collect_phase(obj.skill,d.mall.actor,rid,0x400),
                wire.build_activate_notify(rid,d.mall.actor,0),wire.build_leave(rid),*self.collection_finished(step)]

    def leave(self):
        packets = self.cancel()
        if self.entity:
            packets.append(wire.build_leave(self.entity.actor))
        return packets
