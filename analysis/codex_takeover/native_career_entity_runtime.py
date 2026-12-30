"""Bind career entities to the existing selected role and socket lifecycle."""
import copy


def images(owner,e,context):
    if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=9:return None
    c=owner.c;connection=getattr(c,'connection',None);role=getattr(c,'role',None)
    if not callable(getattr(connection,'sendall',None))or not isinstance(role,dict):return None
    import native_career_image_runtime as runtime
    from native_career_image_owner import POLICY
    old=getattr(c,runtime.ATTR,None)
    gender=int.from_bytes(bytes.fromhex(role.get('model',''))[:4],'big')
    if old is not None and(old.owner is not owner or old.e is not e or old.scope!=tuple(context['scope'])
        or old.connection is not connection or old.nonce!=getattr(c,'session_nonce',None)or old.gender!=gender):
        # Original scene/Entry lifecycle releases the previous native objects.
        # Never send old-scene removal into the new role's socket view.
        from native_career_image_transport import retire
        retire(c)
        setattr(c,runtime.ATTR,None)
    return runtime.attach(owner,e,connection,context,local_mapping_policy=POLICY)


def augment(owner,e,context):
    from native_career_event_read import get
    view=get(e,context)
    if view is not None:
        view.window.admit_incoming_sources()
        if view.window.sister_source is not None:
            from native_career_event_sister_source import augment as historical_sister
            return historical_sister(view.window.sister_source,view,context)
        return copy.deepcopy(context)
    from native_changsheng_shadow_owner import augment as cs_shadow_facts
    context=cs_shadow_facts(owner,e,context)
    value=images(owner,e,context)
    if value is not None:context=value.augment(context)
    from native_career_sister_runtime import augment as sister_facts
    return sister_facts(owner,e,context)


def reset(c):
    from native_career_image_transport import retire
    retire(c)
    c.career_image_owner=None


def poll_packets(c):
    value=getattr(c,'career_image_owner',None)
    return list(value.pending_outbox())if value is not None else[]


def send_owned_response(c,connection,packet):
    value=getattr(c,'career_image_owner',None)
    if value is None or not value.owns_packet(packet):return False
    value.send_packet(connection,packet)
    return True


def friend_target(owner,e,root,actor=0,*,flow=None):
    from native_wanxiang_team_source import friend_target as wanxiang_team_target
    friend=wanxiang_team_target(owner,e,root,actor,flow)
    if friend is not None:return friend
    from native_tianxiang_team_source import friend_target as tianxiang_team_target
    friend=tianxiang_team_target(owner,e,root,actor,flow)
    if friend is not None:return friend
    if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=11 or root!=11141007:return None
    runtime=getattr(owner.c,'sister_runtime',None);service=getattr(runtime,'service',None)
    if service is None or service.owner is not owner or service.e is not e:return None
    if not actor and flow is not None:
        cast=owner.casts.get((root,flow))
        if cast:actor=cast['request']['selected_target_id']
    if not actor:return None
    return service.friend_target(actor,root=root)
