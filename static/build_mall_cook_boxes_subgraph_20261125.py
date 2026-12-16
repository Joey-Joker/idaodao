"""只读展开CookBoxes已接通的必得选择；只建box_count=1的数量下界。"""
from itertools import combinations
import hashlib
import json


def build(core, now, location, encoded):
    import native_identity_cook_boxes as native
    import identity_cooking as cooking
    import identity_cooking_protocol as wire
    from identity_vitality_items import period_keys
    from native_mall_catalog import MallCatalog
    from native_item_lifetime import initial_fields

    resources = native.resources()
    catalog = cooking.catalog().data['boxes']
    policies = MallCatalog().policies
    feature_path = core / 'offline_identity_rules.json'
    feature = json.loads(feature_path.read_bytes()) if feature_path.exists() else None
    route_enabled = bool(feature and feature.get('version') == 1 and feature.get('enabled') is True
                         and feature.get('policy') == 'offline-original-cost-identity-v1')
    rules, edges = {}, []
    for key, raw in sorted(resources['items'].items()):
        cfg = catalog[key]
        assert raw['native_verified'] is True
        assert hashlib.sha256(bytes.fromhex(raw['raw'])).hexdigest() == raw['raw_sha256']
        allowed = [int(value) for value in cfg['iItemsID'].split(';')]
        amounts = [int(value) for value in cfg['iItemsNum'].split(';')]
        assert len(allowed) == len(amounts) == len(set(allowed))
        assert raw['use_num'] in (-1, 1)
        select, bind = int(cfg['iSelectType']), int(cfg['iBindType'])
        assert bind in (1, 2, 3)
        drops = [int(value) for value in cfg.get('iDrops', '').split(';') if value]
        assert all(value in (5400, 5401, 5402) and value in resources['extra_drop_headers']['missing']
                   for value in drops)
        unresolved = []
        if (raw['martial_art_demand'] != [-1] or raw['job_demand'] or sorted(raw['sex_demand']) != [1, 2, 3]
                or any(raw[field] for field in ('use_condition', 'preprocess_type', 'skill_effect',
                    'other_effect', 'other_batch_effect', 'other_client_effect'))):
            unresolved.append('production_quote_rejects_additional_conditions_or_effects')
        rule_id = 'cook_box:' + key
        predicates = [dict(kind='identity_feature_enabled', satisfied_at_build=route_enabled,
                          configuration='offline_identity_rules.json', version=1,
                          policy='offline-original-cost-identity-v1'),
            dict(kind='living_loaded_player', scene_ready=True, power_0_0_greater_than=0),
            dict(kind='request_owner', expression='request.actor == mall.actor'),
            dict(kind='role_level_range', minimum=raw['level_min'], maximum=raw['level_max'],
                 maximum_zero_means_unbounded=True),
            dict(kind='source_instance', container=2, type='NormalItem',
                 slot='command.box_pos', template_id=int(key), minimum_owned_count=1,
                 atomic_fields=['container', 'slot', 'uid', 'template_id', 'expected_amount', 'expected_flags']),
            dict(kind='command_selection', exact_distinct_count=select, allowed_items=allowed,
                 count_field='box_count', minimum=1, maximum=int(cfg['iBatchUseNumLimit']),
                 modeled_box_count=1, selection_order='permutations_equivalent_for_grants'),
            dict(kind='shared_item_limit_clock', expression='now_ms >= vitality_items.last_ms'),
            dict(kind='atomic_identity_delivery', details='fresh_identity, receipt_capacity, bag_space, offer_policy, output_lifetime, save_commit')]
        limit = None
        if raw['count_limit_id']:
            limit = resources['limits'][str(raw['count_limit_id'])]
            assert limit['native_verified'] is True
            predicates.append(dict(kind='shared_item_use_quota', id=raw['count_limit_id'],
                source_limit=limit, evaluated_period_keys=period_keys(now, limit),
                expression='same-period count + command.box_count <= nonnegative cap',
                shares_with=['identity_vitality_items', 'key_boxes'], remaining='unknown_no_role_loaded'))
        if raw['use_num'] == -1:
            predicates.append(dict(kind='permanent_source_assertion', supports_item_assertions=True,
                                   consumed_count=0, cloned_or_reissued=False))
        rules[rule_id] = dict(source=int(key), provider='identity_cook_boxes', raw_item=raw,
            raw_item_sha256=raw['raw_sha256'], compiled_box=cfg,
            compiled_box_sha256=hashlib.sha256(encoded(cfg)).hexdigest(),
            predicates=predicates, unresolved_constraints=unresolved,
            binding=dict(iBindType=bind, mode={1:'force_bound', 2:'force_unbound', 3:'source_bound_bit'}[bind]),
            source_consumption=dict(use_num=raw['use_num'], consume_per_box_count=int(raw['use_num'] == 1),
                nonconsuming_source_is_required=True, returned_source_is_output=False),
            quantity_formula='each_selected_iItemsNum * command.box_count', modeled_box_count=1,
            raw_generic_batch_use_num_max=raw['batch_use_num_max'],
            effective_batch_max=int(cfg['iBatchUseNumLimit']),
            batch_authority='CookBoxes._quote uses cooking_catalog iBatchUseNumLimit',
            extra_drop_ids=drops, original_extra_drop_restored=False, source_limit=limit)
        for selected in combinations(allowed, select):
            outputs, issues = [], []
            candidates = (1,) if bind == 1 else (0,) if bind == 2 else (0, 1)
            valid_flags = [flag for flag in candidates if all(tid in policies and
                flag in policies[tid].allowed_flags for tid in selected)]
            if not valid_flags:
                issues.append('identity_transaction_output_binding_policy_rejected')
            for tid in selected:
                amount = amounts[allowed.index(tid)]
                if not 1 <= amount <= 65535:
                    issues.append('identity_transaction_output_amount_rejected')
                try:
                    initial_fields(tid, now)
                except ValueError as error:
                    issues.append(str(error))
                outputs.append(dict(resource='item:' + str(tid), count=amount,
                    flags=valid_flags[0] if len(valid_flags) == 1 else None,
                    binding=dict(mode=rules[rule_id]['binding']['mode'], allowed_result_flags=valid_flags,
                                 expression='int(bool(source.flags & 1))' if bind == 3 else str(1 if bind == 1 else 0))))
            command = dict(box_id=int(key), box_pos=0, box_count=1, select_items=list(selected))
            assert wire.parse_open_box_request(wire.open_box_request(**command)) == command
            edges.append(dict(id=rule_id + ':' + '-'.join(map(str, selected)), provider='identity_cook_boxes',
                rule_id=rule_id, status='runtime_output_preflight_rejected' if issues else
                    'no_reachable_identity_route' if not route_enabled else
                    'unresolved_constraints' if unresolved else 'parsed_conditional_hyperedge',
                inputs=[dict(resource='item:' + key, count=1, consume=int(raw['use_num'] == 1),
                             requirement='owned_normal_item_instance_at_selected_bag_slot')],
                outputs=outputs, predicates_ref=rule_id,
                command=dict(box_id=int(key), box_pos='source.position', box_count=1, select_items=list(selected)),
                unresolved_constraints=unresolved, output_preflight_issues=issues,
                quantity_basis='one_command_box_count_1; no_repeat_or_batch_accumulation'))
    return dict(schema='tianya-mall-identity-cook-boxes-conditional-subgraph-v1',
        interpretation=dict(complete_reachability=False, coverage_denominator_eligible=False,
            current_quote_verified=False, result_kind='single_opening_selected_rewards_lower_bound',
            role_saves_loaded=False, purchase_or_consume_requests_executed=False,
            selection='每条超边是一组合法select_items；三选三同时产出该三项，不把五项当作一次全给。',
            permanent='永久箱是至少持有一个实例的输入断言，消耗0；不返还或复制源箱。',
            quantity='只实例化box_count=1；保留批量公式与上限，未据批量/重复开箱放大材料见证。',
            conditions='等级、存活场景、原子源实例、继承绑定及共享周配额均保留；未加载角色验证。',
            extra_drop='按生产已批准selected-only策略省略缺失5400/5401/5402；不声称恢复原版随机附加奖励。'),
        evidence=[location('native_identity_cook_boxes.py', 'def resources('),
                  location('native_identity_cook_boxes.py', '    def _quote('),
                  location('native_identity_cook_boxes.py', '    def handle_request('),
                  location('native_identity.py', '        self.cook_boxes=CookBoxes('),
                  location('native_identity.py', '    def _ready('),
                  location('native_identity.py', '        for adapter in('),
                  location('native_identity.py', 'def enabled('),
                  location('career_session.py', '            self.identity=Identity('),
                  location('career_session.py', '                result=self.identity.handle_request('),
                  location('identity_cooking_protocol.py', 'OPEN_BOX_REQ='),
                  location('identity_transaction.py', '    supports_item_assertions=True'),
                  location('identity_transaction.py', '        assertions=plan.get('),
                  location('identity_transaction.py', '        grants=plan.get(')],
        protocol=dict(request_mid=wire.OPEN_BOX_REQ, response_mid=wire.OPEN_BOX_RSP,
            shared_counter_request=native.COUNT_REQ, shared_counter_sync=native.COUNT_SYNC),
        resource_sources=resources['sources'], policy=resources['policy'],
        identity_route=dict(enabled_at_build=route_enabled, configuration=feature,
            chain=['CareerSession.handle_request', 'Identity.handle_request', 'CookBoxes.handle_request']),
        rules=rules, hyperedges=edges,
        remaining_gaps=[dict(kind='missing_original_extra_drop_headers', ids=resources['extra_drop_headers']['missing']),
            dict(kind='batch_counts_not_instantiated', range='2..iBatchUseNumLimit',
                 consequence='可能低估后续市场数量依赖，不能作为CookBoxes全量数量闭包'),
            dict(kind='role_state_and_binding_compatibility_not_solved', details='quota, source_instance, selection branches, shared budgets')],
        summary=dict(box_rule_count=len(rules), conditional_hyperedge_count=len(edges),
            parsed_hyperedge_count=sum(edge['status'] == 'parsed_conditional_hyperedge' for edge in edges),
            physical_output_projection_count=sum(len(edge['outputs']) for edge in edges),
            output_template_count=len({out['resource'] for edge in edges for out in edge['outputs']})))


