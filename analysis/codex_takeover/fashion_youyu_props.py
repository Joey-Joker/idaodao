"""双人动作的限时召唤物和地面落点。"""
from dataclasses import dataclass
import hashlib
import math

from native_buff_protocol import build_buff_add,build_buff_remove
from npc_protocol import NpcSpawn,build_npc_leave,build_npc_spawn


@dataclass(frozen=True)
class AttachedProp:
    actor:int
    anchor:tuple
    seconds:int
    spawn:bytes
    effects:tuple[tuple[bytes,bytes],...]
    leave:bytes

    @property
    def packets(self):
        return (self.spawn,*(add for add,_ in self.effects))


@dataclass(frozen=True)
class GroundSummon:
    key:str
    template:int
    name:str
    level:int
    delay_ms:int
    seconds:int
    angle:int
    distance:int
    buffs:tuple[int,...]

    def point(self,context):
        # 沿用享榻的离线落点算法，角度相对于施放者当前朝向。
        x,y,_,layer=context['wire_position']
        angle=context['original_native_facing_radians']+math.radians(self.angle)
        return dict(key=self.key,x=round(x+self.distance*math.cos(angle)),
                    y=round(y+self.distance*math.sin(angle)),layer=layer)

    def attach(self,publication,point,wire_z):
        lease=publication.source
        seed=(self.key+':'+publication.token).encode()
        actor=(2<<48)|int.from_bytes(hashlib.sha256(seed).digest()[:6],'big')
        appearance=NpcSpawn(actor,self.template,point['x'],point['y'],wire_z,layer=point['layer'],
                            name=self.name,direction=0.,level=self.level,hp=(1000,1000),
                            camp=14,nature=3,lord_rid=lease.actor)
        effects=tuple((build_buff_add(actor,buff,actor,serial,0,run_forever=True),
                       build_buff_remove(actor,buff,serial)) for serial,buff in enumerate(self.buffs,1))
        return AttachedProp(actor,(lease.token,publication.scopes[lease.token]),self.seconds,
                            build_npc_spawn(appearance),effects,build_npc_leave(actor))
