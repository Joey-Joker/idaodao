"""Revoke transient career effects while retaining explicit owner ICDs.

Scene reset/Knack changes never cash out a shield, heal, grant power or reset
the combat owner's cooldown dictionary. Career adapters decide which local
internal cooldowns survive reset (e.g. Xueyi's180s passive). Native Buff removal
is limited to this actor's exact tagged effects, preserving other producers.
"""
import copy
from native_career_mechanic_state import NAMESPACE,profile_fingerprint
from native_career_mechanic_dispatch import module
from native_buff_protocol import build_buff_remove


def prepare_revoke(controller,reason,*,state,powers,at,new_profile=None,scope=None):
    """Prepare lifecycle state inside the caller's existing Store draft."""
    previous=controller.profile
    profile=new_profile or previous
    same=profile['id']==previous['id']
    scope=controller.scope if scope is None else tuple(scope)
    state=copy.deepcopy(state);packets=[]
    if reason=='dead':
        from native_basic_attacks import interrupt
        interrupt(state)
    from native_player_combat_control import prepare_revoke as prepare_player_control_revoke
    state,control_packets,player_control=prepare_player_control_revoke(controller,state,scope)
    packets.extend(control_packets)
    from native_player_combat_daosheng_wuqu import prepare_revoke as prepare_wuqu_revoke
    state,player_wuqu=prepare_wuqu_revoke(controller,state,scope)
    active=previous.get('_description_semantics_enabled')is True and state is not None and scope is not None
    if not active:return dict(state=state,packets=tuple(packets),retained=None,same=same,diagnostics=(),active=False,player_control=player_control,player_wuqu=player_wuqu)
    if powers is None or 0 not in powers:raise ValueError('Career lifecycle requires its bound power owner')
    context=dict(scope=scope,powers=copy.deepcopy(powers),now=at,root=0,
        flow=0,generation=controller.generation,ordinal=0,event_id='lifecycle:'+reason+':'+profile_fingerprint(profile),
        reason=reason,accepted=True)
    adapter=module(previous['id'])
    plan=adapter.evaluate('reset',profile if same else previous,state,context)
    if plan is not None:
        plan.validate(profile if same else previous,state,context)
        if plan.power_changes():raise ValueError('Career lifecycle cannot grant or debit resources')
        state=plan.install(state)
    roots=set(adapter.ROOTS)
    for target,rows in list(state.get('buffs',{}).items()):
        for key,row in list(rows.items()):
            if(row.get('source')!=controller.actor or row.get('career_effect_source')not in roots
               or tuple(row.get('career_effect_scope',()))!=scope):continue
            if row.get('native'):packets.append(build_buff_remove(int(target),row['id'],row['serial']))
            del rows[key]
        if not rows:state['buffs'].pop(target,None)
    status=state.setdefault('status',{});npc_poxue=[]
    for key in('career_effect_leases','career_controls','career_target_conditions'):
        rows=status.get(key,{})
        for tag,row in list(rows.items()):
            if row.get('source')in roots and tuple(row.get('scope',()))==scope:
                if key=='career_target_conditions' and row['source']==16109001 and at<row['until']:
                    npc_poxue.append((row['target'],row['generation'],tuple(row['scope'])))
                del rows[tag]
    from native_career_speed_runtime import prepare_revoke as prepare_speed_revoke
    state,speed_packets,diagnostics=prepare_speed_revoke(controller,state,scope=scope)
    packets.extend(speed_packets)
    return dict(state=state,packets=tuple(packets),retained=copy.deepcopy(state.get(NAMESPACE,{}))if same else{},
        same=same,diagnostics=diagnostics,active=True,player_control=player_control,player_wuqu=player_wuqu,
        npc_poxue=tuple(npc_poxue),at=at)


def install_revoke(controller,reason,prepared):
    """Retire live grants only after the prepared state has been installed."""
    if controller.state!=prepared['state']:raise ValueError('Career lifecycle prepared state has not been installed')
    from native_career_driver_parent import _service
    driver=_service(controller)
    packets=driver.clear_window()if driver else[]
    if driver:driver.active=None;driver.paid=None;driver.issued.clear()
    from native_career_shendao_flaw import lifecycle_revoke as revoke_shendao_flaw
    revoke_shendao_flaw(controller,reason)
    from native_player_combat_control import revoked as player_control_revoked
    player_control_revoked(controller,prepared['player_control'])
    from native_player_combat_daosheng_wuqu import revoked as wuqu_revoked
    wuqu_revoked(controller,prepared['player_wuqu'])
    if not prepared['active']:return packets+list(prepared['packets'])
    owner=getattr(controller,'_career_cast_owner',None)
    if owner is not None:
        from native_career_sequence import revoke as revoke_sequence
        packets.extend(revoke_sequence(controller,owner.cooldowns))
    packets.extend(prepared['packets'])
    controller._career_retained_namespace=copy.deepcopy(prepared['retained'])
    # 私有破穴撤销时同时停止其旧慢速路径；共享减益仍由受方期限管理。
    for actor,generation,scope in prepared['npc_poxue']:
        registry=controller._career_effect_target_registries.get(actor)
        if registry is None or not registry.private or registry.scope!=scope:continue
        runtime=registry.owner;node=runtime.boss
        if runtime.shared_npc is not None or id(node)!=generation or 'taibai_poxue_until'not in node:continue
        del node['taibai_poxue_until']
        runtime._cancel_walk_query()
        if node['step'] is not None and 'start'in node['step']:
            from native_dungeon_units import position
            from native_dungeon_packets import build_npc_stop
            physical,wire=position(node,prepared['at'])
            node.update(physical=physical,wire=wire,step=None)
            packets.append(build_npc_stop(actor,tuple(round(v)for v in wire[:3])+(wire[3],),0.))
    controller._career_control_registries={}
    controller._career_effect_target_registries={}
    for diagnostic in prepared['diagnostics']:controller.emit('career_speed_cleanup_unexecuted',reason=diagnostic)
    controller.emit('career_semantics_revoked',actor=controller.actor,reason=reason,
        native_removals=len(packets),persistent_career_icds_retained=prepared['same'])
    return packets


