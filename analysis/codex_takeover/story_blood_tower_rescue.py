"""九华《迷魂解药》和《解救同道》的任务掉落与用药。"""
import copy
import struct
from dataclasses import replace

from native_buff_protocol import build_buff_add, build_buff_remove
from native_items import build_result, build_used, decode_use
from native_purchase_store import transaction_lock
from quest_protocol import build_events


MEDICINE = 10501020
REQUIRED = 4
BIRTH_BUFFS = (1014,1139)


def captive_buffs(actor, rescued=False):
    if rescued:
        return [build_buff_remove(actor,buff,i) for i,buff in enumerate(BIRTH_BUFFS,1)]
    return [build_buff_add(actor,buff,actor,i,0,run_forever=True) for i,buff in enumerate(BIRTH_BUFFS,1)]


def use_medicine(session, inner):
    if len(inner)<32 or inner[28] not in (3,7,8):
        return None
    slot = struct.unpack_from('>BH',inner,29)
    mall,world = session.active[2],session.npcs
    store = mall.store
    with transaction_lock(store):
        state = store.state
        item = next((i for i in state.items if i.template_id==MEDICINE and (i.container,i.position)==slot),None)
        if item is None:
            return None
        request = decode_use(inner)
        callback = request['callback']
        error = [build_result(request['action'],-1,MEDICINE,callback)]
        row = state.story_opening
        if (row.get('quest')!=12704 or row['bits'].bit_count()>=REQUIRED or world.map_id!=10001
                or int.from_bytes(inner[16:24],'big')!=mall.actor or not session.scene_ready
                or state.travel['pending'] or state.travel['instance'] or state.powers[0][0]<=0
                or request['action']!=3 or request['container']!=2 or request['batch'] not in (0,1)
                or request['slots'] or request['reward']):
            return error
        target = request['target_type'],int.from_bytes(request['target'],'big')
        actor = target[1] if target[0]==1 else world.talking if target==(0,0) else None
        point = world.interaction_point(actor) if actor else None
        if not point or 'medicine_mark' not in point or row['bits'] & point['medicine_mark']:
            return error
        store.assert_current_save()
        proposed = copy.deepcopy(state)
        proposed.items.remove(item)
        if item.count>1:
            proposed.items.append(replace(item,count=item.count-1))
        bits = proposed.story_opening['bits'] | point['medicine_mark']
        proposed.story_opening['bits'] = bits
        store._commit(proposed)
        mall._restore()
        return [*mall.snapshot_packets(),build_used(MEDICINE,1,item.flags&1),
                build_result(3,0,MEDICINE,callback),*captive_buffs(actor,rescued=True),
                build_events([(1,(12704,0,bits.bit_count(),None))])]
