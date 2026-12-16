"""只读展开普通NPC商店的一单位报价，保留实际NPC绑定和交互前提。"""
from collections import Counter
from dataclasses import asdict
from types import SimpleNamespace
import hashlib
import json


def build(core, now, location, encoded):
    from native_npc_shops import NpcShops, CATALOG
    from native_purchase_store import PurchaseStore, PurchaseError
    from native_mall_catalog import MallCatalog
    from native_item_lifetime import initial_fields
    from housing_deed_exchange import add_shop, original, SHOP
    from native_identity_supplies import RULES as SUPPLY_RULES
    from native_identity_escort_supply import SHELF as ESCORT_SHELF
    from native_dungeon_entry_npcs import ENTRY_TEMPLATES

    catalog = add_shop(json.loads(CATALOG.read_bytes()))
    store = object.__new__(PurchaseStore)
    store.policies = MallCatalog().policies
    store.wall_clock = lambda: now
    consumer = object.__new__(NpcShops)
    consumer.mall = SimpleNamespace(store=store)
    routes, by_shop = {}, {}

    def add_route(shop_id, route):
        ident = 'npc-route:' + ':'.join(str(route[key]) for key in ('map_id', 'instance_id', 'template_id', 'function_id'))
        route['shop_id'] = shop_id
        route['source_row_sha256'] = hashlib.sha256(encoded(route['source'])).hexdigest()
        assert ident not in routes
        routes[ident] = route
        by_shop.setdefault(shop_id, []).append(ident)

    for region in ('jiuhua', 'jiangnan', 'yanyun'):
        manifest_path = 'static/npc/jiuhua_world_npcs.json' if region == 'jiuhua' else 'static/dungeons/' + region + '_entry_world_npcs.json'
        binding_path = 'static/npc/npc_service_functions.json' if region == 'jiuhua' else 'static/dungeons/' + region + '_entry_functions.json'
        manifest = json.loads((core / manifest_path).read_bytes())
        bindings = json.loads((core / binding_path).read_bytes())
        for point in manifest['npcs']:
            template = str(point['template_id'])
            definition = manifest['definitions'][template]
            if definition['type'] not in (1, 2) or not definition['avatar_id'] or not definition.get('selectable') or definition.get('hide_condition'):
                continue
            binding = bindings['npcs'].get(template, {})
            for fid in binding.get('unconditional_leaves', []):
                tree = binding.get('nodes', {}).get(str(fid), {}).get('tree', {})
                params = tree.get('arrays', {}).get('func_params', [])
                if tree.get('attributes', {}).get('iFunc_type') != '1' or not params or str(params[0]) not in catalog['shops']:
                    continue
                assert int(template) not in ENTRY_TEMPLATES
                add_route(params[0], dict(map_id=manifest['map_id'], instance_id=point['instance_id'],
                    template_id=int(template), function_id=fid, manifest=manifest_path, bindings=binding_path,
                    source=dict(point=point, definition=definition, function_tree=tree),
                    origin='current_WorldNpcs_base_manifest_and_unconditional_shop_leaf'))
    deed = original()
    service = deed['service']
    assert service['attributes']['iFunc_type'] == '1' and service['arrays']['func_params'][0] == SHOP
    for map_id, row in deed['points'].items():
        point = row['point']
        add_route(SHOP, dict(map_id=int(map_id), instance_id=point['instance_id'], template_id=point['template_id'],
            function_id=service['id'], source=dict(point=point, definition=deed['npc'], function_tree=service),
            manifest='static/mall/house_deed_exchange_original_20261120.json',
            bindings='housing_deed_exchange.add_world_npcs', origin='current_explicit_house_deed_world_merge'))

    rules, edges, rejected = {}, [], []
    intercepted = set(SUPPLY_RULES) | {ESCORT_SHELF}
    for key, row in sorted(catalog['shelves'].items(), key=lambda pair: int(pair[0])):
        rule_id = 'npc:shelf:' + key
        row_hash = hashlib.sha256(encoded(row)).hexdigest()
        try:
            offer, prices = consumer._quote(row)
            expire_time, expire_duration = initial_fields(offer.template_id, now)
        except (PurchaseError, ValueError) as error:
            rejected.append(dict(id=rule_id, reason=str(error), source=row, source_row_sha256=row_hash,
                                 status='runtime_quote_or_output_preflight_rejected'))
            continue
        assert offer.unit_price > 0
        allowed_routes = sorted(ident for shop_id in row['shop_ids'] for ident in by_shop.get(shop_id, [])
            if int(key) in catalog['shops'][str(shop_id)]['shelf_ids'])
        unresolved = []
        if not allowed_routes:
            unresolved.append(dict(kind='no_verified_static_npc_binding', shop_ids=row['shop_ids']))
        if int(key) in intercepted:
            unresolved.append(dict(kind='upstream_identity_supply_route', shelf_id=int(key)))
        material = int(offer.currency[5:]) if offer.currency.startswith('item.') else None
        material_policy = dict(accepts_bound=True, accepts_unbound=True, unexpired=True,
            subtype=[0, 2] if row['shop_ids'] == [SHOP] else [0],
            subtype2_condition='house_deed.forbid_seconds == 0' if row['shop_ids'] == [SHOP] else None) if material is not None else None
        predicates = [dict(kind='request_owner_and_route', request_mid=0x37de, action=2,
            actor='request.owner == mall.actor', npc_actor_family=2,
            chain=['CareerSession', 'identity.supplies/escort pass-through', 'NpcShops.handle_request']),
            dict(kind='verified_static_npc_binding', any_of=allowed_routes,
                 meaning='候选NPC必须来自所列场景实例和无条件商店功能叶；未假设能到达该NPC'),
            dict(kind='owned_open_scene', expression='opened == (world.scene, request.npc, request.shop_id)',
                 shop_and_shelf_membership_rechecked=True, current_state='unknown_no_role_loaded'),
            dict(kind='physical_npc_interaction', world_ready=True, visible=True, selectable=True,
                 native_sample_required_if_previously_seen=True,
                 fallback_wire_position_before_first_native_sample=True, terrain_ground_sample_required=True,
                 same_layer=True, distance_squared_less_than=300 ** 2,
                 distance_axes='native physical XYZ; wire Z uses ground.z_factor',
                 story_visibility_and_npc_specific_gates=True, current_state='unknown_no_role_loaded'),
            dict(kind='authoritative_inventory_and_save', current_save=True, bag_space=True,
                 receipt_capacity=True, existing_wallet_balance=True, initial_wallet_assumed=False,
                 output_flags=offer.flags, output_initial_lifetime=[expire_time, expire_duration]),
            dict(kind='currency_and_material_policy', currency=offer.currency, count=offer.unit_price,
                 material=material_policy, bound_silver_not_substituted_for_silver=True,
                 weekly_calendar_credit_requires_actual_role_level=True)]
        rules[rule_id] = dict(provider='npc_shops', source=row, source_row_sha256=row_hash,
            offer=asdict(offer), displayed_prices=list(prices), predicates=predicates,
            unresolved_constraints=unresolved, route_ids=allowed_routes)
        resource = 'item:' + str(material) if material is not None else 'wallet:' + offer.currency
        edges.append(dict(id=rule_id, provider='npc_shops', rule_id=rule_id, predicates_ref=rule_id,
            status='unresolved_constraints' if unresolved else 'parsed_conditional_hyperedge',
            inputs=[dict(resource=resource, count=offer.unit_price)],
            outputs=[dict(resource='item:' + str(offer.template_id), count=offer.pack_count, flags=offer.flags)],
            route_ids=allowed_routes, material_policy=material_policy, unresolved_constraints=unresolved,
            quantity_basis='one_purchase_unit_at_real_quote; independent_single_lot_witness_not_a_spending_plan'))
    assert len(rules) == len(edges) == 214 and len(rejected) == 3
    return dict(schema='tianya-mall-npc-shop-conditional-subgraph-v1',
        interpretation=dict(complete_reachability=False, coverage_denominator_eligible=False,
            scope='当前NpcShops._quote及输出生命周期预检通过的214货架；仅一单位买入，不展开售店或身份额外补给',
            route_scope='九华/江南/燕云基础场景加真实房契商店合并；其他场景未猜测',
            activation='只有全部实物/钱包单批数量达到真实价格且具有已核实静态绑定才进入条件闭包；动态交互前提随规则保留',
            initial_wallets_assumed=False, npc_accessibility_assumed=False,
            accumulated_spending_or_role_feasibility_solved=False,
            role_saves_loaded=False, purchase_or_consume_requests_executed=False,
            constructors_with_save_side_effects_called=False),
        rules=rules, hyperedges=edges, routes=routes, rejected_shelves=rejected,
        shops=catalog['shops'], shops_sha256=hashlib.sha256(encoded(catalog['shops'])).hexdigest(),
        summary=dict(catalog_shelves=len(catalog['shelves']), rule_count=len(rules), hyperedge_count=len(edges),
            parsed_hyperedge_count=sum(edge['status'] == 'parsed_conditional_hyperedge' for edge in edges),
            quote_or_output_rejected=len(rejected), static_route_count=len(routes),
            static_route_shop_count=len(by_shop), output_template_count=len({edge['outputs'][0]['resource'] for edge in edges}),
            currency_counts=dict(Counter(rule['offer']['currency'] for rule in rules.values()))),
        evidence=[location('native_npc_shops.py', '    def _quote('),
                  location('native_npc_shops.py', '    def _bound('),
                  location('native_npc_shops.py', '    def handle_request('),
                  location('native_world_npcs.py', '    def __init__('),
                  location('native_world_npcs.py', '    def interaction_point('),
                  location('static/dungeons/build_all_entry_world.py', 'def merge_world_catalog('),
                  location('housing_deed_exchange.py', 'def add_world_npcs('),
                  location('housing_deed_exchange.py', 'def add_shop('),
                  location('career_session.py', '                result=self.npc_shops.handle_request('),
                  location('native_identity_supplies.py', '        if sid not in RULES:return None'),
                  location('native_identity_escort_supply.py', ' def handle_request('),
                  location('native_purchase_store.py', '    def _exchange_candidates(')],
        remaining_gaps=[dict(kind='live_role_and_npc_access_not_proven', scope='场景、打开状态、NPC可见、原生位置、地形层、距离及背包'),
            dict(kind='sales_and_extra_stocks_not_expanded', scope='售店退款、身份Supplies/escort额外货架与其他场景'),
            dict(kind='multi_purchase_accumulation_not_solved', scope='多单位/多商品消费总预算、同时持有和长期库存；不以钱包见证广播同币商品')])


