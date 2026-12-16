"""只读加载真实Market规则；逐边核对数量依赖，不执行事务。"""
from collections import Counter, defaultdict
from dataclasses import asdict
from types import SimpleNamespace
import ast
import hashlib
import json
import re


def item(tid):
    return 'item:' + str(tid)


def wallet(currency):
    return 'wallet:' + currency


def expression(node):
    if isinstance(node, ast.Call):
        return dict(call=node.func.id, arguments=[arg.value for arg in node.args])
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.BoolOp):
        return dict(operator='all' if isinstance(node.op, ast.And) else 'any',
                    operands=[expression(child) for child in node.values])
    return dict(operator='comparison_chain', left=expression(node.left),
                comparisons=[dict(operator='gt' if isinstance(op, ast.Gt) else 'gte',
                                  right=expression(right))
                             for op, right in zip(node.ops, node.comparators, strict=True)])


def market_rules(core, now, location, encoded):
    import native_market as native
    import charm_shop
    from native_mall_catalog import MallCatalog
    from native_purchase_store import PurchaseStore
    from native_item_lifetime import initial_fields

    # 不运行存档构造器，仅向真实quote提供物品策略与固定时钟。
    store = object.__new__(PurchaseStore)
    store.policies = MallCatalog().policies
    store.wall_clock = lambda: now
    market = native.Market(SimpleNamespace(actor=1, store=store), 'graph_read_only',
                           lambda *args, **kwargs: None)
    edges, rejected = [], []
    for key, row in sorted(market.catalog['shelves'].items(), key=lambda pair: int(pair[0])):
        sid, source = int(key), row['source']
        active = [cost for cost in row['costs'] if cost['money_type']]
        raw_dependencies = []
        for index, cost in enumerate(active):
            if cost['money_type'] == 7:
                resources = [item(tid) for tid in cost['cost_param2']]
            else:
                name = native.SONG_WALLET if cost['money_type'] == native.SONG_COST_TYPE else native.CURRENCIES.get(cost['money_type'])
                resources = [wallet(name)] if name else []
            raw_dependencies.append(dict(cost_slot=index, count=cost['cost_param1'],
                candidate_resources=resources, raw_cost=cost,
                resolution='single_resource' if len(resources) == 1 else 'unresolved'))
        allowed = [shop for shop in source['shop_ids']
                   if str(shop) in market.catalog['shops'] and market.allowed_shop(shop)
                   and sid in market.catalog['shops'][str(shop)]['shelf_ids']
                   and (shop != native.SONG_SHOP or sid in native.exchange_shelves())]
        record = dict(id=f'market:{sid}', provider='market_exchange', shelf_id=sid,
            source_shop_ids=source['shop_ids'], allowed_shop_ids=allowed,
            source_row_sha256=hashlib.sha256(encoded(row)).hexdigest(),
            raw_cost_dependencies=raw_dependencies,
            raw_row=row, condition_blockers=row['condition_blockers'],
            output=dict(resource=item(row['item_id']), count=row['quantity_per_unit'],
                        flags=source['bound']),
            configured_cost_slots_semantics='runtime_rejects_multiple_active_slots; no_original_AND_OR_semantics_assumed'
                if len(active) != 1 else 'single_active_cost_slot')
        if sid not in market.offers:
            record.update(status='runtime_quote_rejected', reason=market.rejected[sid])
            rejected.append(record)
            continue
        offer = market.offers[sid]
        material = store._item_currency(offer.currency)
        resource = item(material) if material is not None else wallet(offer.currency)
        predicates, unresolved = [], []
        script = source['buy_condition']
        if script:
            if source['shop_ids'] == [charm_shop.SHOP]:
                tree, notice = charm_shop.condition(script)
                predicates.append(dict(kind='role_state_expression', expression=expression(tree), notice=notice))
            elif sid in native.SHELF_ACHIEVEMENTS:
                predicates.append(dict(kind='gongli_achievement', id=native.SHELF_ACHIEVEMENTS[sid]))
            elif sid == native.LINGGU_AVATAR_SHELF:
                predicates.append(dict(kind='wardrobe_achievement', id=native.LINGGU_ACHIEVEMENT))
                predicates.append(dict(kind='time_at_least', timestamp=native.LINGGU_OPEN_AT,
                                       satisfied_at_build=now >= native.LINGGU_OPEN_AT))
            elif sid in native.FULING_FASHIONS:
                predicates.append(dict(kind='none_owned_forever', fashion_ids=list(native.FULING_FASHIONS[sid])))
            elif match := re.fullmatch(r'if CheckActorMinLevel\((\d+)\) then return true else LuaSendNotice\("[^"\n]+"\) return false end', script):
                predicates.append(dict(kind='role_level_at_least', level=int(match[1])))
            else:
                unresolved.append(dict(kind='buy_condition', script=script))
        if offer.purchase_limit is not None:
            predicates.append(dict(kind='purchase_counter_below_limit', product_id=offer.product_id,
                limit=offer.purchase_limit,
                refresh_configuration={field: source[field] for field in ('refresh_mode', 'refresh_parameter') if field in source},
                remaining='unknown_no_role_loaded'))
        if sid in native.VOUCHER_TIERS:
            predicates.append(dict(kind='current_price_tier', evaluated_unit_price=offer.unit_price,
                tiers=[dict(cumulative_end=end, unit_price=price) for end, price in native.VOUCHER_TIERS[sid]],
                assumption='first_tier_for_one_unit', counter='unknown_no_role_loaded'))
        if offer.currency == native.SONG_WALLET:
            predicates.append(dict(kind='spendable_wallet_excludes_held_money', held='unknown_no_role_loaded'))
        for field in ('refresh_start', 'refresh_end', 'sale_end', 'time_limit_condition',
                      'inventory_max', 'init_num', 'random_weight', 'group_id', 'personal_inventory_max'):
            if source.get(field):
                unresolved.append(dict(kind='unresolved_source_field', field=field, value=source[field]))
        predicates.extend([dict(kind='shop_opened', any_of=allowed),
                           dict(kind='quantity', count=1, maximum=source['max_buy_num'] or 65535),
                           dict(kind='authoritative_inventory_and_save', details='receipt_capacity, deduplication, bag_space, expiry, normal_subtype0_materials')])
        issue = None
        try:
            initial_fields(offer.template_id, now)
        except ValueError as error:
            issue = str(error)
        record.update(offer=asdict(offer), inputs=[dict(resource=resource, count=offer.unit_price)],
            outputs=[record['output']], predicates=predicates, unresolved_constraints=unresolved,
            material_policy=dict(accepts_bound=True, accepts_unbound=True, subtype=0, unexpired=True)
                if material is not None else None,
            status='runtime_output_preflight_rejected' if issue else 'no_reachable_shop_route' if not allowed
                else 'unresolved_constraints' if unresolved else 'parsed_conditional_hyperedge',
            reason=issue, quantity_basis='one_unit_at_quoted_first_tier; no_counter_or_balance_assumed')
        edges.append(record)
    return dict(shops=len(market.catalog['shops']), shelves=len(market.catalog['shelves']),
        quote_supported=len(market.offers), quote_rejected=len(market.rejected),
        market_hyperedges=edges, rejected_shelves=rejected,
        evidence=[location('native_market.py', '    def __init__('),
                  location('native_market.py', '    def quote('),
                  location('native_market.py', '        if len(active)!=1:'),
                  location('native_market.py', '    def handle_request('),
                  location('native_purchase_store.py', '    def purchase_cart('),
                  location('native_purchase_store.py', '    def _exchange_candidates('),
                  location('charm_shop.py', 'def check('),
                  location('career_session.py', '            self.market=Market('),
                  location('career_session.py', '                result=self.market.handle_request(')])


