"""Pure composition of existing original NPC/combat codecs; no world authority.

Caller owns visible-entity registry, physical positions, hostility, accepted
flow deduplication, HP compare-and-set, death timing and refresh scheduling.
No automatic targeting, map generation, AI, drops or persistence is supplied.
"""
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_dungeon_packets import (_cast_layout,append_damage_feedback,
                                    build_unit_powers,build_unit_dead)


def selected_candidate(request):
    """172 cast-time selection only; a candidate is not permission to hit.

    Native target selectors1/5 contain an8B target union. Selected-target tail
    takes precedence, matching the existing dungeon entry. Zero means absent;
    caller must use audited original area-selection logic for untargeted casts.
    """
    actor=request['selected_target_id']
    if type(actor) is not int or not 0<=actor<2**64:raise ValueError('selected target RID')
    if actor:return actor
    if request['target_type'] not in (1,5):return 0
    raw=request['target_raw']
    if type(raw) is not str or len(raw)!=16:raise ValueError('target RID union')
    try:
        value=bytes.fromhex(raw)
        if len(value)!=8:raise ValueError('target RID union')
        return int.from_bytes(value,'big')
    except ValueError:raise ValueError('target RID union') from None


def accepted_identity(packet):
    """Strict supported15F identity and DEFAULT readiness; no hit is granted."""
    targets,_,_,_=_cast_layout(packet)
    off=33+8*len(targets)
    flow=int.from_bytes(packet[off:off+2],'big')
    routine=int.from_bytes(packet[off+2:off+4],'big')
    return {'caster':int.from_bytes(packet[16:24],'big'),
            'skill_id':int.from_bytes(packet[12:16],'big'),
            'request_flow':flow,'routine':routine,'is_default':bool(routine&0x100),
            'targets':tuple(targets)}


def spawn_feedback(spawn,*,dingli=None):
    """58D positive initialHP followed by absoluteDA3. No camp policy invented."""
    if not isinstance(spawn,NpcSpawn) or spawn.hp is None:raise ValueError('NPC spawn positive HP required')
    return [build_npc_spawn(spawn),build_unit_powers(spawn.actor,hp=spawn.hp,dingli=dingli)]


def hit_feedback(packet,*,target,damage,hp,caster,skill_id,request_flow,
                 critical=0,dingli=None,timestamp=None,parts=()):
    """Replace ONE unsent accepted DEFAULT15F, thenDA3, then optional533.

    Positive applieddamage and committed absoluteHP must be caller validated.
    A corpse remains present; caller sends597 separately after its corpse timer.
    Miss/non-damaging feedback should keep its original15F outside this helper.
    """
    info=accepted_identity(packet)
    if not info['is_default']:raise ValueError('DEFAULT acceptance required')
    if type(target) is not int or ((target>>48)&15)!=2:raise ValueError('ordinary NPC target')
    if not isinstance(hp,(tuple,list)) or len(hp)!=2:raise ValueError('NPC HP pair')
    # Validate power pairs before constructing any returned feedback list.
    power=build_unit_powers(target,hp=hp,dingli=dingli)
    if hp[0]==0 and timestamp is None:raise ValueError('death timestamp required')
    if hp[0]>0 and timestamp is not None:raise ValueError('living target death timestamp')
    cast=append_damage_feedback(packet,[(target,damage,hp[0],critical,*parts)],
        caster=caster,skill_id=skill_id,request_flow=request_flow)
    return [cast,power]+([build_unit_dead(target,timestamp=timestamp)] if hp[0]==0 else [])


def refresh_feedback(spawn,*,dingli=None):
    """Explicit original597 ->58D ->DA3 refresh; caller chooses when/RID."""
    return [build_npc_leave(spawn.actor),*spawn_feedback(spawn,dingli=dingli)]
