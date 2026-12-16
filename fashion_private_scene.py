"""已确认时装房间的自身动作，仍使用现有Entry/Store事务。"""
import copy
import fashion_fangcun_resources as fangcun
import fashion_white_egret_resources as white_egret

ROOMS={route.PLANE:route.MAP for route in (white_egret,fangcun)}


def contains(runtime,scope):
    room=runtime.store.state.travel.get('instance')
    if not room or ROOMS.get(room['plane_id'])!=room['map_id']:return False
    c=runtime.c;travel=c.travel
    map_id=room['map_id']
    return(runtime is c.dungeon and c.scene_ready is True and room['phase']=='active'
        and room['session']==c.session_nonce and runtime.store.state.travel['pending']is None
        and c.instance_id==room['id'] and c.npcs.map_id==map_id
        and travel.location['map_id']==map_id and travel.scene==c.npcs.scene
        and scope==(runtime.mall.actor,map_id,c.npcs.scene,room['id']))


def context(runtime,entry,request):
    c=runtime.c;room=runtime.context;spell=request['spell']
    if ROOMS.get(room['plane_id'])!=room['map_id']:return None
    if request.get('observe_only')is not True and(
        not entry.data['entries'].get(spell,{}).get('literal_book')
        or entry.row(spell)['selection']['method']!=5):return None
    if not contains(runtime,(entry.actor,room['map_id'],c.npcs.scene,room['id'])):
        raise ValueError('fashion_private_room_unconfirmed')
    return room


def battle(entry,spell,native,*,observe_only=False):
    fact=native.get('native_status',{}).get('battle',{})
    if fact.get('known')is True:return fact['value']
    if observe_only:raise ValueError('fashion_private_native_battle_unavailable')
    if any(o['operation_name']=='IsInStatus'and [a['value']for a in o['arguments']]==['EventSource','StatusBattle']
           for fn in entry.row(spell)['functions'].values()for frame in fn['frames']for o in frame['conditions']):
        raise ValueError('fashion_private_native_battle_unavailable')
    return False


def expiry(entry):
    from native_career_speed_owner import KEY
    marker=(entry.state or{}).get('status',{}).get(KEY,{})
    if not marker.get('literal_buffs'):return None
    owner=entry._career_cast_owner
    if not contains(owner,entry.scope):return None
    due=[row for row in entry.state['buffs'].get(str(entry.actor),{}).values()
         if row.get('literal_book_source')and entry.clock()>=row['until']
         and f'literal_buff:{row["id"]}:{row["serial"]}'in marker['literal_buffs']]
    if not due:return None
    state=copy.deepcopy(entry.state);packets=[]
    from native_buff_protocol import build_buff_remove
    from fashion_temporary_skills import changes as temporary_changes
    from fashion_speed_skills import stage
    for target,buffs in list(state['buffs'].items()):
        for bid,row in list(buffs.items()):
            if entry.clock()>=row['until']:
                if row.get('native'):packets.append(build_buff_remove(int(target),row['id'],row['serial']))
                del buffs[bid]
        if not buffs:del state['buffs'][target]
    packets.extend(temporary_changes(entry,entry.state,state))
    try:
        context=entry.authority('snapshot',dict(spell=due[0]['literal_book_anchor'],flow=0,target=0,observe_only=True))
        state=stage(entry,state,context,packets)
    except(ValueError,OSError)as error:
        entry.emit('fashion_private_expiry_deferred',reason=str(error),scope=entry.scope)
        return []
    entry.state=state
    return packets