def gift_wallets(row):
    fixed = Counter()
    for grant in row.get('wallet_grants', []):
        fixed[grant['currency']] += grant['count']
    for currency, count in sorted(fixed.items()):
        yield dict(currency=currency, count=count), 'wallet_grants', dict(branch='fixed_one_use')
    mode = row.get('mode')
    if mode in ('native_weighted_pity', 'native_weighted_generic'):
        for index, draw in enumerate(row['weighted_draws']):
            for j, choice in enumerate(draw['choices']):
                if choice['weight'] <= 0 and choice.get('drop_id') not in row.get('pity_rules', {}):
                    continue
                totals = Counter()
                for grant in choice.get('wallets', []):
                    totals[grant['currency']] += grant['count']
                for currency, count in sorted(totals.items()):
                    yield dict(currency=currency, count=count), f'weighted_draws[{index}].choices[{j}].wallets', dict(
                        control_id=draw['control_id'], drop_id=choice['drop_id'], weight=choice['weight'],
                        total_weight=draw['total_weight'], pity_or_state_required=True)
    if mode == 'native_cached_random':
        for index, pool in enumerate(row['cached_pools']):
            for j, group in enumerate(pool['groups']):
                if not group['probability']['numerator'] or not group['rounds']:
                    continue
                for k, choice in enumerate(group['choices']):
                    if choice['weight'] <= 0:
                        continue
                    totals = Counter()
                    for grant in choice.get('wallet_grants', []):
                        totals[grant['currency']] += grant['count']
                    for currency, count in sorted(totals.items()):
                        yield dict(currency=currency, count=count), f'cached_pools[{index}].groups[{j}].choices[{k}].wallet_grants', dict(
                            pool_id=pool['pool_id'], probability=group['probability'],
                            rounds_witnessed=1, configured_rounds=group['rounds'],
                            weight=choice['weight'], total_weight=group['total_weight'])


