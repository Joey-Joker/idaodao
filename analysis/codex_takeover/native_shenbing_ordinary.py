"""One accepted ordinary-root heal folded into its existing cost proposal."""
from native_shenbing_hit import handles
from native_shenbing_passive_entry import prepare_accepted_root,committed,validate_before_store


def prepare(owner,key,cast,packet,proposed,changes):
    if not handles(key[0]):return None
    from native_shenbing_passives import effects
    if not effects(owner.store.state.shenbing)['heal']:return None
    from static.world_mobs.world_mob_packets import accepted_identity
    skills=owner.c.active[0]
    candidates=[]
    for value in getattr(skills,'seen',{}).get(key,()):
        if type(value)is not bytes or int.from_bytes(value[4:8],'big')!=0x15f:continue
        info=accepted_identity(value)
        if info['caster']==owner.mall.actor and info['skill_id']==key[0]and info['request_flow']==key[1]:candidates.append(value)
    if not candidates:raise ValueError('Accepted drinking root visual missing')
    root_packet=packet if packet in candidates else candidates[0]
    from native_world_mob_runtime import WorldMobRuntime
    request=dict(spell=key[0],flow=key[1],target=0,observe_only=True)
    if isinstance(owner,WorldMobRuntime):
        from native_entry_world import snapshot
        context=snapshot(owner,request)
    else:
        from native_entry_runtime import _snapshot
        context=_snapshot(owner,request)
    plan,proposal=prepare_accepted_root(owner,key,cast,root_packet,context,proposed,changes)
    if plan is None:return None
    return dict(plan=plan,proposal=proposal,context=context)


def validate(owner,prepared):
    if prepared is None:return True
    return validate_before_store(owner.c.active[0].entry_skills,prepared['plan'],prepared['proposal'],prepared['context'])


def installed(owner,prepared):
    if prepared is None:return ()
    return committed(owner.c.active[0].entry_skills,prepared['plan'])