def revoke(controller,reason,*,new_profile=None):
    from native_career_action_read import now as action_now
    powers=controller.effect.powers if controller.effect is not None else None
    prepared=prepare_revoke(controller,reason,state=controller.state,powers=powers,at=action_now(controller),new_profile=new_profile)
    if prepared['active']or prepared['player_control']is not None or prepared['player_wuqu']is not None:controller.state=prepared['state']
    return install_revoke(controller,reason,prepared)


def runtime_stamp(controller):
    """Snapshot only lifecycle grants; live owners remain identity references."""
    from dataclasses import fields
    from native_career_driver_parent import _service,Coefficient,Paid,Window
    from native_career_shendao_flaw import _sources,_Source
    from native_career_cast_bridge import Cast,_payload
    seen=set()
    def snapshot(value):
        if value is None or type(value)in(bool,int,float,str):return (type(value).__name__,value)
        if type(value)is bytes:return ('bytes',value.hex())
        identity=id(value)
        if identity in seen:return ('ref',identity)
        seen.add(identity)
        if isinstance(value,dict):return ('dict',identity,tuple((snapshot(k),snapshot(v))for k,v in value.items()))
        if type(value)in(list,tuple):return (type(value).__name__,identity,tuple(snapshot(v)for v in value))
        if type(value)in(set,frozenset):return (type(value).__name__,identity,tuple(sorted((snapshot(v)for v in value),key=repr)))
        if type(value)in(Coefficient,Paid,Window,_Source):
            record=tuple((f.name,snapshot(getattr(value,f.name)))for f in fields(value))
            if type(value)is _Source:record+= (('phase_issued',snapshot(value.phase.issued)),)
            return (type(value).__name__,identity,record)
        if type(value)is Cast:return ('Cast',identity,id(value.seal),id(value.owner),id(value.controller),_payload(value))
        return ('object',type(value).__module__,type(value).__qualname__,identity)
    driver=_service(controller);sources=_sources(controller)
    return dict(entry=(id(controller),controller.cancellation_serial,controller.interruption_serial,
            snapshot(controller.pending),snapshot(controller.issued)),
        driver=None if driver is None else(id(driver),snapshot(driver.paid),snapshot(driver.window),snapshot(driver.marker),
            snapshot(driver.active),snapshot(driver.issued),driver.flow_serial,snapshot(driver.seen)),
        sequence=(id(getattr(controller,'_career_cast_owner',None)),snapshot(getattr(controller,'_career_recast_views',None))),
        shendao=None if sources is None else(id(sources),snapshot(sources.active),snapshot(sources.sources),
            snapshot(sources.casts),snapshot(sources.seen)),
        retained=snapshot(getattr(controller,'_career_retained_namespace',None)),
        controls=snapshot(getattr(controller,'_career_control_registries',None)),
        targets=snapshot(getattr(controller,'_career_effect_target_registries',None)))


def profile_changed(controller,new_profile):
    if profile_fingerprint(controller.profile)==profile_fingerprint(new_profile):return []
    from native_changsheng_fusion_puppet import revoke_profile as revoke_fusion_puppet
    fusion_packets=revoke_fusion_puppet(controller)
    from native_career_sister_profile import prepare as prepare_sister_profile,installed as install_sister_profile
    sister=prepare_sister_profile(controller,new_profile)
    packets=fusion_packets+revoke(controller,'profile_changed',new_profile=new_profile)
    if controller.state is None:
        # 文心交融先清场，再安装已提交的职业。清场保留的只有职业冷却账本。
        retained=getattr(controller,'_career_retained_namespace',{})
        if new_profile['id']!=controller.profile['id']:
            controller._career_retained_namespace={}
        else:
            own=retained.get(str(new_profile['id']))
            if own is not None and 'profile_sha'in own:
                own['profile_sha']=profile_fingerprint(new_profile)
    from native_career_target_motion_bridge import cancel as cancel_target_motion
    packets.extend(cancel_target_motion(controller))
    packets.extend(install_sister_profile(sister,new_profile))
    return packets


def fresh_namespace(controller,scope):
    retained=copy.deepcopy(getattr(controller,'_career_retained_namespace',{}))
    # revoke() has already cleared scene effects. Retained actor cooldowns
    # must enter the new scene without carrying the old scene's scope guard.
    for own in retained.values():
        if 'scope' in own:own['scope']=list(scope)
    return retained
