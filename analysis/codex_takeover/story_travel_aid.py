"""按人物原功能组授予限时轻功，并在重进场景时恢复剩余时间。"""

# 存档字段、地图、人物实例、模板、可使用的桥段、计入目标的桥段，以及原效果/组/时长。
AIDS={
    1010300701:('descent_at',10009,323,10103007,(3936,),3936,((11026,11023,15000),(11029,11017,2000))),
    1010500301:('crossing_at',10011,186,10105003,(7222,),None,((11029,11017,12200),(19001,11023,12000))),
    1010501901:('tower_at',10011,958,10105019,(7241,7242),7241,((11023,11023,3000),(11029,11017,2000))),
    1010500706:('flight_at',10011,333,10105007,(7242,),7242,((11024,11023,15000),(11029,11017,2000))),
    1011602700:('cliff_at',10005,24,10116027,(27090,),None,((15004,11023,10000),(11029,11017,10000))),
    1011603300:('suixing_return_at',10005,21,10116033,(27143,),None,((15007,11023,10000),(11029,11017,20000))),
    1010702501:('tianjue_at',10010,10109,10107025,(11052,),None,((18000,11023,47000),)),
}

def restore_travel_aid(story,row,*,proposal=None):
    from native_buff_protocol import build_buff_add
    from native_world_npcs import npc_actor_id
    quick=story.quick
    world=quick.c.npcs
    field,_,slot,_,_,_,buffs=next(a for a in AIDS.values() if a[0] in row)
    started=row[field]
    key=(world.scene,field,started)
    if proposal is None and story.travel_aid_scene==key:return []
    elapsed=max(0,int(quick.clock()*1000)-started)
    actor=quick.mall.actor
    source=npc_actor_id(world.map_id,slot)
    entry=quick.c.active[0].entry_skills
    scope=(actor,world.map_id,world.scene,0)
    state=entry.fresh_state(scope)
    packets=[]
    for buff,group,duration in buffs:
        remaining=duration-elapsed
        if remaining<=0:continue
        serial=entry.serial
        entry.add_buff(state,actor,buff,remaining,packets,group=group,source=source)
        if entry.serial==serial:return None if proposal is not None else []
        installed=state['buffs'][str(actor)][str(buff)]
        if not installed['native']:
            # 功能表和原Buff成员索引均确认该ID；由同一Buff账本发包、到时移除。
            packets.append(build_buff_add(actor,buff,source,installed['serial'],remaining))
            installed['native']=True
    if proposal is not None:quick.mall.store._commit(proposal)
    if packets:
        state['version']+=1
        entry.state=state
        entry.scope=scope
    story.travel_aid_scene=key
    return packets


def begin_travel_aid(story,request):
    import copy
    import quest_protocol as quest
    from native_purchase_store import transaction_lock
    from npc_protocol import build_npc_function_response,build_npc_leave_talk
    quick=story.quick
    store=quick.mall.store
    state=store.state
    world=quick.c.npcs
    actor,fn=request['npc'],request['function_id']
    point=world.interaction_point(actor)
    field,mid,slot,template,stages,credit,_=AIDS[fn]
    stage=state.story_opening.get('quest')
    if (world.map_id!=mid or world.talking!=actor or not point or
            (point['instance_id'],point['template_id'])!=(slot,template) or request['params']
            or stage not in stages or (state.story_opening['bits'] and field not in ('tower_at','suixing_return_at'))
            or 'flight_at' in state.story_opening
            or state.travel['pending'] or state.travel['instance'] or state.powers[0][0]<=0):
        return [build_npc_function_response(actor,fn,error=-1)]
    with transaction_lock(store):
        store.assert_current_save()
        if store.state is not state:return [build_npc_function_response(actor,fn,error=-1)]
        new=copy.deepcopy(state)
        started=int(quick.clock()*1000)
        new.story_opening.pop('tower_at',None)
        new.story_opening[field]=started
        if stage==credit:new.story_opening['bits']=1
        effects=restore_travel_aid(story,new.story_opening,proposal=new)
        if effects is None:return [build_npc_function_response(actor,fn,error=-1)]
    world.talking=None
    packets=[build_npc_function_response(actor,fn,error=0),build_npc_leave_talk(actor),*effects]
    if stage==credit:packets.append(quest.build_events([(1,(stage,0,1,None))]))
    return packets