def roots_with_lots(rows):
    result = {}
    for row in rows:
        counts = Counter()
        for grant in (*row['items'], *row['attached_items']):
            counts[item(grant['template_id'])] += grant['count']
        for resource, count in counts.items():
            if count > result.get(resource, {}).get('count', 0):
                result[resource] = dict(count=count, product_id=row['id'],
                    root_purchase_status=row['purchase'],
                    condition='one_purchase_lot; attached_first_buy_bonus_if_any; supplied_audit_root_not_retested')
    return result


def dependency_closure(root_lots, hyperedges):
    lots = {resource: dict(count=row['count'], witness=f'w{index:06d}')
            for index, (resource, row) in enumerate(sorted(root_lots.items()))}
    events = [dict(id=lots[resource]['witness'], resource=resource, count=row['count'], root=row)
              for resource, row in sorted(root_lots.items())]
    fired = set()
    progress = True
    while progress:
        progress = False
        for edge in hyperedges:
            if edge['id'] in fired or edge['status'] != 'parsed_conditional_hyperedge':
                continue
            if any(not predicate['satisfied_at_build'] for predicate in edge.get('predicates', [])
                   if predicate['kind'] in ('time_at_least', 'time_window')):
                continue
            if any(lots.get(dep['resource'], {}).get('count', 0) < dep['count'] for dep in edge['inputs']):
                continue
            fired.add(edge['id'])
            dependencies = [dict(resource=dep['resource'], required=dep['count'],
                                 witness=lots[dep['resource']]['witness']) for dep in edge['inputs']]
            for output in edge['outputs']:
                resource, count = output['resource'], output['count']
                if count > lots.get(resource, {}).get('count', 0):
                    event = dict(id=f'w{len(events):06d}', resource=resource, count=count,
                                 hyperedge=edge['id'], dependencies=dependencies)
                    events.append(event)
                    lots[resource] = dict(count=count, witness=event['id'])
                    progress = True
    pending = {'market_exchange': [], 'identity_cook_boxes': [], 'fitting_lottery': [], 'npc_shops': []}
    for edge in hyperedges:
        if edge['id'] in fired or edge['provider'] not in pending:
            continue
        unmet = [dict(resource=dep['resource'], required=dep['count'],
                      witnessed_single_lot=lots.get(dep['resource'], {}).get('count', 0),
                      reason='resource_not_reached' if dep['resource'] not in lots else 'single_lot_below_cost')
                 for dep in edge['inputs']
                 if lots.get(dep['resource'], {}).get('count', 0) < dep['count']]
        pending[edge['provider']].append(dict(hyperedge=edge['id'], status=edge['status'], unmet_dependencies=unmet,
            unresolved_constraints=edge.get('unresolved_constraints', []),
            unmet_time_predicates=[p for p in edge.get('predicates', [])
                                   if p['kind'] in ('time_at_least', 'time_window') and not p['satisfied_at_build']]))
    reached = sorted(int(resource[5:]) for resource in lots if resource.startswith('item:'))
    return dict(root_template_count=len(root_lots), reached_item_count=len(reached),
        root_templates=sorted(int(resource[5:]) for resource in root_lots),
        reached_items=reached, resource_lots=lots, witness_events=events,
        activated_hyperedge_ids=sorted(fired), market_pending=pending['market_exchange'],
        cook_box_pending=pending['identity_cook_boxes'],
        fitting_pending=pending['fitting_lottery'],
        npc_shop_pending=pending['npc_shops'],
        reached_wallets={resource[7:]: row for resource, row in sorted(lots.items()) if resource.startswith('wallet:')})


