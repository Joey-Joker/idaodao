"""鱼戏的原双人派生技能及双鱼特效实体。"""
import hashlib

from fashion_youyu_props import AttachedProp
from native_buff_protocol import build_buff_add, build_buff_remove
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn

ROOT = 20201448
BRANCHES = frozenset((20201449, 20201451, 20201452, 20201453, 20201454, 20201455))
NPC = 20186106
EFFECT = 401706
TRANSFORM = 401701


def prop(args, source, target):
    expected = ['EventTarget', str(NPC), '8', '1', '60', 'EventTarget', '0', 'EventTarget',
                '50', '-1', '0', '-1', '-1', '-1', str(EFFECT), '0', 'EventSource', '0', '0',
                'EventTarget', '0']
    if args != expected:
        raise ValueError('Original fish duet prop changed')
    seed = ('fish-duet:' + source.signature + target.signature).encode()
    actor = (2 << 48) | int.from_bytes(hashlib.sha256(seed).digest()[:6], 'big')
    x, y, z, layer = target.context['wire_position']
    # 离线落点采用选中角色的位置，原模板和特效编号由资源提供。
    appearance = NpcSpawn(actor, NPC, x, y, z, layer=layer, name='双鱼',
                          direction=target.context['original_native_facing_radians'],
                          level=90, hp=(1000, 1000), camp=14, nature=3, lord_rid=target.lease.actor)
    return AttachedProp(actor, (target.lease.token, target.context['scope']), int(args[4]),
                        build_npc_spawn(appearance), ((build_buff_add(actor, EFFECT, actor, 1, 0, run_forever=True),
                        build_buff_remove(actor, EFFECT, 1)),), build_npc_leave(actor))