def verify(document):
    edges, rules = document['hyperedges'], document['rules']
    assert set(rules) == {'cook_box:' + str(tid) for tid in (2220157, 2220158, 2220400, 2220488)}
    assert len(edges) == len({edge['id'] for edge in edges}) == 169
    for rule_id, rule in rules.items():
        cfg = rule['compiled_box']
        payload = json.dumps(cfg, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf8')
        assert hashlib.sha256(payload).hexdigest() == rule['compiled_box_sha256']
        raw = rule['raw_item']
        assert hashlib.sha256(bytes.fromhex(raw['raw'])).hexdigest() == rule['raw_item_sha256']
        allowed = [int(v) for v in cfg['iItemsID'].split(';')]
        amounts = [int(v) for v in cfg['iItemsNum'].split(';')]
        selected_sets = set()
        for edge in (row for row in edges if row['rule_id'] == rule_id):
            selected = tuple(edge['command']['select_items'])
            selected_sets.add(selected)
            assert len(selected) == len(set(selected)) == int(cfg['iSelectType'])
            assert edge['command']['box_count'] == 1
            assert edge['inputs'][0]['resource'] == 'item:' + str(rule['source'])
            assert edge['inputs'][0]['count'] == 1
            assert edge['inputs'][0]['consume'] == int(raw['use_num'] == 1)
            assert [(out['resource'], out['count']) for out in edge['outputs']] == [
                ('item:' + str(tid), amounts[allowed.index(tid)]) for tid in selected]
            assert all(out['resource'] != edge['inputs'][0]['resource'] for out in edge['outputs'])
            if rule['source'] == 2220488:
                assert all(out['flags'] == 1 for out in edge['outputs'])
            else:
                assert all(out['binding']['mode'] == 'source_bound_bit' for out in edge['outputs'])
        assert selected_sets == set(combinations(allowed, int(cfg['iSelectType'])))
    document['verification'] = dict(all_source_raw_row_hashes_checked=True,
        compiled_box_hashes_checked=True, exact_selection_bundles_checked=True,
        permanent_source_required_not_reissued=True, count_and_binding_checked=True,
        protocol_command_roundtrips_checked=True, role_feasibility_asserted=False)
