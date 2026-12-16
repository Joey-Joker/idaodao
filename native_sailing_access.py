"""Original officer and harbor NPC crossings between the mainland and East Sea."""

from hashlib import sha256

from native_purchase_store import PurchaseError, transaction_lock
from native_ship_refit import YARDS
from native_travel_catalog import tables, transfer_location
from npc_protocol import build_npc_function_response, decode_npc_function_request


# NpcFuncTreeCfg, NpcFuncCond and event groups 1309, 1310 and 1117.
# Menu -> (paired shipyard menu, transfer, minimum level).
OUTBOUND = {
    6008101: (6008100, 1006401, 90),
    6008201: (6008200, 1005601, 85),
    6008301: (6008300, 1005701, 90),
}
HAIHE_PORT_MENU = 6008201

# Exact original DesignerStats points for the two return choices at each port.
HARBOR_NPCS = {
    10064: (1090519096, 60004, 122309, 41182, '船舶使 许鑫俊', 90002368),
    10056: (1107296297, 60009, 138020, 85264, '兔牙老六', 30000159),
    10057: (1124073500, 60015, 137772, 99859, '余北落', 90002456),
    10065: (1140850714, 60020, 64586, 140398, '朱五十六', 90002191),
    10055: (1157627939, 60025, 129549, 78579, '黄烨', 90001630),
}
ROUTES = {menu: (*YARDS[yard][:3], transfer) for menu, (yard, transfer, _) in OUTBOUND.items()}
ROUTES.update({tid * 100 + leaf: (mid, instance, tid, transfer)
               for mid, (instance, tid, *_rest) in HARBOR_NPCS.items()
               for leaf, transfer in ((3, 500016), (4, 500017))})


def add_world_npcs(catalog):
    from static.dungeons.build_all_entry_world import merge_world_catalog
    from native_sailing_quests import INTRO_NPCS

    worlds = {}
    for mid, (instance, tid, x, y, name, avatar) in HARBOR_NPCS.items():
        key = str(tid)
        point = dict(instance_id=instance, template_id=tid, position=dict(x=x, y=y))
        npc = dict(id=tid, name=name, type=1, level=70, avatar_id=avatar, selectable=1)
        menus = [tid * 100 + 3, tid * 100 + 4]
        worlds[mid] = (dict(map_id=mid, npcs=[point], definitions={key: npc}),
                       dict(npcs={key: dict(unconditional_roots=menus, unconditional_leaves=menus)}))
    for mid, instance, tid, x, y, name, avatar in INTRO_NPCS:
        manifest, functions = worlds.setdefault(mid, (dict(map_id=mid, npcs=[], definitions={}), dict(npcs={})))
        manifest['npcs'].append(dict(instance_id=instance, template_id=tid, position=dict(x=x, y=y)))
        manifest['definitions'][str(tid)] = dict(id=tid, name=name, type=1, level=70, avatar_id=avatar, selectable=1)
        if (mid, instance, tid) == (10056, 1107296304, 60006):
            from native_sailing_investment import source as investment_source

            invest = investment_source()['invest_menu']['row']['id']
            functions['npcs'][str(tid)] = dict(unconditional_roots=[invest], unconditional_leaves=[])
    return merge_world_catalog(catalog, worlds)


def available(world, menu):
    return (menu not in OUTBOUND or
            (OUTBOUND[menu][2] <= world.role['level'] <= 200 and
             (menu != HAIHE_PORT_MENU or (world.haihe_shipyard_access is not None
                                          and world.haihe_shipyard_access()))))


def outbound_menu(world, point):
    # The outbound roots are conditional and are not in the static NPC binding.
    menu = point['template_id'] * 100 + 1
    route = ROUTES.get(menu)
    if (menu in OUTBOUND and (world.map_id, point['instance_id'], point['template_id']) == route[:3]
            and available(world, menu)):
        return menu
    return None


def enter_port(coordinator, inner):
    mall = coordinator.active[2]
    store = mall.store
    try:
        req = decode_npc_function_request(inner, store.actor)
    except ValueError:
        return []
    actor, menu = req['npc'], req['function_id']
    mid, instance, tid, transfer = ROUTES[menu]
    token = sha256(mall.nonce.encode() + inner).hexdigest()
    world = coordinator.npcs
    with transaction_lock(store):
        point = world.interaction_point(actor)
        progress = store.state.travel
        if (not coordinator.scene_ready or progress['instance'] or progress['pending']
                or store.state.powers[0][0] <= 0 or req['params'] or world.talking != actor or point is None
                or (world.map_id, point['instance_id'], point['template_id']) != (mid, instance, tid)
                or not available(world, menu)):
            return [build_npc_function_response(actor, menu, error=-1)]
        try:
            store.assert_current_save()
            if progress['history'].get(token) == 'complete':
                return [build_npc_function_response(actor, menu, error=0)]
            target = transfer_location(tables()[1][transfer])
            packets = coordinator.travel.story_transfer(transfer, target, token=token)
        except (PurchaseError, OSError) as error:
            mall.emit('sailing_port_transfer_failed', actor=store.actor, menu=menu, reason=str(error))
            return [build_npc_function_response(actor, menu, error=-1)]
        return [build_npc_function_response(actor, menu, error=0), *packets]
