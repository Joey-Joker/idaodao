"""Admit the observed native Bianfu recast only through its owned live shield.

17103003 is an original separately keyed carrier, also referenced by Pojun.
Actual Wuqu/Qisha/Pojun input switches to it after opening171090. It is not
a learned root or a permission
to open another shield. Only the current-description cancellation is routed
to the existing17103001 transaction; the original request flow and payload
are retained, and no new C2S packet, timer, cost or Store writer is created.
"""
import hashlib
import math
from native_wudu_bianfu import ENTRY,BianfuShield,selected_variant
from skill_protocol import decode_cast_request
from skill_support import build_cast_failure

DYNAMIC_RECAST=17103003


def owns_canonical_recast(combat,raw,request):
    """Keep an identity shield with its original registry, without aiming.

    The caller has already checked its active identity contract. This admits
    neither an initial cast nor another hostile or combat registry.
    """
    c=combat.c;active=getattr(c,'active',())
    e=getattr(active[0],'entry_skills',None)if active else None
    shield=getattr(e,'bianfu_controller',None)
    return bool(e is not None and request['spell_id']==ENTRY
        and request['target_type']==3 and not request['interact_positions']
        and int.from_bytes(raw[16:24],'big')==e.actor and e.profile.get('id')==5
        and ENTRY in e.profile.get('skills',())
        and getattr(e,'_bianfu_local_owner',None)is combat
        and e.scope==(e.actor,combat.map_id,combat.scene,0)
        and type(shield)is BianfuShield and shield.can_cancel(e.scope))


def _canonical(c,raw,request):
    active=getattr(c,'active',())
    skills=active[0]if active else None
    e=getattr(skills,'entry_skills',None)
    role=getattr(c,'role',None)
    if (e is None or type(role)is not dict or role.get('actor_id')!=e.actor
        or role.get('career')!=5 or getattr(c,'profile',None)is not e.profile
        or getattr(skills,'profile',None)is not e.profile or e.profile.get('id')!=5
        or e.profile.get('_description_semantics_enabled')is not True
        or ENTRY not in e.profile.get('skills',())or not e.handles(ENTRY)
        or int.from_bytes(raw[16:24],'big')!=e.actor
        or getattr(c,'scene_ready',False)is not True):
        raise ValueError('bianfu_dynamic_role_or_learned_owner_unavailable')
    if (request['sequence_id']!=0 or request['target_type']!=3
        or request['interact_positions']or not math.isfinite(request['caster_direction'])
        or not math.isfinite(request['caster_level_direction'])):
        raise ValueError('bianfu_dynamic_original_self_request_required')
    shield=getattr(e,'bianfu_controller',None)
    if (type(shield)is not BianfuShield
        or shield.state.variant!=selected_variant(e.profile)or not callable(e.authority)):
        raise ValueError('bianfu_dynamic_current_variant_shield_required')
    # Do not invoke the permanent Dungeon snapshot outside an owned-contract
    # lease: even an observation can rebind its career owner. The original
    # dispatch below selects the real owner and performs its fresh snapshot.
    scope=e.scope;npcs=getattr(c,'npcs',None);effect=getattr(e,'effect',None)
    if (type(scope)is not tuple or len(scope)!=4 or not shield.can_cancel(scope)
        or getattr(npcs,'scene',None)!=scope[2]or getattr(npcs,'map_id',None)!=scope[1]
        or getattr(c,'instance_id',None)!=scope[3]
        or effect is None or effect is not c.active[1].bag.effect_handler
        or effect.powers.get(0,(0,0))[0]<=0
        or c.active[2].store.state.powers.get(0,(0,0))[0]<=0):
        raise ValueError('bianfu_dynamic_live_same_scope_shield_required')
    # The decoder fixes spell_id at request body+4. Do not rebuild a target
    # union or change actor, flow, direction, selection, or transport envelope.
    canonical=raw[:32]+ENTRY.to_bytes(4,'big')+raw[36:]
    check=decode_cast_request(canonical)
    if check!=dict(request,spell_id=ENTRY):
        raise ValueError('bianfu_dynamic_canonical_payload_changed')
    return canonical,shield.state.instance


def dispatch(c,mid,raw,normal):
    """Coordinator's existing socket dispatch; all other requests are unchanged."""
    if (mid!=0x172 or type(raw)is not bytes or len(raw)<36
        or int.from_bytes(raw[32:36],'big')!=DYNAMIC_RECAST):
        return normal(mid,raw)
    request=decode_cast_request(raw)
    try:
        canonical,instance=_canonical(c,raw,request)
    except ValueError as error:
        skills=(getattr(c,'active',())or[None])[0]
        emit=getattr(skills,'emit',lambda *a,**k:None)
        emit('bianfu_dynamic_request_rejected',spell=DYNAMIC_RECAST,flow=request['request_flow'],reason=str(error))
        return [build_cast_failure(DYNAMIC_RECAST,request['request_flow'])]
    packets=normal(mid,canonical)
    # Native failure notifications must name the actual clicked carrier.
    if packets is not None:
        packets=[p[:12]+DYNAMIC_RECAST.to_bytes(4,'big')+p[16:]
            if len(p)==22 and int.from_bytes(p[4:8],'big')==0x17d
            and int.from_bytes(p[8:12],'big')==0x17d
            and int.from_bytes(p[12:16],'big')==ENTRY
            and int.from_bytes(p[16:18],'big')==request['request_flow']else p
            for p in packets]
    c.active[0].emit('bianfu_dynamic_request_routed',spell=DYNAMIC_RECAST,root=ENTRY,
        flow=request['request_flow'],shield_instance=instance,
        original_request_sha256=hashlib.sha256(raw).hexdigest(),
        policy='observed-native-bianfu-recast-owned-shield-v1')
    return packets
