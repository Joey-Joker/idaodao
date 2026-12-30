"""只读核对NPC子图和联合闭包；仅在指定路径写小型验证报告。"""
from pathlib import Path
from types import SimpleNamespace
import argparse
import ast
import copy
import hashlib
import json
import sys

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))
from build_mall_current_reachability_20261125 import encoded, location
from build_mall_market_subgraph_20261125 import dependency_closure, verify as verify_joint
from build_mall_npc_shop_subgraph_20261126 import build, verify
from native_items import NormalItem
from native_purchase_store import PurchaseStore
from native_world_npcs import WorldNpcs, npc_actor_id
from native_npc_shops import NpcShops


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--graph-dir', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    docs = {name: json.loads((args.graph_dir / (name + '.json')).read_bytes())
            for name in ('current', 'market', 'cook', 'fitting', 'npc')}
    document, joint, npc = docs['current'], docs['market'], docs['npc']
    sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    checks = []

    def checked(name, condition, **evidence):
        assert condition, name
        checks.append(dict(name=name, passed=True, **evidence))

    def seeds(edge, count=None):
        return {dep['resource']: dict(count=dep['count'] if count is None else count,
                                     product_id='control_only_no_purchase') for dep in edge['inputs']}

    def control_closure(lots, selected_edges):
        # 正式图根只能是实物；金额边界使用明确的测试钱包发货夹具。
        fixtures = []
        item_roots = {key: value for key, value in lots.items() if key.startswith('item:')}
        for resource, value in lots.items():
            if not resource.startswith('wallet:'):
                continue
            item_roots['item:2491120'] = dict(count=1, product_id='test_fixture_only')
            fixtures.append(dict(id='fixture:' + resource, provider='test_fixture_only',
                status='parsed_conditional_hyperedge', inputs=[dict(resource='item:2491120', count=1)],
                outputs=[dict(resource=resource, count=value['count'])]))
        result = dependency_closure(item_roots, fixtures + selected_edges)
        result['activated_hyperedge_ids'] = [ident for ident in result['activated_hyperedge_ids']
                                              if not ident.startswith('fixture:')]
        return result

    rebuilt = build(CORE, joint['evaluated_at_timestamp'], location, encoded)
    verify(rebuilt, encoded)
    checked('real_quote_and_preflight_rebuild_214_plus_3', all(rebuilt[key] == npc[key]
        for key in ('rules', 'hyperedges', 'routes', 'shops', 'shops_sha256', 'rejected_shelves', 'summary')),
        rules=len(rebuilt['rules']), rejected=len(rebuilt['rejected_shelves']))
    checked('all_npc_shop_source_and_membership_hashes_verified',
        npc['verification']['shop_shelf_membership_checked'] and npc['verification']['raw_shelf_cost_count_binding_checked'])

    edges = npc['hyperedges']
    cash = [edge for edge in edges if edge['inputs'][0]['resource'] == 'wallet:bound_silver']
    cheap, expensive = min(cash, key=lambda e: e['inputs'][0]['count']), max(cash, key=lambda e: e['inputs'][0]['count'])
    checked('empty_wallet_activates_no_npc_shelf', not dependency_closure({}, edges)['activated_hyperedge_ids'])
    low = control_closure(seeds(cheap), [cheap, expensive])
    checked('same_currency_low_price_does_not_broadcast_high_price',
        low['activated_hyperedge_ids'] == [cheap['id']], cheap=cheap['id'], expensive=expensive['id'])
    checked('below_and_exact_real_price_boundary',
        not control_closure(seeds(expensive, expensive['inputs'][0]['count'] - 1), [expensive])['activated_hyperedge_ids']
        and control_closure(seeds(expensive), [expensive])['activated_hyperedge_ids'] == [expensive['id']])
    silver = next(edge for edge in edges if edge['inputs'][0]['resource'] == 'wallet:silver')
    checked('bound_silver_cannot_pay_silver_shelf',
        not control_closure(seeds(expensive), [silver])['activated_hyperedge_ids'])
    grants = [edge for edge in joint['gift_wallet_hyperedges']
              if edge['outputs'][0] == dict(resource='wallet:bound_silver', count=5000000)]
    pair = grants[:2]
    pair_seeds = {dep['resource']: dict(count=dep['count'], product_id='control_only')
                  for edge in pair for dep in edge['inputs']}
    lot = dependency_closure(pair_seeds, pair + [expensive])
    checked('two_real_wallet_grants_are_not_added_to_pay_10m', len(pair) == 2
        and lot['resource_lots']['wallet:bound_silver']['count'] == 5000000
        and expensive['id'] not in lot['activated_hyperedge_ids'], grant_ids=[edge['id'] for edge in pair])

    deed = next(edge for edge in edges if edge['inputs'][0]['resource'].startswith('item:'))
    checked('deed_material_missing_and_exact_count_boundary',
        not dependency_closure({}, [deed])['activated_hyperedge_ids']
        and dependency_closure(seeds(deed), [deed])['activated_hyperedge_ids'] == [deed['id']])
    checked('deed_policy_keeps_bound_expiry_and_subtype2_restriction', all(
        edge['material_policy'] == dict(accepts_bound=True, accepts_unbound=True, unexpired=True,
            subtype=[0, 2], subtype2_condition='house_deed.forbid_seconds == 0')
        for edge in edges if edge['material_policy'] is not None))
    store = object.__new__(PurchaseStore)
    store.wall_clock = lambda: joint['evaluated_at_timestamp']
    tid = int(deed['inputs'][0]['resource'][5:])
    material = NormalItem(tid, 1, 1, 0)
    items = [material, NormalItem(tid, 2, 1, 1, flags=1),
        NormalItem(tid, 3, 1, 2, subtype=2, house_deed=dict(forbid_seconds=0)),
        NormalItem(tid, 4, 1, 3, subtype=2, house_deed=dict(forbid_seconds=1)),
        NormalItem(tid, 5, 1, 4, expire_time=joint['evaluated_at_timestamp']),
        NormalItem(tid, 6, 1, 5, expire_time=joint['evaluated_at_timestamp'] + 1)]
    selected = lambda deeds: [item.guid for item in store._exchange_candidates(SimpleNamespace(items=items), tid, exchange_deeds=deeds)]
    checked('real_material_filter_bound_unbound_expiry_and_deed_forbid',
        selected(True) == [1, 2, 3, 6] and selected(False) == [1, 2, 6])

    for broken_kind in ('missing_route', 'wrong_shop'):
        broken = copy.deepcopy(npc)
        target = broken['hyperedges'][0]
        if broken_kind == 'missing_route':
            target['route_ids'] = ['not_a_route']
        else:
            route = next(key for key, row in broken['routes'].items()
                         if row['shop_id'] not in broken['rules'][target['rule_id']]['source']['shop_ids'])
            target['route_ids'] = [route]
        broken['rules'][target['rule_id']]['route_ids'] = target['route_ids']
        rejected = False
        try:
            verify(broken, encoded)
        except AssertionError:
            rejected = True
        checked(broken_kind + '_cannot_pass_graph_verification', rejected)
    blocked = dict(expensive, status='unresolved_constraints', route_ids=[],
                   unresolved_constraints=[dict(kind='no_verified_static_npc_binding')])
    checked('unresolved_npc_route_never_activates',
        not control_closure(seeds(blocked), [blocked])['activated_hyperedge_ids'])
    checked('all_rules_keep_scene_distance_layer_save_and_output_lifetime', all(
        any(p['kind'] == 'owned_open_scene' and p['shop_and_shelf_membership_rechecked'] for p in rule['predicates'])
        and any(p['kind'] == 'physical_npc_interaction' and p['distance_squared_less_than'] == 90000
                and p['same_layer'] and p['terrain_ground_sample_required'] for p in rule['predicates'])
        and any(p['kind'] == 'authoritative_inventory_and_save' and p['current_save']
                and len(p['output_initial_lifetime']) == 2 and not p['initial_wallet_assumed'] for p in rule['predicates'])
        for rule in npc['rules'].values()))

    route = next(iter(npc['routes'].values()))
    actor = npc_actor_id(route['map_id'], route['instance_id'])
    x, y = (route['source']['point']['position'][axis] for axis in ('x', 'y'))
    point = dict(instance_id=route['instance_id'], template_id=route['template_id'],
                 definition=route['source']['definition'], x=x, y=y, layer=0)
    world = object.__new__(WorldNpcs)
    world._refresh_native_position = lambda: None
    world._story_visible = lambda point: True
    world.native_position_seen = False
    world.ready = True
    world.visible = {actor}
    world.by_actor = {actor: point}
    world.physical_position = None
    world.height_details = {str(point['instance_id']): dict(z_factor=2, physical_z=100)}
    world.position = (x + 299, y, 50, 0)
    checked('real_interaction_accepts_nearby_ground_and_layer', world.interaction_point(actor) is point)
    world.position = (x + 300, y, 50, 0)
    distance_rejected = world.interaction_point(actor) is None
    world.position = (x, y, 50, 1)
    layer_rejected = world.interaction_point(actor) is None
    world.position = (x, y, 50, 0)
    ground = world.height_details.pop(str(point['instance_id']))
    ground_rejected = world.interaction_point(actor) is None
    world.height_details[str(point['instance_id'])] = ground
    world.native_position_seen = True
    sample_rejected = world.interaction_point(actor) is None
    world.native_position_seen = False
    checked('real_interaction_rejects_300_boundary_layer_missing_ground_stale_native_sample',
        distance_rejected and layer_rejected and ground_rejected and sample_rejected)
    world.functions = dict(npcs={str(point['template_id']): dict(
        unconditional_leaves=[route['function_id']], nodes={str(route['function_id']): dict(tree=route['source']['function_tree'])})})
    consumer = object.__new__(NpcShops)
    consumer.world, consumer.catalog = world, dict(shops=npc['shops'])
    wrong_shop = next(int(shop) for shop in npc['shops'] if int(shop) != route['shop_id'])
    checked('real_bound_requires_exact_npc_shop_function', consumer._bound(actor, route['shop_id'])
        and not consumer._bound(actor, wrong_shop))
    from native_identity_supplies import RULES as SUPPLIES
    from native_identity_escort_supply import SHELF as ESCORT
    checked('upstream_identity_supply_shelves_excluded', not ({int(rule['source']['shelf_id'])
        for rule in npc['rules'].values()} & (set(SUPPLIES) | {ESCORT})))

    verify_joint(joint)
    checked('complete_joint_fixed_points_and_witness_order_recomputed', joint['verification']['fixed_point_recomputed'])
    for name, scope in joint['scopes'].items():
        summary = scope['summary']['npc_shops']
        active = set(scope['activated_hyperedge_ids'])
        checked(name + '_npc_net_direct_recursive_reconciled',
            summary['with_npc_shops_item_count'] - summary['without_npc_shops_item_count'] == summary['net_new_template_count']
            and summary['direct_new_template_count'] + summary['recursive_new_template_count'] == summary['net_new_template_count'],
            counts={key: value for key, value in summary.items() if key.endswith('_count')})
        checked(name + '_pending_shelves_never_activated', all(row['hyperedge'] not in active
            and (row['unmet_dependencies'] or row['unresolved_constraints'] or row['unmet_time_predicates'])
            for row in scope['npc_shop_pending']), pending=len(scope['npc_shop_pending']))
    current = joint['scopes']['current_quote_supported']
    wallet_lot = current['resource_lots']['wallet:bound_silver']
    witness = next(row for row in current['witness_events'] if row['id'] == wallet_lot['witness'])
    wallet_edge = next(row for row in joint['gift_wallet_hyperedges'] if row['id'] == witness['hyperedge'])
    checked('bound_silver_witness_is_real_gift_not_initial_wallet',
        witness['hyperedge'].startswith('wallet:gift:2491120:') and wallet_lot['count'] == 125000000
        and wallet_edge['inputs'] == [dict(resource='item:2491120', count=1)], witness=witness)
    links = [(document['market_exchange_extension'], 'market'),
        *[(source[key], name) for source in (document, joint) for key, name in (
            ('identity_cook_boxes_extension', 'cook'), ('fitting_lottery_extension', 'fitting'), ('npc_shops_extension', 'npc'))]]
    checked('all_seven_report_sha_links_match', all(ref['sha256'] == sha(args.graph_dir / (name + '.json')) for ref, name in links))
    audit = json.loads((CORE / document['audit']['path']).read_bytes())
    audit_changes = [dict(path=name.replace(chr(92), '/'), audit_sha256=value,
        build_sha256=sha(CORE / name.replace(chr(92), '/')), matches=False)
        for name, value in audit['source_hashes'].items() if sha(CORE / name.replace(chr(92), '/')) != value]
    quote_verified = not audit_changes and audit['store_version'] == document['audit']['build_store_version']
    checked('all_43_purchase_inputs_rechecked_and_drift_status_truthful', len(audit['source_hashes']) == 43
        and audit_changes == document['input_hash_verification']['root_audit_mismatches']
        and document['audit']['current_quote_verified'] == quote_verified
        and all(report['interpretation']['current_quote_verified'] == quote_verified
                for report in (joint, docs['cook'], docs['fitting'], npc)),
        matched_count=43-len(audit_changes), drift=audit_changes)
    checked('historical_audit_and_current_store_version_separated',
        document['audit']['store_version'] == audit['store_version']
        and document['audit']['matched_source_count'] == 43-len(audit_changes)
        and document['audit']['drifted_source_count'] == len(audit_changes)
        and document['audit']['evidence_status'] == ('source_matched_purchase_audit' if quote_verified else 'historical_purchase_audit'),
        audit_store_version=audit['store_version'], build_store_version=document['audit']['build_store_version'])
    observed = document['input_hash_verification']['snapshot_only_sources']
    checked('unexpanded_sources_hashed_without_behavior_claim',
        {row['path'] for row in observed} == {'native_fashion_dye.py', 'native_inventory_discard.py', 'native_partner_summons.py'}
        and all(row['sha256'] == sha(CORE / row['path']) == document['source_hashes'][row['path']]
                and row['scope'].startswith('source_hash_observation_only') for row in observed))
    historical = document['input_hash_verification']['previous_round_inputs']['historical_verification']
    checked('accepted_342_input_20_control_snapshot_meaning_preserved',
        historical['input_count'] == 342 and historical['graph_controls_passed'] == 20
        and 'not_current_final' in historical['meaning'])
    publication = json.loads((CORE / 'static/mall/npc_shop_graph_validation_20261126.json').read_bytes())
    checked('previous_five_formal_reports_unchanged_before_root_refresh',
        len(publication['formal_reports']) == 5 and all(sha(CORE / row['path']) == row['sha256']
            for row in publication['formal_reports'].values()))
    previous_audit = document['audit']['previous_store254_final_audit']
    checked('historical_store254_final_audit_preserved', previous_audit['store_version'] == 254
        and previous_audit['sha256'] == sha(CORE / previous_audit['path'])
        and previous_audit['product_details_unchanged'])
    for name in ('build_mall_current_reachability_20261125.py', 'build_mall_market_subgraph_20261125.py',
                 'build_mall_npc_shop_subgraph_20261126.py', Path(__file__).name):
        ast.parse((CORE / 'static' / name).read_text(encoding='utf8'))
    drift = [dict(path=name, snapshot_sha256=value, current_sha256=sha(CORE / name))
             for name, value in document['source_hashes'].items() if sha(CORE / name) != value]
    checked('all_graph_input_hashes_match_current', not drift, input_count=len(document['source_hashes']))
    report = dict(schema='mall-npc-shop-graph-controls-v1',
        publication_status='validated_temporary_snapshot_before_authorized_publication',
        checks=checks, passed=len(checks), failed=0, source_snapshot_count=len(document['source_hashes']),
        source_drift_since_build=drift, purchase_dependency_count=43, purchase_dependency_changes=audit_changes,
        files={name: dict(path=str(args.graph_dir / (name + '.json')), sha256=sha(args.graph_dir / (name + '.json'))) for name in docs},
        test_script=dict(path=str(Path(__file__).resolve()), sha256=sha(Path(__file__))),
        npc_summary=npc['summary'], joint_summary={name: scope['summary']['npc_shops'] for name, scope in joint['scopes'].items()},
        key_source_hashes={name: value for name, value in document['source_hashes'].items() if name in (
            'native_gifts.py', 'native_partners.py', 'native_key_boxes.py', 'native_identity_cook_boxes.py',
            'native_cultivation.py', 'native_inventory_discard.py', 'native_fashion_dye.py', 'native_partner_summons.py')},
        remaining_groups={status: [row['id'] for row in document['missing_providers'] if row['status'] == status]
                          for status in ('not_expanded', 'partially_expanded')},
        safety=dict(role_loaded=False, production_source_modified=False, transaction_executed=False,
                    wallet_boundary_fixtures_test_only=True, fixtures_in_production_graph=False))
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(json.dumps(dict(passed=len(checks), failed=0, source_snapshot_count=len(document['source_hashes']),
                         report=str(args.output.resolve())), ensure_ascii=False))


if __name__ == '__main__':
    main()
