"""徐海剧情道具、庞三刀切磋与开封悬眼线索。"""
import copy

from native_purchase_store import Offer, PurchaseError, transaction_lock
from native_system_chat import build_system_chat
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from quest_protocol import build_events


DUEL = 14577
FIGHT, TOKEN_DUE, DUEL_DONE = range(3)
PANG_TOKEN = 10509017
REPLACE_REMEDY = 1010903501

STORY_GIFTS = {
    1010900906:(14519,10509015),
    1010900910:(14519,10509015),
    1010908810:(14520,10509016),
    1010901005:(14578,10509018),
    1010914303:(14534,10509007),
    REPLACE_REMEDY:(14547,10509010),
    1010914106:(14570,10509013),
    1011229005:(20480,10512015),
    1011229107:(20481,10512014),
    1011229205:(20482,10512013),
    1011200502:(20410,10512008),
    1011209801:(20428,10512010),
    1011210401:(20472,10512006),
    1011200702:(20454,10512004),
}
MENUS = {14519:1010900900,14520:1010908800,DUEL:1010908200,14578:1010901000,14534:1010914300,
         14547:1010903500,14570:1010914100,
         20480:1011229000,20481:1011229100,20482:1011229200,20410:1011200500,20428:1011209800,
         20472:1011210400,20454:1011200700}


def menu(stage, world, point):
    if (stage,world.map_id,point['instance_id'],point['template_id']) == (DUEL,11312,698,10109191):
        return [1010919100]
    if stage in MENUS and at_guide(stage,world,point):
        return [] if world.story_progress() else [MENUS[stage]]
    return None


def at_guide(stage, world, point):
    from story_opening import SCHOOL_MAPS,SHARED_STAGES

    guide = SHARED_STAGES[str(stage)]['guide']
    return (world.map_id,point['instance_id'],point['template_id']) == (SCHOOL_MAPS[stage],guide['instance'],guide['target'])


def gift(instance, request):
    actor,fn = request['npc'],request['function_id']
    stage,token = STORY_GIFTS[fn]
    mall,world = instance.mall,instance.npcs
    store = mall.store
    rejected = [build_npc_function_response(actor,fn,error=-1)]
    with transaction_lock(store):
        state = store.state
        row = state.story_opening
        if (not instance.gameplay or instance.context or request['params'] or state.travel['pending']
                or state.powers[0][0] <= 0 or (row.get('quest'),row.get('bits')) != (stage,0)
                or world.talking != actor):
            return rejected
        point = world.interaction_point(actor)
        if not point or not at_guide(stage,world,point):
            return rejected
        replacement = fn==REPLACE_REMEDY
        if replacement and any(item.template_id==token for item in state.items):
            return rejected
        try:
            packets = award(mall,stage,token,None if replacement else 1,state)
        except PurchaseError as error:
            if str(error) != 'Bag is full':
                raise
            return [*rejected,bag_full(store)]
        world.talking = None
        return [build_npc_function_response(actor,fn,error=0),build_npc_leave_talk(actor),*packets]


def award(mall, stage, token, progress, state):
    store = mall.store
    store.assert_current_save()
    draft = copy.deepcopy(state)
    if not any(item.template_id == token for item in draft.items):
        offer = Offer(f'story.{stage}',token,1,'points',0,0)
        store._offer(offer)
        store._deliver(draft,offer,1)
    if progress is not None:
        draft.story_opening['bits'] = progress
    store._commit(draft)
    mall._restore()
    packets = mall.snapshot_packets()
    if progress is not None:
        packets.append(build_events([(1,(stage,0,1,None))]))
    return packets


def mark_victory(draft, node):
    row = draft.story_opening
    if (row.get('quest'),row.get('bits'),node['row']['boss_id'],node['row']['template_id']) != (DUEL,FIGHT,696,20109219):
        raise ValueError('庞三刀的死亡记录与当前剧情切磋不符')
    row['bits'] = TOKEN_DUE
    draft.travel['instance']['phase'] = 'complete'


def bag_full(store):
    return build_system_chat('请腾出背包空间以领取剧情道具。',server_time=int(store.wall_clock()))


def claim_duel_token(mall, *, warn_full=False):
    store = mall.store
    with transaction_lock(store):
        state = store.state
        row = state.story_opening
        if (row.get('quest'),row.get('bits')) != (DUEL,TOKEN_DUE) or state.travel['pending'] or state.powers[0][0] <= 0:
            return []
        try:
            return award(mall,DUEL,PANG_TOKEN,DUEL_DONE,state)
        except PurchaseError as error:
            if str(error) != 'Bag is full':
                raise
            return [bag_full(store)] if warn_full else []


def leave_by_vendor(instance, request):
    actor,fn = request['npc'],request['function_id']
    context = instance.context
    world = instance.npcs
    if (instance.gameplay and context and (context['plane_id'],world.map_id) == (508316,11312)
            and not instance.mall.store.state.travel['pending'] and not request['params'] and world.talking == actor
            and (point := world.interaction_point(actor)) and (point['instance_id'],point['template_id']) == (698,10109191)):
        return instance._leave(b'xuhai-vendor-exit',[build_npc_function_response(actor,fn,error=0),
                                                   build_npc_leave_talk(actor)])
    return [build_npc_function_response(actor,fn,error=-1)]