def extend(core, now, roots, physical_edges, rules, compiled_gifts, baseline_scopes, location, encoded, cycle_finder, cook, fitting, npc):
    market = market_rules(core, now, location, encoded)
    consumer_edges = []
    for edge in physical_edges:
        consumer_edges.append(dict(id='consumer:' + edge['id'], provider=edge['provider'],
            rule_id=edge['rule_id'], physical_edge_id=edge['id'],
            status='parsed_conditional_hyperedge',
            inputs=[dict(resource=item(edge['source']), count=1),
                    *[dict(resource=item(dep['template_id']), count=dep['count'])
                      for dep in edge.get('required_items', [])]],
            outputs=[dict(resource=item(edge['target']), count=edge['grant']['count'])],
            grant=edge['grant'], branch=edge['branch'], predicates_ref=edge['rule_id']))
    wallet_edges = []
    dynamic = []
    for rule_id, row in sorted(compiled_gifts.items()):
        rule = rules[rule_id]
        if rule['status'] == 'blocked_by_runtime_preflight':
            continue
        for grant, path, branch in gift_wallets(row):
            wallet_edges.append(dict(id=f'wallet:{rule_id}:{len(wallet_edges)}',
                provider=rule['provider'], rule_id=rule_id, status='parsed_conditional_hyperedge',
                inputs=[dict(resource=item(rule['source']), count=1)],
                outputs=[dict(resource=wallet(grant['currency']), count=grant['count'])],
                field=path, branch=branch, predicates_ref=rule_id))
        for field in ('league_victory_chapters', 'charm_unlock', 'villa_furniture', 'family_gold_weekly'):
            if field in row:
                dynamic.append(dict(rule_id=rule_id, field=field,
                    status='state_dependent_wallet_or_state_effect_not_expanded'))
    consumers = consumer_edges + wallet_edges
    market_edges = consumers + market['market_hyperedges']
    without_fitting_edges = market_edges + cook['hyperedges']
    with_fitting_edges = without_fitting_edges + fitting['hyperedges']
    all_edges = with_fitting_edges + npc['hyperedges']
    scopes = {}
    needed_physical = set()
    for name, rows in roots.items():
        seeds = roots_with_lots(rows)
        before = dependency_closure(seeds, consumers)
        with_market = dependency_closure(seeds, market_edges)
        without_fitting = dependency_closure(seeds, without_fitting_edges)
        with_fitting = dependency_closure(seeds, with_fitting_edges)
        after = dependency_closure(seeds, all_edges)
        active = set(after['activated_hyperedge_ids'])
        old_active = set(before['activated_hyperedge_ids'])
        market_active = set(with_market['activated_hyperedge_ids'])
        activated_market = [edge for edge in market['market_hyperedges'] if edge['id'] in active]
        fitting_active = set(with_fitting['activated_hyperedge_ids'])
        activated_fitting = [edge for edge in fitting['hyperedges'] if edge['id'] in fitting_active]
        activated_npc = [edge for edge in npc['hyperedges'] if edge['id'] in active]
        without_fitting_active = set(without_fitting['activated_hyperedge_ids'])
        activated_cook = [edge for edge in cook['hyperedges'] if edge['id'] in without_fitting_active]
        newly_physical = [edge for edge in consumer_edges if edge['id'] in active - old_active]
        after['rejected_shelf_dependency_status'] = []
        for shelf in market['rejected_shelves']:
            inputs = [dict(resource=cost['candidate_resources'][0], count=cost['count'])
                      for cost in shelf['raw_cost_dependencies'] if cost['resolution'] == 'single_resource']
            after['rejected_shelf_dependency_status'].append(dict(hyperedge=shelf['id'],
                runtime_rejection=shelf['reason'], cost_slot_evidence=[dict(
                    resource=dep['resource'], required=dep['count'],
                    witnessed_single_lot=after['resource_lots'].get(dep['resource'], {}).get('count', 0))
                    for dep in inputs],
                unresolved_cost_slots=[cost['cost_slot'] for cost in shelf['raw_cost_dependencies']
                                       if cost['resolution'] != 'single_resource'],
                dependency_interpretation='raw_cost_slot_evidence_only; runtime_rejected; no_AND_OR_activation_assumed'))
        projection = [dict(id=f'projection:{edge["id"]}:{i}:{j}', source=dep['resource'],
                           target=output['resource'], hyperedge=edge['id'])
                      for edge in all_edges if edge['id'] in active
                      for i, dep in enumerate(edge['inputs']) for j, output in enumerate(edge['outputs'])]
        adjacency = defaultdict(list)
        for edge in projection:
            adjacency[edge['source']].append(edge)
        after['dependency_projection_cycles'] = cycle_finder(set(after['resource_lots']), adjacency, projection)
        after['projection_cycles_interpretation'] = '仅是已激活超边依赖投影SCC，不代表满足消耗量/角色状态的可执行循环。'
        after['frontier_item_terminals'] = sorted(int(resource[5:]) for resource in after['resource_lots']
            if resource.startswith('item:') and not adjacency[resource])
        needed_physical.update(edge['physical_edge_id'] for edge in consumer_edges if edge['id'] in active)
        cook_additions = sorted(set(without_fitting['reached_items']) - set(with_market['reached_items']))
        cook_summary = dict(modeled_box_count=1, hyperedges_activated=len(activated_cook),
            source_box_templates=sorted({cook['rules'][edge['rule_id']]['source'] for edge in activated_cook}),
            output_template_count=len({out['resource'] for edge in activated_cook for out in edge['outputs']}),
            pending_count=len(without_fitting['cook_box_pending']),
            new_items_vs_market_only_count=len(cook_additions), new_items_vs_market_only=cook_additions,
            comparison_scope='market_plus_cook_without_fitting_vs_market_only',
            additional_market_hyperedges_activated=sum(edge['id'] in without_fitting_active - market_active
                for edge in market['market_hyperedges']),
            new_quantity_witness_resource_count=sum(row['count'] > with_market['resource_lots'].get(resource, {}).get('count', 0)
                for resource, row in without_fitting['resource_lots'].items()),
            additional_consumer_hyperedges_activated=sum(edge['id'] in without_fitting_active - market_active for edge in consumers))
        fitting_additions = sorted(set(with_fitting['reached_items']) - set(without_fitting['reached_items']))
        fitting_summary = dict(without_fitting_item_count=without_fitting['reached_item_count'],
            with_fitting_item_count=with_fitting['reached_item_count'],
            comparison_scope='same_current_inputs_before_npc_shops',
            net_new_template_count=len(fitting_additions), net_new_templates=fitting_additions,
            hyperedges_activated=len(activated_fitting), pending_count=len(with_fitting['fitting_pending']),
            final_joint_hyperedges_activated=sum(edge['id'] in active for edge in fitting['hyperedges']),
            draw_edges_activated=sum(edge['subtype'] == 'single_paid_draw' for edge in activated_fitting),
            exchange_edges_activated=sum(edge['subtype'] == 'item_exchange' for edge in activated_fitting),
            output_template_count=len({out['resource'] for edge in activated_fitting for out in edge['outputs']}),
            additional_other_hyperedges_activated=len(fitting_active - without_fitting_active - {edge['id'] for edge in activated_fitting}),
            additional_market_hyperedges_activated=sum(edge['id'] in fitting_active - without_fitting_active for edge in market['market_hyperedges']))
        npc_additions = sorted(set(after['reached_items']) - set(with_fitting['reached_items']))
        npc_outputs = {int(output['resource'][5:]) for edge in activated_npc for output in edge['outputs']}
        npc_summary = dict(without_npc_shops_item_count=with_fitting['reached_item_count'],
            with_npc_shops_item_count=after['reached_item_count'],
            comparison_scope='same_current_inputs_joint_closure_with_npc_vs_without_npc',
            net_new_template_count=len(npc_additions), net_new_templates=npc_additions,
            direct_new_template_count=len(set(npc_additions) & npc_outputs),
            recursive_new_template_count=len(set(npc_additions) - npc_outputs),
            hyperedges_activated=len(activated_npc), pending_count=len(after['npc_shop_pending']),
            output_template_count=len(npc_outputs),
            additional_other_hyperedges_activated=len(active - fitting_active - {edge['id'] for edge in activated_npc}),
            additional_market_hyperedges_activated=sum(edge['id'] in active - fitting_active for edge in market['market_hyperedges']))
        after['summary'] = dict(no_market_same_dependency_model_item_count=before['reached_item_count'],
            with_market_dependency_model_item_count=with_market['reached_item_count'],
            with_market_and_cook_boxes_dependency_model_item_count=without_fitting['reached_item_count'],
            with_fitting_lottery_dependency_model_item_count=with_fitting['reached_item_count'],
            with_npc_shops_dependency_model_item_count=after['reached_item_count'],
            market_only_additional_item_count=len(set(with_market['reached_items']) - set(before['reached_items'])),
            cook_boxes=cook_summary,
            fitting_lottery=fitting_summary,
            npc_shops=npc_summary,
            additional_item_count=len(set(after['reached_items']) - set(before['reached_items'])),
            additional_items=sorted(set(after['reached_items']) - set(before['reached_items'])),
            new_items_vs_original_conditional_graph=sorted(set(after['reached_items']) - set(baseline_scopes[name]['reachable_items'])),
            original_conditional_graph_item_count=baseline_scopes[name]['conditional_reachable_item_count'],
            original_graph_items_missing_under_quantity_dependencies=sorted(set(baseline_scopes[name]['reachable_items']) - set(after['reached_items'])),
            original_graph_comparison='旧图不校验key_box钥匙依赖；不能直接在旧3178/3674上累加本次增量。',
            market_hyperedges_activated=len(activated_market),
            market_output_template_count=len({edge['output']['resource'] for edge in activated_market}),
            market_pending_count=len(after['market_pending']),
            market_pending_with_missing_dependencies=sum(bool(p['unmet_dependencies']) for p in after['market_pending']),
            rejected_shelf_count=len(after['rejected_shelf_dependency_status']),
            market_edges_with_role_conditions=sum(any(p['kind'] in ('role_state_expression',
                'role_level_at_least', 'gongli_achievement', 'wardrobe_achievement', 'none_owned_forever')
                for p in edge['predicates']) for edge in activated_market),
            market_edges_with_limit_conditions=sum(any(p['kind'] == 'purchase_counter_below_limit'
                for p in edge['predicates']) for edge in activated_market),
            newly_expanded_consumer_item_edge_count=len(newly_physical),
            newly_expanded_consumer_item_edge_ids=[edge['physical_edge_id'] for edge in newly_physical],
            wallet_hyperedges_activated=sum(edge['id'] in active for edge in wallet_edges),
            frontier_item_terminal_count=len(after['frontier_item_terminals']),
            dependency_projection_cycle_count=len(after['dependency_projection_cycles']),
            activated_market_edges_with_pending_state_predicates=sum(bool(edge['predicates']) for edge in activated_market))
        scopes[name] = after
    return dict(schema='tianya-mall-market-conditional-hypergraph-v1',
        interpretation=dict(complete_reachability=False, coverage_denominator_eligible=False,
            result_kind='resource_gated_conditional_single_lot_closure',
            current_quote_verified=False, initial_wallets_assumed=False,
            quantity_model='每资源仅取一份根商品包或一次已建模发货的最大单批数量；不求和、不把同币货架无成本广播。',
            activation='全部输入的单批数量均达到该边成本且处理器支持才展开；角色/分支/库存/时效/限购谓词随见证保留，未断言满足。',
            path_feasibility='各依赖具有独立条件见证；未求解同一角色上的分支兼容、共用材料、累计支出及全局可执行计划；不等价于实际持有量或可执行购买。',
            witness_events='每次改进仅引用更早的见证，禁止无根循环自启动；同一资源的候选发货数量不累加。',
            baseline='主报告旧scopes保留gift/key_box条件图；本子图对全量未裁剪规则独立重算，key_box钥匙数量也作为AND依赖。',
            cook_box_scope='当前scopes是market/gift/key_box/CookBoxes共同固定点；CookBoxes只实例化box_count=1，保留选择组合、源持有断言、绑定和共享配额。',
            fitting_lottery_scope='当前scopes还包含单次付费SSR抽取和FittingShop；各阶段同源重算并单列净增量，不将票券数量当作抽数或保底历史。',
            npc_shop_scope='最终scopes含214普通NPC买入货架；逐边校验钱包/实物成本和静态NPC功能绑定，场景/距离/地形层等仍为条件，不假设初始钱包或任意NPC可达。',
            wallet_scope='展开已编译固定钱包、pity/generic/cached钱包分支；不展开拆家具退款、魅力解锁返还、重复神兵转魂等状态产物。',
            rejection='多成本与备选材料被生产处理器拒绝，不把未接通配置补成可执行规则。',
            role_saves_loaded=False, purchase_or_consume_requests_executed=False),
        evaluated_at_timestamp=now, catalog_counts={key: market[key] for key in ('shops','shelves','quote_supported','quote_rejected')},
        evidence=market['evidence'], market_hyperedges=market['market_hyperedges'],
        rejected_shelves=market['rejected_shelves'], consumer_hyperedges=consumer_edges,
        cook_box_hyperedges=cook['hyperedges'], cook_box_rules=cook['rules'],
        identity_cook_boxes_extension=dict(report='static/mall/identity_cook_boxes_subgraph_20261126.json',
            summary=cook['summary'], remaining_gaps=cook['remaining_gaps']),
        fitting_lottery_hyperedges=fitting['hyperedges'], fitting_lottery_rules=fitting['rules'],
        fitting_lottery_extension=dict(report='static/mall/fitting_lottery_subgraph_20261126.json',
            summary=fitting['summary'], remaining_gaps=fitting['remaining_gaps']),
        npc_shop_hyperedges=npc['hyperedges'], npc_shop_rules=npc['rules'],
        npc_shops_extension=dict(report='static/mall/npc_shop_subgraph_20261126.json',
            summary=npc['summary'], remaining_gaps=npc['remaining_gaps']),
        gift_wallet_hyperedges=wallet_edges, dynamic_wallet_gaps=dynamic,
        scopes=scopes,
        consumer_physical_edges=[edge for edge in physical_edges if edge['id'] in needed_physical],
        consumer_rules=rules)