def verify(document, encoded):
    rules = document['rules']
    assert hashlib.sha256(encoded(document['shops'])).hexdigest() == document['shops_sha256']
    assert len(document['hyperedges']) == len({edge['id'] for edge in document['hyperedges']})
    for rule in [*rules.values(), *document['rejected_shelves']]:
        assert hashlib.sha256(encoded(rule['source'])).hexdigest() == rule['source_row_sha256']
    for route in document['routes'].values():
        assert hashlib.sha256(encoded(route['source'])).hexdigest() == route['source_row_sha256']
        tree = route['source']['function_tree']
        assert tree['attributes']['iFunc_type'] == '1' and tree['arrays']['func_params'][0] == route['shop_id']
    for edge in document['hyperedges']:
        rule = rules[edge['predicates_ref']]
        offer = rule['offer']
        assert edge['route_ids'] == rule['route_ids']
        assert all(ident in document['routes'] for ident in edge['route_ids'])
        for ident in edge['route_ids']:
            shop = document['routes'][ident]['shop_id']
            assert shop in rule['source']['shop_ids']
            assert rule['source']['shelf_id'] in document['shops'][str(shop)]['shelf_ids']
        cost, = [cost for cost in rule['source']['costs'] if cost['money_type']]
        assert offer['unit_price'] == cost['cost_param1']
        assert offer['template_id'] == rule['source']['item_id']
        assert offer['pack_count'] == rule['source']['quantity_per_unit']
        assert offer['flags'] == rule['source']['source']['bound']
        expected = 'item:' + offer['currency'][5:] if offer['currency'].startswith('item.') else 'wallet:' + offer['currency']
        assert edge['inputs'] == [dict(resource=expected, count=offer['unit_price'])]
        assert edge['outputs'] == [dict(resource='item:' + str(offer['template_id']), count=offer['pack_count'], flags=offer['flags'])]
        assert edge['status'] != 'parsed_conditional_hyperedge' or edge['route_ids'] and not edge['unresolved_constraints']
    document['verification'] = dict(source_row_hashes_checked=True, static_npc_and_function_cross_references_checked=True,
        shop_shelf_membership_checked=True, raw_shelf_cost_count_binding_checked=True,
        real_quote_cost_count_binding_checked=True, all_214_output_lifetimes_preflighted=True,
        upstream_supplies_interception_checked=True, current_role_or_npc_access_claimed=False)
