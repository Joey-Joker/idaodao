"""时钟与花的原轮盘召唤记录。"""
import hashlib

from fashion_clock_rabbit import NPC, NPC_TEMPLATE
from fashion_youyu_props import AttachedProp
from native_buff_protocol import build_buff_add, build_buff_remove
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn

ROOT = 20201697
EFFECTS = frozenset((402089, *range(402094, 402102)))


def wheel(args, source, target):
    subject, npc, kind, flags, seconds, *tail = args
    effect = int(tail[9])
    expected = ['EventSource','0','EventTarget','0','-1','100','-1','-1','-1',
                str(effect),'0','EventSource','0','0','EventTarget','0']
    if ([subject,npc,kind,flags]!=['EventTarget',str(NPC),'8','1']
        or tail!=expected or effect not in EFFECTS or not 20<=int(seconds)<=31):
        raise ValueError('Original Clock Flower wheel branch changed')
    seed = ('clock-flower:' + source.signature + target.signature).encode()
    actor = (2 << 48) | int.from_bytes(hashlib.sha256(seed).digest()[:6], 'big')
    x,y,z,layer = target.context['wire_position']
    appearance = NpcSpawn(actor,NPC,x,y,z,layer=layer,
        direction=target.context['original_native_facing_radians'],lord_rid=target.lease.actor,**NPC_TEMPLATE)
    return AttachedProp(actor,(target.lease.token,target.context['scope']),int(seconds),
        build_npc_spawn(appearance),((build_buff_add(actor,effect,actor,1,0,run_forever=True),
        build_buff_remove(actor,effect,1)),),build_npc_leave(actor))