def verify(document):
    consumers = document['consumer_hyperedges'] + document['gift_wallet_hyperedges']
    market_edges = consumers + document['market_hyperedges']
    without_fitting_edges = market_edges + document['cook_box_hyperedges']
    with_fitting_edges = without_fitting_edges + document['fitting_lottery_hyperedges']
    edges = with_fitting_edges + document['npc_shop_hyperedges']
    by_id = {edge['id']: edge for edge in edges}
    assert len(by_id) == len(edges)
    for row in document['market_hyperedges'] + document['rejected_shelves']:
        raw = json.dumps(row['raw_row'], ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf8')
        assert hashlib.sha256(raw).hexdigest() == row['source_row_sha256']
    assert all(edge['predicates_ref'] in document['consumer_rules'] for edge in
               document['consumer_hyperedges'] + document['gift_wallet_hyperedges'])
    assert all(edge['predicates_ref'] in document['cook_box_rules'] for edge in document['cook_box_hyperedges'])
    assert all(edge['predicates_ref'] in document['fitting_lottery_rules'] for edge in document['fitting_lottery_hyperedges'])
    assert all(edge['predicates_ref'] in document['npc_shop_rules'] for edge in document['npc_shop_hyperedges'])
    for edge in document['market_hyperedges']:
        assert len(edge['inputs']) == 1
        assert edge['inputs'][0]['count'] == edge['offer']['unit_price']
        assert edge['outputs'][0]['count'] == edge['offer']['pack_count']
        assert edge['outputs'][0]['flags'] == edge['offer']['flags']
    for scope in document['scopes'].values():
        roots = {event['resource']: event['root'] for event in scope['witness_events'] if 'root' in event}
        recomputed = dependency_closure(roots, edges)
        for field in ('root_template_count', 'reached_items', 'resource_lots', 'witness_events',
                      'activated_hyperedge_ids', 'market_pending', 'cook_box_pending', 'fitting_pending', 'npc_shop_pending'):
            assert scope[field] == recomputed[field], field
        market_only = dependency_closure(roots, market_edges)
        no_market = dependency_closure(roots, consumers)
        without_fitting = dependency_closure(roots, without_fitting_edges)
        with_fitting = dependency_closure(roots, with_fitting_edges)
        assert scope['summary']['with_market_dependency_model_item_count'] == market_only['reached_item_count']
        assert scope['summary']['no_market_same_dependency_model_item_count'] == no_market['reached_item_count']
        assert scope['summary']['with_market_and_cook_boxes_dependency_model_item_count'] == without_fitting['reached_item_count']
        assert scope['summary']['with_fitting_lottery_dependency_model_item_count'] == with_fitting['reached_item_count']
        assert scope['summary']['with_npc_shops_dependency_model_item_count'] == scope['reached_item_count']
        assert scope['summary']['cook_boxes']['new_items_vs_market_only'] == sorted(
            set(without_fitting['reached_items']) - set(market_only['reached_items']))
        assert scope['summary']['fitting_lottery']['net_new_templates'] == sorted(
            set(with_fitting['reached_items']) - set(without_fitting['reached_items']))
        assert scope['summary']['npc_shops']['net_new_templates'] == sorted(
            set(scope['reached_items']) - set(with_fitting['reached_items']))
        events = {}
        for event in scope['witness_events']:
            assert event['id'] not in events
            if 'hyperedge' in event:
                edge = by_id[event['hyperedge']]
                assert edge['status'] == 'parsed_conditional_hyperedge'
                assert [(d['resource'], d['required']) for d in event['dependencies']] == [(d['resource'], d['count']) for d in edge['inputs']]
                for dep in event['dependencies']:
                    proof = events[dep['witness']]
                    assert proof['resource'] == dep['resource'] and proof['count'] >= dep['required']
                assert any(out['resource'] == event['resource'] and out['count'] == event['count'] for out in edge['outputs'])
            events[event['id']] = event
        for ident in scope['activated_hyperedge_ids']:
            edge = by_id[ident]
            assert edge['status'] == 'parsed_conditional_hyperedge'
            assert all(scope['resource_lots'][dep['resource']]['count'] >= dep['count'] for dep in edge['inputs'])
        for row in document['rejected_shelves']:
            assert row['id'] not in scope['activated_hyperedge_ids']
    assert document['interpretation']['current_quote_verified'] == document['audit']['current_quote_verified']
    document['verification'] = dict(fixed_point_recomputed=True,
        all_input_quantities_checked=True, witness_dependency_order_checked=True,
        runtime_rejected_shelves_never_activated=True, rule_references_resolved=True,
        market_only_and_joint_fixed_points_recomputed=True, cook_box_input_quantities_checked=True,
        fitting_lottery_increment_recomputed=True, known_time_window_predicates_checked=True,
        npc_shop_increment_recomputed=True, npc_shop_cost_dependencies_checked=True,
        compiled_shelf_row_hashes_checked=document['catalog_counts']['shelves'],
        original_offer_cost_count_binding_checked=True, role_feasibility_asserted=False)
