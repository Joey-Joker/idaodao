"""按当前SSR处理器展开单次付费抽取及神池兑换；不调用draw/grant/commit。"""
from dataclasses import asdict
from datetime import datetime
from types import SimpleNamespace
import hashlib
import json
import re


def build(core, now, location, encoded):
    import native_fitting_lottery as native
    import fitting_lottery_shop as shops
    from mall_period_policy import LOCAL_TIME
    from native_mall_catalog import MallCatalog
    from native_item_lifetime import initial_fields
    from native_purchase_store import PurchaseStore, Offer, PurchaseError

    seasonal = json.loads(native.CATALOG.read_bytes())
    weekly = native.market_draw_catalog()
    shop_catalog = json.loads(shops.PATH.read_bytes())
    store = object.__new__(PurchaseStore)
    store.policies = MallCatalog().policies
    store.wall_clock = lambda: now
    shop = shops.FittingShop(SimpleNamespace(store=store), 'graph_read_only',
                             lambda *args, **kwargs: None, seasonal, catalog=shop_catalog)
    stamp = datetime.fromtimestamp(now, LOCAL_TIME).strftime('%Y-%m-%d %H:%M:%S')
    rules, edges, rejected = {}, [], []

    def preflight(tid, amount, flags):
        try:
            store._offer(Offer('graph.fitting', tid, amount, 'points', 0, flags))
            initial_fields(tid, now)
        except (PurchaseError, ValueError) as error:
            return str(error)
        return None

    activities = [('seasonal', seasonal, aid) for season in native.SEASONS for aid in season]
    activities += [('weekly', weekly, aid) for aid in sorted(native.WEEKLY_DRAW_WEIGHTS)]
    for family, catalog, aid in activities:
        activity = catalog['lucky_draw' if family == 'seasonal' else 'activities'][str(aid)]
        cfg = catalog['configs'][str(activity['nOneSSRId'])]
        rule_id = f'fitting:draw:{aid}'
        assert cfg['nOutputNum'] == 1
        pool = cfg['nOutputGroupArray']
        assert len(pool) == len(set(pool)) and pool
        issues = []
        if cfg['eLimitType'] not in ((2,) if family == 'weekly' else (0, 1)) or any(
                cfg[field] for field in ('nBonusReward', 'nFreeNum', 'nWeekDiscount')):
            issues.append('runtime_rejects_unrestored_config_fields')
        if any(catalog['groups'][str(gid)][field] for gid in pool
               for field in ('eOutputType', 'nCondition', 'bNoPutBack', 'iLimitNum')):
            issues.append('runtime_rejects_pool_group_conditions')
        weights = native.WEEKLY_DRAW_WEIGHTS.get(aid)
        if weights is not None:
            assert len(weights) == len(pool) and all(weight >= 0 for weight in weights) and sum(weights) > 0
        predicates = [dict(kind='request_owner_and_route', request_mid=0x68b2,
                           chain=['CareerSession', 'FittingLottery.handle_request', 'FittingLottery.draw']),
            dict(kind='single_draw_command', lucky_id=aid, ssr_id=activity['nOneSSRId'], draw_num=0,
                 resolved_draws=1, cost_template=cfg['nItemId'], cost_count=cfg['nItemNum']),
            dict(kind='draw_counter_and_pity_state', pool_id=cfg['nPoolId'],
                 fixed_count_groups=list(zip(cfg['nCountGuaranteeArray'], cfg['nCountGroupArray'])),
                 guarantee_thresholds=list(zip(cfg['nGuaranteeArray'], cfg['eQualityArray'])),
                 extra_group=cfg['iExtraGroupId'], extra_threshold=cfg['iExtraGroupGuaNum'],
                 prior_state='unknown_no_role_loaded; no_counter_inferred_from_tickets'),
            dict(kind='authoritative_inventory_and_save', details='normal_subtype0_unexpired_materials, receipt_limits, current_save, bag_space, atomic_commit')]
        known = []
        if family == 'weekly':
            begin, end = (activity[field].replace(',', ' ') for field in ('sStartTime', 'sEndTime'))
            known = [dict(kind='time_window', begin=begin, end=end, timezone='UTC+08:00',
                          evaluated_local_time=stamp, satisfied_at_build=begin <= stamp <= end)]
            predicates += [dict(kind='role_level_at_least', level=activity['nLevelLimit']),
                dict(kind='shared_weekly_draw_quota', pool_id=cfg['nPoolId'], cap=cfg['nLimitNum'],
                     expression='sum(current_week.config_counts) + 1 <= cap', remaining='unknown')]
        elif cfg['eLimitType'] == 1:
            predicates.append(dict(kind='daily_draw_quota', pool_id=cfg['nPoolId'], cap=cfg['nLimitNum'],
                                   expression='current_day.daily + 1 <= cap', remaining='unknown'))
        lingshi = 'point' if aid in native.POINT_LINGSHI_ACTIVITIES else 'bound' if aid in native.BOUND_LINGSHI_ACTIVITIES else None
        if lingshi:
            predicates.append(dict(kind='lingshi_reward_extension', mode=lingshi,
                capability='CareerSession supplies cultivation.lingshi_item_power',
                equipment_rule='unidentified_reward' if lingshi == 'point' else 'identified_draw_reward',
                profile_and_affix_state='unknown_no_role_loaded'))
        source = dict(activity=activity, config=cfg)
        rules[rule_id] = dict(provider='fitting_lottery', subtype='single_paid_draw', family=family,
            source=source, source_row_sha256=hashlib.sha256(encoded(source)).hexdigest(),
            predicates=predicates + known, runtime_issues=issues,
            algorithm=dict(policy=native.POLICY if weights is None else 'current_WEEKLY_DRAW_WEIGHTS',
                weights=list(weights) if weights is not None else 'equal_over_runtime_candidates; raw_nWeight_is_not_used',
                raw_activity_time_level_enforced=family == 'weekly',
                source_runtime_enabled_metadata=weekly['runtime_enabled'] if family == 'weekly' else None,
                enablement_authority='current_native_handler_and_WEEKLY_DRAW_WEIGHTS; capture_runtime_enabled_is_not_a_guard'))
        candidates = set(pool) | set(cfg['nCountGroupArray'])
        if cfg['iExtraGroupId'] and cfg['iExtraGroupGuaNum']:
            candidates.add(cfg['iExtraGroupId'])
        for gid in sorted(candidates):
            group = catalog['groups'][str(gid)]
            reward = catalog['rewards'][str(group['nRewardId'])]
            paths = []
            if gid in pool and (weights is None or weights[pool.index(gid)] > 0):
                paths.append('ordinary_candidate_subject_to_due_pity_quality_filter')
            if gid in cfg['nCountGroupArray']:
                paths.append('fixed_pool_count_guarantee')
            if gid == cfg['iExtraGroupId'] and cfg['iExtraGroupGuaNum']:
                paths.append('extra_counter_due_and_main_choice_differs')
            grant_issue = None
            if reward['nConditionArray'] != [0] or reward['eRewardTypeArray'] != [0]:
                grant_issue = 'runtime_reward_type_rejected'
            tid, amount, flags = (reward[field][0] for field in ('nRewardParam1Array', 'nRewardParam2Array', 'nRewardParam3Array'))
            if flags not in (0, 1):
                grant_issue = grant_issue or 'runtime_reward_binding_rejected'
            grant_issue = grant_issue or preflight(tid, amount, flags)
            edge_source = dict(group=group, reward=reward)
            edges.append(dict(id=f'{rule_id}:group:{gid}', provider='fitting_lottery', subtype='single_paid_draw',
                rule_id=rule_id, predicates_ref=rule_id, predicates=known,
                status='runtime_output_preflight_rejected' if grant_issue else 'runtime_rule_rejected' if issues
                    else 'no_supported_selection_path' if not paths else 'parsed_conditional_hyperedge',
                reason=grant_issue, selection_paths=paths, chosen_group_id=gid,
                inputs=[dict(resource='item:' + str(cfg['nItemId']), count=cfg['nItemNum'])],
                outputs=[dict(resource='item:' + str(tid), count=amount, flags=flags)],
                material_policy=dict(accepts_bound=True, accepts_unbound=True, subtype=0, unexpired=True),
                source=edge_source, source_row_sha256=hashlib.sha256(encoded(edge_source)).hexdigest(),
                quantity_basis='one_reward_occurrence_in_one_paid_draw; additional_forced_rewards_not_summed',
                bundle_semantics='projection_of_possible_grant; other_simultaneous_rewards_and_global_history_not_solved'))
    for key, row in sorted(shop_catalog['shelves'].items(), key=lambda pair: int(pair[0])):
        rule_id = 'fitting:shop:' + key
        source = row['source']
        routes = [int(shop_id) for shop_id, value in shop_catalog['shops'].items() if int(key) in value['shelf_ids']]
        predicates = [dict(kind='shop_opened', any_of=routes, target_rid=0),
            dict(kind='authoritative_inventory_and_save', details='dedup_receipt, material_subtype0_expiry, bag_space, current_save')]
        unresolved = []
        condition = source['buy_condition']
        if condition:
            match = re.fullmatch(r'if IsAchvComplete\((\d+)\) then return true else LuaSendNotice\("本期神池问影点券抽取(?:需)?达9800次"\) return false end', condition)
            if match is None or int(match[1]) not in shops.ACHIEVEMENTS:
                unresolved.append(dict(kind='unresolved_buy_condition', script=condition))
            else:
                activity_id = shops.ACHIEVEMENTS[int(match[1])]
                activity = seasonal['lucky_draw'][str(activity_id)]
                cfg = seasonal['configs'][str(activity['nOneSSRId'])]
                predicates.append(dict(kind='pool_count_at_least', pool_id=cfg['nPoolId'], count=9800,
                                       source_achievement=int(match[1]), current_count='unknown'))
        rules[rule_id] = dict(provider='fitting_lottery', subtype='item_exchange', source=row,
            source_row_sha256=hashlib.sha256(encoded(row)).hexdigest(), predicates=predicates,
            unresolved_constraints=unresolved,
            cost_authority='actual_FittingShop.quote_first_active_slot; no_invented_multi_cost_AND_OR')
        try:
            offer = shop.quote(int(key), now)
        except PurchaseError as error:
            rejected.append(dict(id=rule_id, rule_id=rule_id, reason=str(error), status='runtime_quote_rejected'))
            continue
        issue = preflight(offer.template_id, offer.pack_count, offer.flags)
        if offer.purchase_limit is not None:
            predicates.append(dict(kind='purchase_counter_below_limit', product_id=offer.product_id,
                limit=offer.purchase_limit, remaining='unknown', refresh_mode=source['refresh_mode'],
                refresh_parameter=source['refresh_parameter']))
        assert offer.currency.startswith('item.')
        edges.append(dict(id=rule_id, provider='fitting_lottery', subtype='item_exchange',
            rule_id=rule_id, predicates_ref=rule_id, offer=asdict(offer),
            status='runtime_output_preflight_rejected' if issue else 'no_shop_route' if not routes else
                'unresolved_constraints' if unresolved else 'parsed_conditional_hyperedge', reason=issue,
            inputs=[dict(resource='item:' + offer.currency[5:], count=offer.unit_price)],
            outputs=[dict(resource='item:' + str(offer.template_id), count=offer.pack_count, flags=offer.flags)],
            material_policy=dict(accepts_bound=True, accepts_unbound=True, subtype=0, unexpired=True),
            quantity_basis='one_exchange_unit; no_cost_or_limit_balance_assumed'))
    return dict(schema='tianya-mall-fitting-lottery-conditional-subgraph-v1',
        interpretation=dict(complete_reachability=False, coverage_denominator_eligible=False,
            purchase_or_consume_requests_executed=False, role_saves_loaded=False,
            scope='26活动单次付费抽取的奖励投影及真实FittingShop兑换；保留成本、时间、等级、计数、保底与绑定。',
            quantity='不累加重复抽取、不把票券数量换成已有抽数，不放大多次相同奖励为一次单批。',
            feasibility='随机分支、角色状态、保底历史及共用材料兼容未求解；不是可执行交易计划。'),
        rules=rules, hyperedges=edges, rejected_rules=rejected,
        declared_catalog_provenance=dict(seasonal=seasonal['sources'], seasonal_capture_sha256=seasonal['source_capture_sha256'],
            weekly=weekly['sources'], shop=shop_catalog['source'],
            provenance_scope='当前运行目录与行哈希已核对；捕获来源元数据原样保留，不声称重读历史大快照'),
        evidence=[location('native_fitting_lottery.py', '    def activity('),
                  location('native_fitting_lottery.py', '    def grant('),
                  location('native_fitting_lottery.py', '    def draw('),
                  location('native_fitting_lottery.py', '    def handle_request('),
                  location('fitting_lottery_shop.py', '    def quote('),
                  location('fitting_lottery_shop.py', '    def check_condition('),
                  location('fitting_lottery_shop.py', '    def handle_request('),
                  location('native_purchase_store.py', '    def _consume_exchange_items('),
                  location('native_lingshi_gold.py', 'def unidentified_reward('),
                  location('native_lingshi_gold.py', 'def identified_draw_reward('),
                  location('career_session.py', '            self.fitting_lottery=FittingLottery('),
                  location('career_session.py', '                result=self.fitting_lottery.handle_request(')],
        explicitly_rejected_activities=[dict(id=native.PAINT_ACTIVITY, reason='hair_paint_draw_pending'),
                                        dict(id=native.QIZHEN_ACTIVITY, reason=native.QIZHEN_DRAW_UNAVAILABLE)],
        remaining_gaps=[dict(kind='multi_draw_commands_not_instantiated', scope='ten/custom; accumulated budgets and per-command reward bundles'),
            dict(kind='milestone_weekly_claim_and_mail_not_expanded', scope='requires actual prior pool/week counters, claim receipts and time windows'),
            dict(kind='role_pity_profile_compatibility_not_solved', scope='level, shared quotas, counter histories, lingshi power and affix generation')],
        summary=dict(rule_count=len(rules), draw_activity_rule_count=len(activities),
            shop_rule_count=len(shop_catalog['shelves']), hyperedge_count=len(edges),
            parsed_hyperedge_count=sum(edge['status'] == 'parsed_conditional_hyperedge' for edge in edges),
            output_template_count=len({out['resource'] for edge in edges for out in edge['outputs']}),
            runtime_quote_rejected=len(rejected)))


