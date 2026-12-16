"""九华芳华谷与孔雀山庄的剧情道具。"""
import copy
import hashlib
import struct

from native_items import build_result, decode_use, response
from native_purchase_store import Offer, PurchaseError, transaction_lock
from native_system_chat import build_system_chat
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from quest_protocol import build_events


# 原 NPC 事件组188、186、189、183。
EXCHANGES = {
    1010801902: (12647, 1010801900, None, 10501011),
    1010801701: (12649, 1010801700, 10501011, 10501010),
    1010802201: (12650, 1010802200, 10501010, 10501023),
    1010801101: (12669, 1010801100, None, 10501022),
}
MENUS = {stage: root for stage, root, _, _ in EXCHANGES.values()}
READ_ITEMS = {10501023: (12651,8501), 10501022: (12670,8500)}
HAWK_FEATHER = 10501024


def at_guide(stage, world, point):
    from story_opening import SHARED_STAGES

    guide = SHARED_STAGES[str(stage)]['guide']
    return (world.map_id, point['instance_id'], point['template_id']) == (10001, guide['instance'], guide['target'])


def exchange(instance, request):
    npc, fn = request['npc'], request['function_id']
    stage, _, required, received = EXCHANGES[fn]
    mall, world = instance.mall, instance.npcs
    store = mall.store
    rejected = [build_npc_function_response(npc, fn, error=-1)]
    with transaction_lock(store):
        state = store.state
        row = state.story_opening
        if (not instance.gameplay or instance.context or state.travel['pending'] or state.powers[0][0] <= 0
                or request['params'] or row.get('quest') != stage or row['bits'] or world.talking != npc):
            return rejected
        point = world.interaction_point(npc)
        if not point or not at_guide(stage, world, point):
            return rejected
        store.assert_current_save()
        updated = copy.deepcopy(state)
        try:
            if required is not None:
                store._consume_exchange_items(updated, required, 1)
            offer = Offer(f'story.{stage}', received, 1, 'points', 0, 1)
            store._offer(offer)
            store._deliver(updated, offer, 1)
        except PurchaseError as error:
            return [*rejected, build_system_chat(str(error), server_time=int(store.wall_clock()))]
        updated.story_opening['bits'] = 1
        store._commit(updated)
        mall._restore()
        world.talking = None
        return [build_npc_function_response(npc, fn, error=0), build_npc_leave_talk(npc),
                *mall.snapshot_packets(), build_events([(1, (stage, 0, 1, None))])]


def read_story_item(session, inner):
    if len(inner) < 32 or inner[28] not in (3, 7, 8):
        return None
    slot = struct.unpack_from('>BH', inner, 29)
    mall = session.active[2]
    store = mall.store
    with transaction_lock(store):
        state = store.state
        item = next((i for i in state.items if (i.container, i.position) == slot), None)
        if item is None or item.template_id not in READ_ITEMS:
            return None
        template = item.template_id
        stage,text_id = READ_ITEMS[template]
        request = decode_use(inner)
        callback = request['callback']
        target = request['target_type'], int.from_bytes(request['target'], 'big')
        row = state.story_opening
        if (int.from_bytes(inner[16:24], 'big') != mall.actor or not session.scene_ready
                or request['action'] != 3 or request['container'] != 2
                or request['batch'] not in (0, 1) or request['slots'] or request['reward']
                or target not in ((0, 0), (1, mall.actor)) or state.travel['pending'] or state.powers[0][0] <= 0):
            return [build_result(request['action'], -1, template, callback)]
        packets = [build_result(3, 0, template, callback), response(0xbe3, struct.pack('>I', text_id))]
        if row.get('quest') == stage and not row['bits']:
            store.assert_current_save()
            updated = copy.deepcopy(state)
            updated.story_opening['bits'] = 1
            store._commit(updated)
            packets.append(build_events([(1, (stage, 0, 1, None))]))
        return packets


def send_letter(story, inner):
    from entity_protocol import InteractEntity, build_enter

    if len(inner) < 32 or inner[28] not in (3, 7, 8):
        return None
    slot = struct.unpack_from('>BH', inner, 29)
    quick = story.quick
    mall, world = quick.mall, quick.c.npcs
    store = mall.store
    with transaction_lock(store):
        state = store.state
        if not any(i.template_id == HAWK_FEATHER and (i.container,i.position) == slot for i in state.items):
            return None
        request = decode_use(inner)
        row = state.story_opening
        callback = request['callback']
        target = request['target_type'], int.from_bytes(request['target'],'big')
        rejected = [build_result(request['action'],-1,HAWK_FEATHER,callback)]
        if (int.from_bytes(inner[16:24],'big') != mall.actor or not quick.c.scene_ready
                or row.get('quest') != 12657 or row['bits'] or world.map_id != 10001
                or state.travel['instance'] or state.travel['pending'] or state.powers[0][0] <= 0
                or request['action'] != 3 or request['container'] != 2 or request['batch'] not in (0,1)
                or request['slots'] or request['reward'] or target not in ((0,0),(1,mall.actor))):
            return rejected
        sample = world._refresh_native_position()
        if not sample:
            return rejected
        x,y,z = (round(a) for a in sample['physical_position'])
        key = hashlib.sha256(f'hawk:{world.scene}:{mall.actor}'.encode()).digest()
        actor = (3<<48) | int.from_bytes(key[:6],'big')
        entity = InteractEntity(10101009,actor,0,x,y,z,0,layer=sample['position'][3],
                                name='亮羽',owners=(mall.actor,),can_disappear=True)
        present = build_enter(entity)
        store.assert_current_save()
        updated = copy.deepcopy(state)
        updated.story_opening['bits'] = 1
        store._commit(updated)
        story.hawk = world.scene,actor,quick.clock()+5
        return [build_result(3,0,HAWK_FEATHER,callback),present,build_events([(1,(12657,0,1,None))])]