def verify(document, encoded):
    by_rule = document['rules']
    assert len(document['hyperedges']) == len({edge['id'] for edge in document['hyperedges']})
    for rule in by_rule.values():
        assert hashlib.sha256(encoded(rule['source'])).hexdigest() == rule['source_row_sha256']
    for edge in document['hyperedges']:
        rule = by_rule[edge['predicates_ref']]
        assert len(edge['inputs']) == len(edge['outputs']) == 1
        assert edge['inputs'][0]['count'] > 0 and edge['outputs'][0]['count'] > 0
        if edge['subtype'] == 'single_paid_draw':
            cfg = rule['source']['config'];reward = edge['source']['reward']
            assert edge['inputs'] == [dict(resource='item:' + str(cfg['nItemId']), count=cfg['nItemNum'])]
            assert cfg['nOutputNum'] == 1
            assert edge['outputs'] == [dict(resource='item:' + str(reward['nRewardParam1Array'][0]),
                count=reward['nRewardParam2Array'][0], flags=reward['nRewardParam3Array'][0])]
            assert hashlib.sha256(encoded(edge['source'])).hexdigest() == edge['source_row_sha256']
        else:
            offer = edge['offer']
            assert edge['inputs'][0] == dict(resource='item:' + offer['currency'][5:], count=offer['unit_price'])
            assert edge['outputs'][0] == dict(resource='item:' + str(offer['template_id']), count=offer['pack_count'], flags=offer['flags'])
    document['verification'] = dict(rule_and_reward_row_hashes_checked=True, original_counts_and_flags_checked=True,
        runtime_quote_used_without_purchase=True, source_cross_references_resolved=True,
        multi_draw_quantities_not_invented=True, original_random_rate_claimed=False, role_feasibility_asserted=False)
