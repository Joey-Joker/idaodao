"""从当前购买审计根集构建已接通发货规则下界；不执行购买、消费或角色加载。"""
from collections import Counter, defaultdict, deque
from datetime import datetime
from pathlib import Path
import argparse
import ast
import difflib
import hashlib
import importlib.util
import json
import os
import sys

CORE = Path(__file__).resolve().parents[1]
PREVIOUS_AUDIT = CORE / 'static/mall/purchase_audit_six_agents_followup_current_20261125.json'
INTERMEDIATE_AUDIT = CORE / 'static/mall/purchase_audit_six_agents_store254_20261126.json'
HISTORICAL_FINAL_AUDIT = CORE / 'static/mall/purchase_audit_six_agents_store254_final_20261126.json'
AUDIT = CORE / 'static/mall/purchase_audit_six_agents_store255_final_20261126.json'
PREVIOUS_GRAPH = CORE / 'backups/mall_six_agents_20261125/final_roots_cook_boxes_20261126/current_reachability_rules_20261125.json'
ROUND_PREVIOUS_GRAPH = CORE / 'backups/mall_six_agents_20261125/npc_shops_graph_20261126/accepted_fitting_342_snapshot/current.json'
ROUND_PREVIOUS_CHECKS = ROUND_PREVIOUS_GRAPH.with_name('control_checks.json')
OUTPUT = CORE / 'static/mall/current_reachability_rules_20261125.json'
MARKET_OUTPUT = CORE / 'static/mall/market_exchange_subgraph_20261125.json'
COOK_OUTPUT = CORE / 'static/mall/identity_cook_boxes_subgraph_20261126.json'
FITTING_OUTPUT = CORE / 'static/mall/fitting_lottery_subgraph_20261126.json'
NPC_OUTPUT = CORE / 'static/mall/npc_shop_subgraph_20261126.json'
STORE254_BACKUP = CORE / 'backups/yulingong_forge_progress_20261126/native_purchase_store.py'
SNAPSHOT_ONLY_SOURCES = ('native_fashion_dye.py', 'native_inventory_discard.py', 'native_partner_summons.py')
sys.path.insert(0, str(CORE))


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf8')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


class SourceEvidence:
    """约束本次构建的文件写入，并保存首次读取时的输入指纹。"""
    def __init__(self, output, market_output, cook_output, fitting_output, npc_output):
        self.output = output.resolve()
        self.outputs = {self.output, market_output.resolve(), cook_output.resolve(), fitting_output.resolve(), npc_output.resolve()}
        self.writing_output = False
        self.hashing = False
        self.inputs = {}

    def remember(self, path):
        path = path.resolve()
        if path.suffix == '.pyc':
            path = Path(importlib.util.source_from_cache(str(path)))
        if not path.is_relative_to(CORE) or path in self.inputs:
            return
        self.hashing = True
        try:
            self.inputs[path] = digest(path)
        finally:
            self.hashing = False

    def hook(self, event, args):
        if event != 'open':
            return
        path, mode, flags = args
        if not isinstance(path, (str, bytes, os.PathLike)):
            return
        path = Path(os.fsdecode(path)).resolve()
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            if not (self.writing_output and path in self.outputs):
                raise RuntimeError('构建期间禁止写入: ' + str(path))
        elif not self.hashing:
            self.remember(path)

    def stable_hashes(self):
        for module in tuple(sys.modules.values()):
            filename = vars(module).get('__file__') if module is not None else None
            if filename and Path(filename).suffix in ('.py', '.pyc'):
                self.remember(Path(filename))
        changed = [str(path) for path, before in self.inputs.items() if digest(path) != before]
        if changed:
            raise RuntimeError('共享输入在构建期间变化，请基于新快照重建: ' + ', '.join(changed))
        return {path.relative_to(CORE).as_posix(): value
                for path, value in sorted(self.inputs.items())}


def location(filename, text):
    path = CORE / filename
    return dict(path=filename, line=next(i for i, line in enumerate(
        path.read_text(encoding='utf8').splitlines(), 1) if text in line))


def gift_loader_stages():
    tree = ast.parse((CORE / 'gift_catalog.py').read_text(encoding='utf8'))
    function = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                    and node.name == 'load_catalog')
    imports = {alias.asname or alias.name: (node.module, alias.name)
               for node in ast.walk(function) if isinstance(node, ast.ImportFrom)
               for alias in node.names}
    stages = []
    for node in sorted(ast.walk(function), key=lambda n: getattr(n, 'lineno', 0)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in imports:
            module, name = imports[node.func.id]
            stages.append(dict(order=len(stages), callable=module + '.' + name,
                               source=location(module + '.py', 'def ' + name + '('),
                               call_line=node.lineno))
    return stages


def variants(row, context=(), path=''):
    if 'level_variants' in row:
        for index, variant in enumerate(row['level_variants']):
            yield from variants(variant['rule'], (*context, dict(
                level_min=variant['min_level'], level_max=variant['max_level'])),
                path + f'.level_variants[{index}].rule')
    elif isinstance(row.get('child_skill'), dict):
        for career, changes in row['child_skill'].items():
            yield dict(row, **changes), (*context, dict(career=int(career))), path + f'.child_skill[{career}]'
    else:
        yield row, context, path


def physical_grants(row):
    """按Gifts.handle_request的分支选取字段；每条边保留分支条件。"""
    mode = row.get('mode', 'native_fixed')
    if mode == 'native_select':
        for index, choice in enumerate(row['choices']):
            for j, grant in enumerate(choice['grants']):
                yield grant, f'choices[{index}].grants[{j}]', dict(
                    choice_index=choice['index'], reward_id=choice['reward_id'])
        return
    if mode == 'offline_equal_choice':
        for index, group in enumerate(row['random_choices']):
            for j, grant in enumerate(group):
                yield grant, f'random_choices[{index}][{j}]', dict(equal_choice=index)
        return
    if mode in ('native_career', 'native_gender'):
        field = 'career_grants' if mode == 'native_career' else 'gender_grants'
        for restriction, group in row[field].items():
            for j, grant in enumerate(group):
                yield grant, f'{field}[{restriction}][{j}]', {field: restriction}
        return
    for index, grant in enumerate(row.get('grants', [])):
        yield grant, f'grants[{index}]', dict(branch='fixed')
    if mode in ('native_nonrepeat_fashion', 'native_nonrepeat_reward') and row.get('first_wardrobe_bonus'):
        first = row['first_wardrobe_bonus']
        yield first['grant'], 'first_wardrobe_bonus.grant', dict(
            first_wardrobe_bonus=True, fashion_id=first['fashion_id'], ownership_check_required=True)
    for index, draw in enumerate(row.get('weighted_draws', [])):
        for j, choice in enumerate(draw['choices']):
            forced = choice.get('drop_id') in row.get('pity_rules', {})
            if choice['weight'] <= 0 and not forced and not choice.get('weight_step'):
                continue
            for k, grant in enumerate(choice['grants']):
                yield grant, f'weighted_draws[{index}].choices[{j}].grants[{k}]', dict(
                    control_id=draw['control_id'], weight=choice['weight'],
                    total_weight=draw['total_weight'], pity_or_state_required=forced,
                    choice={key: value for key, value in choice.items()
                            if key not in ('grants', 'wallets')})
    for index, pool in enumerate(row.get('cached_pools', [])):
        for j, group in enumerate(pool['groups']):
            if not group['probability']['numerator'] or not group['rounds']:
                continue
            for k, choice in enumerate(group['choices']):
                if choice['weight'] <= 0:
                    continue
                for n, grant in enumerate(choice['grants']):
                    yield grant, f'cached_pools[{index}].groups[{j}].choices[{k}].grants[{n}]', dict(
                        pool_id=pool['pool_id'], probability=group['probability'],
                        rounds=group['rounds'], weight=choice['weight'],
                        total_weight=group['total_weight'])


def cycles(reached, adjacency, edges):
    seen = set()
    order = []
    reverse = defaultdict(set)
    for source in reached:
        for edge in adjacency[source]:
            reverse[edge['target']].add(source)
    for node in sorted(reached):
        if node in seen:
            continue
        seen.add(node)
        stack = [(node, iter(edge['target'] for edge in adjacency[node]))]
        while stack:
            parent, children = stack[-1]
            child = next(children, None)
            if child is None:
                order.append(parent)
                stack.pop()
            elif child not in seen:
                seen.add(child)
                stack.append((child, iter(edge['target'] for edge in adjacency[child])))
    seen.clear()
    result = []
    for node in reversed(order):
        if node in seen:
            continue
        component = set()
        pending = [node]
        seen.add(node)
        while pending:
            parent = pending.pop()
            component.add(parent)
            for child in reverse[parent] - seen:
                seen.add(child)
                pending.append(child)
        inside = [edge['id'] for edge in edges
                  if edge['source'] in component and edge['target'] in component]
        if len(component) > 1 or inside:
            result.append(dict(items=sorted(component), internal_edge_ids=inside))
    return result


def closure(roots, adjacency, edges):
    witnesses = {tid: dict(root=tid, depth=0, via_edge=None) for tid in sorted(roots)}
    pending = deque(sorted(roots))
    while pending:
        source = pending.popleft()
        for edge in adjacency[source]:
            target = edge['target']
            if target not in witnesses:
                witnesses[target] = dict(root=witnesses[source]['root'],
                                         depth=witnesses[source]['depth'] + 1, via_edge=edge['id'])
                pending.append(target)
    reached = set(witnesses)
    used = [edge for edge in edges if edge['source'] in reached]
    terminals = sorted(tid for tid in reached if not adjacency[tid])
    return dict(root_template_count=len(roots), root_templates=sorted(roots),
                conditional_reachable_item_count=len(reached),
                additional_item_count=len(reached - roots),
                reachable_items=sorted(reached), item_delivery_edge_count=len(used),
                item_delivery_edge_ids=[edge['id'] for edge in used],
                modeled_provider_sources=sorted(reached - set(terminals)),
                frontier_terminal_count=len(terminals), frontier_terminals=terminals,
                cycles=cycles(reached, adjacency, used),
                witnesses={str(tid): witnesses[tid] for tid in sorted(witnesses)})


def missing_providers():
    specifications = [
        ('market_exchange', 'native_market.py', '    def handle_request(',
         '钱包/实物兑换、多材料成本及限购货架未建边；不能把同货币所有商品当成奖励。'),
        ('fitting_lottery', 'native_fitting_lottery.py', '    def grant(',
         'nItemId成本、组池/保底/周奖励及FittingShop兑换未展开。'),
        ('fashion_encore', 'native_fashion_encore.py', '    def handle_request(',
         '钥匙/银两消耗、返场格子、保底、积分奖励和EncoreShop未展开。'),
        ('cultivation_adapters', 'native_cultivation.py', '    def handle_request(',
         '动态plan的grants、背包替换、拆解/合成/鉴定、词缀升级与洗练未展开；含fusion、affix、langwen等。'),
        ('identity_craft_and_activity', 'native_identity.py', '    def _plan(',
         '身份烹饪/制作/活动通过动态plan发货；需配方、活力、材料、身份状态与启用条件。'),
        ('identity_cook_boxes', 'native_identity_cook_boxes.py', '    def _quote(',
         '按角色/命令选择奖励的CookBoxes独立于gift_catalog，尚未展开。'),
        ('npc_shops', 'native_npc_shops.py', '    def handle_request(',
         '场景商店库存及兑换约束未展开；不把钥匙等成本物品自动当作已获得。'),
        ('fashion_consumers', 'native_fashion.py', '    def handle_request(',
         '外观补全、升级、进阶和成就奖励未展开。'),
        ('hair_palette_decompose', 'native_hair_palette.py', 'def decompose(',
         '分解取决于原色盘对象和状态，实际Offer产物未建边。'),
        ('family_calendar_achievement_rewards', 'career_session.py', '            self.family=FamilyService(',
         '帮派/联盟/日历/成就/福利等状态奖励消费者未穷举；不是已完成provider清单。'),
        ('cross_role_flower_rewards', 'native_flower_gifts.py', 'def record_delivery(',
         '跨角色送花及接收奖励未展开；需目的角色与关系状态，不能假设回到购买角色。'),
    ]
    return [dict(id=name, status='not_expanded', evidence=location(filename, anchor),
                 missing=reason, affected_templates='not_enumerated',
                 next_step='从真实请求成本/状态条件建立有向超边，再与本图根集求闭包。')
            for name, filename, anchor, reason in specifications]


def build(evidence):
    audit = json.loads(AUDIT.read_bytes())
    assert audit['schema'] == 'tianya-mall-purchase-audit-v1'
    assert len(audit['source_hashes']) == 43
    assert audit['purchase_transactions'] == {'passed': 4488, 'expected_rejection': 204}
    assert not audit['failures'] and audit['character_hashes_stable']
    details = audit['product_details']
    current = [row for row in details if row['purchase'] == 'quote_supported']
    assert len(details) == 7486 and len(current) == 2346
    roots = lambda rows: {item['template_id'] for row in rows
                          for item in (*row['items'], *row['attached_items'])}
    assert len(roots(details)) == 2031 and len(roots(current)) == 1678
    previous_graph = json.loads(PREVIOUS_GRAPH.read_bytes())
    round_previous_graph = json.loads(ROUND_PREVIOUS_GRAPH.read_bytes())
    round_previous_checks = json.loads(ROUND_PREVIOUS_CHECKS.read_bytes())
    assert len(round_previous_graph['source_hashes']) == 342
    assert round_previous_checks['passed'] == 20 and round_previous_checks['failed'] == 0
    assert round_previous_checks['files']['current']['sha256'] == digest(ROUND_PREVIOUS_GRAPH)
    previous_inputs = previous_graph['source_hashes']
    assert len(previous_inputs) == 327
    previous_input_comparison = []
    for name, expected in previous_inputs.items():
        path = CORE / name
        actual = digest(path) if path.is_file() else None
        previous_input_comparison.append(dict(path=name, previous_sha256=expected,
            current_sha256=actual, matches=actual == expected))

    from mall_promotions import load_promotions
    raw = (CORE / 'static/mall/catalog.json').read_bytes()
    catalog = {row['id']: row for row in json.loads(raw)['products']}
    promotions = load_promotions(CORE / 'static/mall', raw)
    assert set(catalog) == {row['id'] for row in details}
    for row in details:
        assert row['items'] == catalog[row['id']]['items'], row['id']
        promotion = promotions.get(row['id'])
        attached = [dict(template_id=promotion[field], count=promotion[amount], mode=mode)
                    for field, amount, mode in (
                        ('bonus_item', 'bonus_count', 'per_quantity'),
                        ('first_bonus_item', 'first_bonus_count', 'first_buy_once'))
                    if promotion and promotion[field]]
        assert attached == row['attached_items'], row['id']

    from gift_catalog import load_catalog, reward_grants
    from key_box_catalog import load_catalog as key_catalog
    from native_item_lifetime import initial_fields
    from native_purchase_store import VERSION as build_store_version
    from child_skill_books import LEGACY_BOOKS
    from native_mall_catalog import SHIP_SAIL_PAINT, RALLY_ITEMS
    from career_transfer_rules import YANWU_BOX
    from medal_calendar import item_use_issue
    from native_system_chat import SYSTEM_NOTICE
    # 只运行无角色、无事务的生产规则加载器。
    gifts = load_catalog()
    boxes = key_catalog()
    now = int(datetime.now().timestamp())
    rules = {}
    compiled_gifts = {}
    edges = []
    blocked = []
    source_blocks = {tid: 'native_gifts_explicit_use_rejection'
                     for tid in (*LEGACY_BOOKS, SHIP_SAIL_PAINT, YANWU_BOX, *RALLY_ITEMS)}
    source_blocks[9554053] = 'flying_boost_consumer_pending; original_item_preserved'
    for source in (18031387, 18031388):
        source_blocks[source] = 'native_gifts_explicit_score_token_use_rejection; original_item_preserved'

    def lifetime_issue(grants):
        for grant in grants:
            try:
                initial_fields(grant['template_id'], now)
            except ValueError as error:
                return str(error)
        return None

    for key, original in sorted(gifts['items'].items(), key=lambda pair: int(pair[0])):
        source = int(key)
        for row, conditions, variant_path in variants(original):
            mode = row.get('mode', 'native_fixed')
            rule_id = 'gift:' + key + variant_path
            compiled_gifts[rule_id] = row
            provider = 'gift.' + mode
            issue = source_blocks.get(source) or item_use_issue(source, now)
            if not issue and mode != 'native_select':
                issue = lifetime_issue(reward_grants(row))
            rules[rule_id] = dict(source=source, provider=provider,
                compiled_rule_sha256=hashlib.sha256(encoded(row)).hexdigest(),
                variant_conditions=list(conditions),
                runtime_requirements={field: row[field] for field in (
                    'min_level', 'max_level', 'binding', 'condition', 'cooldown_ms',
                    'choose_num', 'multi_select', 'count_limit_id', 'batch_max',
                    'consume_source', 'required_free_slots', 'ownership', 'wallet_capacity_checks',
                    'island_profit', 'pity_rules', 'opening_milestones') if field in row},
                state_effect_fields=[field for field in (
                    'head_print', 'avatar_frame', 'card_background', 'wallpaper', 'child_skill',
                    'medal', 'photo_weather', 'footprint', 'bliss_flower', 'timed_appearance',
                    'hair_palette', 'villa_template', 'villa_furniture', 'tie_dye_pattern',
                    'charm_unlock', 'family_gold_weekly') if field in row],
                wallet_grants=row.get('wallet_grants', []),
                dynamic_wallet_fallbacks=row.get('cached_wallets', []),
                wallet_choice_fields_present=any('wallets' in choice or 'wallet_grants' in choice
                    for draw in row.get('weighted_draws', []) for choice in draw['choices'])
                    or any('wallet_grants' in choice for pool in row.get('cached_pools', [])
                           for group in pool['groups'] for choice in group['choices']),
                status='blocked_by_runtime_preflight' if issue else 'parsed_conditional_rule')
            if issue:
                blocked.append(dict(rule_id=rule_id, source=source, reason=issue))
                continue
            for grant, path, branch in physical_grants(row):
                if mode == 'native_select':
                    choice = row['choices'][branch['choice_index']]
                    issue = lifetime_issue(choice['grants'])
                    if issue:
                        blocked.append(dict(rule_id=rule_id, source=source, path=path, reason=issue))
                        continue
                edges.append(dict(source=source, target=grant['template_id'],
                                  provider=provider, rule_id=rule_id, field=path,
                                  grant=grant, branch=branch))

    for key, row in sorted(boxes['items'].items(), key=lambda pair: int(pair[0])):
        rule_id = 'key_box:' + key
        rules[rule_id] = dict(source=int(key), provider='key_box.native_key_box',
            compiled_rule_sha256=hashlib.sha256(encoded(row)).hexdigest(),
            status='parsed_conditional_rule', runtime_requirements=dict(
                min_level=row['min_level'], max_level=row['max_level'],
                count_limit_id=row['count_limit_id'], count_limit=row['count_limit']))
        for index, key_row in enumerate(row['keys']):
            for j, choice in enumerate(key_row['choices']):
                if choice['weight'] <= 0:
                    continue
                edges.append(dict(source=int(key), target=choice['template_id'],
                    provider='key_box.native_key_box', rule_id=rule_id,
                    field=f'keys[{index}].choices[{j}]',
                    grant={name: choice[name] for name in ('template_id', 'count', 'binding')},
                    branch=dict(weight=choice['weight'], total_weight=key_row['total_weight'],
                                pool_id=key_row['pool_id'], binding='LIKE_KEY_OR_TARGET_BIND_GET'),
                    required_items=[dict(template_id=key_row['template_id'], count=key_row['cost'])]))

    edges.sort(key=lambda edge: (edge['source'], edge['rule_id'], edge['field'], edge['target']))
    adjacency = defaultdict(list)
    for index, edge in enumerate(edges):
        edge['id'] = f'e{index:06d}'
        adjacency[edge['source']].append(edge)
    scopes = {
        'current_quote_supported': closure(roots(current), adjacency, edges),
        'all_catalog_historical_root_contrast': closure(roots(details), adjacency, edges),
    }
    for name, rows in (('current_quote_supported', current),
                       ('all_catalog_historical_root_contrast', details)):
        scopes[name].update(root_product_count=len(rows), root_product_ids=[row['id'] for row in rows])
    from build_mall_cook_boxes_subgraph_20261125 import build as build_cook, verify as verify_cook
    cook = build_cook(CORE, now, location, encoded)
    verify_cook(cook)
    from build_mall_fitting_subgraph_20261126 import build as build_fitting, verify as verify_fitting
    fitting = build_fitting(CORE, now, location, encoded)
    verify_fitting(fitting, encoded)
    from build_mall_npc_shop_subgraph_20261126 import build as build_npc, verify as verify_npc
    npc = build_npc(CORE, now, location, encoded)
    verify_npc(npc, encoded)
    from build_mall_market_subgraph_20261125 import extend, verify as verify_market
    market = extend(CORE, now, {'current_quote_supported': current,
        'all_catalog_historical_root_contrast': details}, edges, rules, compiled_gifts,
        scopes, location, encoded, cycles, cook, fitting, npc)
    all_reached = set(scopes['all_catalog_historical_root_contrast']['reachable_items'])
    current_reached = set(scopes['current_quote_supported']['reachable_items'])
    used_edges = [edge for edge in edges if edge['source'] in all_reached]
    used_rules = {key: row for key, row in rules.items() if row['source'] in all_reached}
    item_catalog = json.loads((CORE / 'static/mall/item_catalog.json').read_bytes())['items']
    node_rules = defaultdict(list)
    for rule_id, row in used_rules.items():
        node_rules[row['source']].append(rule_id)
    nodes = []
    for tid in sorted(all_reached):
        unsupported = gifts['unsupported'].get(str(tid))
        nodes.append(dict(id=tid, name=item_catalog.get(str(tid), {}).get('name'),
            kind=item_catalog.get(str(tid), {}).get('kind'),
            current_reachable=tid in current_reached, rule_ids=node_rules[tid],
            frontier_terminal=not adjacency[tid],
            frontier_classification=('has_modeled_physical_outputs' if adjacency[tid] else
                'parsed_rule_without_modeled_physical_outputs' if node_rules[tid] else
                'gift_runtime_unsupported' if unsupported else 'no_modeled_delivery_provider'),
            gift_unsupported=unsupported))
    product_edges = [dict(id=f'p{row["id"]}:{field}:{index}', product_id=row['id'],
                         target=item['template_id'], count=item['count'],
                         origin='main' if field == 'items' else item['mode'],
                         current_root=row['purchase'] == 'quote_supported')
                     for row in details for field in ('items', 'attached_items')
                     for index, item in enumerate(row[field])]
    provider_counts = Counter(row['provider'] for row in rules.values())
    providers = []
    for provider, count in sorted(provider_counts.items()):
        provider_edges = [edge for edge in used_edges if edge['provider'] == provider]
        providers.append(dict(id=provider, loaded_rule_count=count,
            all_catalog_reachable_rule_count=sum(row['provider'] == provider for row in used_rules.values()),
            current_reachable_rule_count=sum(row['provider'] == provider and row['source'] in current_reached
                                             for row in used_rules.values()),
            all_catalog_item_edge_count=len(provider_edges),
            current_item_edge_count=sum(edge['source'] in current_reached for edge in provider_edges),
            evidence=location('native_key_boxes.py' if provider.startswith('key_box.') else 'native_gifts.py',
                              '    def handle_request(')))
    missing = missing_providers()
    missing[0].update(status='partially_expanded',
        missing='真实Market合并货架、单成本、角色/时间谓词已建超边；运行拒绝货架、累计成本及角色状态仍保留未满足或未解析。',
        affected_templates='see_market_subgraph',
        next_step='按子图未满足成本/角色谓词细分，不把单批条件闭包当作持有量或全量coverage。')
    providers.append(dict(id='market_exchange', loaded_rule_count=market['catalog_counts']['quote_supported'],
        scope='separate_resource_gated_conditional_hypergraph',
        report=MARKET_OUTPUT.relative_to(CORE).as_posix(),
        evidence=location('native_market.py', '    def handle_request(')))
    next(row for row in missing if row['id'] == 'identity_cook_boxes').update(
        status='partially_expanded', affected_templates=[2220157, 2220158, 2220400, 2220488],
        missing='四箱全部合法选择已按box_count=1建边；批量数量、原版额外掉落及同角色状态兼容未展开。',
        next_step='按已保留批量公式、源实例库存和共享配额实例化更大命令；缺失DROP另取真实证据。')
    providers.append(dict(id='identity_cook_boxes', loaded_rule_count=len(cook['rules']),
        conditional_hyperedge_count=len(cook['hyperedges']),
        scope='single_command_count_1_selected_rewards; joint_market_fixed_point',
        report=COOK_OUTPUT.relative_to(CORE).as_posix(),
        evidence=location('native_identity_cook_boxes.py', '    def _quote(')))
    next(row for row in missing if row['id'] == 'fitting_lottery').update(
        status='partially_expanded', affected_templates='see_fitting_lottery_subgraph',
        missing='26活动的单次付费抽取及218兑换规则已建边；多抽/次数领取/周奖励邮件与角色保底历史未展开。',
        next_step='从真实计数与领取状态建状态依赖；不把票券数量或重复见证直接当成历史抽数。')
    providers.append(dict(id='fitting_lottery', loaded_rule_count=len(fitting['rules']),
        conditional_hyperedge_count=len(fitting['hyperedges']),
        report=FITTING_OUTPUT.relative_to(CORE).as_posix(),
        evidence=location('native_fitting_lottery.py', '    def draw(')))
    next(row for row in missing if row['id'] == 'npc_shops').update(
        status='partially_expanded', affected_templates='see_npc_shop_subgraph',
        missing='214普通买入货架按真实报价建边并核实静态NPC绑定；场景/距离/地形层保留条件；售店和身份额外补给未展开。',
        next_step='先核对真实场景交互、材料/钱包见证及单批数量；不能把静态绑定当作已到达NPC。')
    providers.append(dict(id='npc_shops', loaded_rule_count=len(npc['rules']),
        conditional_hyperedge_count=len(npc['hyperedges']), report=NPC_OUTPUT.relative_to(CORE).as_posix(),
        evidence=location('native_npc_shops.py', '    def _quote(')))
    stages = gift_loader_stages()
    for path in ('career_session.py', 'native_gifts.py', 'native_key_boxes.py', 'native_mall_catalog.py',
                 'native_mall.py', 'native_purchase_store.py', 'gift_catalog.py', 'native_partners.py'):
        evidence.remember(CORE / path)
    for path in SNAPSHOT_ONLY_SOURCES:
        evidence.remember(CORE / path)
    evidence.remember(CORE / 'static/test_mall_npc_shop_subgraph_20261126.py')
    evidence.remember(Path(__file__))
    audit_hash_comparison = []
    for name, expected in audit['source_hashes'].items():
        path = CORE / name.replace('\\', '/')
        evidence.remember(path)
        actual = digest(path) if path.is_file() else None
        audit_hash_comparison.append(dict(path=path.relative_to(CORE).as_posix(),
            audit_sha256=expected, build_sha256=actual, matches=actual == expected))
    previous_audit = json.loads(PREVIOUS_AUDIT.read_bytes())
    intermediate_audit = json.loads(INTERMEDIATE_AUDIT.read_bytes())
    historical_final_audit = json.loads(HISTORICAL_FINAL_AUDIT.read_bytes())
    assert intermediate_audit['product_details'] == details
    assert historical_final_audit['product_details'] == details
    previous_current = [row for row in previous_audit['product_details'] if row['purchase'] == 'quote_supported']
    assert roots(previous_audit['product_details']) == roots(details)
    assert roots(previous_current) == roots(current)
    assert {row['id'] for row in previous_current} == {row['id'] for row in current}
    previous_drift = []
    for name, expected in previous_audit['source_hashes'].items():
        path = CORE / name.replace(chr(92), '/')
        actual = digest(path) if path.is_file() else None
        if actual != expected:
            previous_drift.append(dict(path=path.relative_to(CORE).as_posix(),
                audit_sha256=expected, build_sha256=actual))
    for name in round_previous_graph['source_hashes']:
        path = CORE / name
        evidence.remember(path)
    store254_text = STORE254_BACKUP.read_text(encoding='utf8')
    assert digest(STORE254_BACKUP) == historical_final_audit['source_hashes']['native_purchase_store.py']
    store_source_diff = ''.join(difflib.unified_diff(
        store254_text.splitlines(keepends=True), (CORE / 'native_purchase_store.py').read_text(encoding='utf8').splitlines(keepends=True),
        fromfile=STORE254_BACKUP.relative_to(CORE).as_posix(), tofile='native_purchase_store.py'))
    source_hashes = evidence.stable_hashes()
    snapshot_comparison = [dict(path=name, previous_sha256=before,
        current_sha256=source_hashes.get(name), matches=source_hashes.get(name) == before)
        for name, before in round_previous_graph['source_hashes'].items()]
    source_observations = [dict(path=name,
        previous_snapshot_sha256=round_previous_graph['source_hashes'].get(name),
        current_sha256=source_hashes[name],
        previous_hash_status='tracked' if name in round_previous_graph['source_hashes'] else 'not_tracked_unknown',
        evidence=location(name, anchor), verification_scope='source_only_no_transaction_retest')
        for name, anchor in (('native_gifts.py', '        if source.template_id in (18031387, 18031388):'),
                             ('native_partners.py', '                    detail = {} if mid == partner_protocol.WEAR_REQ else previous[\'result\']'),
                             ('native_key_boxes.py', '        with transaction_lock(self.mall.store),purchase_save_guard:'),
                             ('native_cultivation.py', '    def handle_bag_sort(self,inner):'),
                             ('native_npc_shops.py', '    def handle_request(self,mid,inner):'))]
    next(row for row in source_observations if row['path'] == 'native_key_boxes.py').update(
        current_save_check=location('native_key_boxes.py', '            store.assert_current_save()'),
        failure_guard=location('native_key_boxes.py', '        except (OSError,PurchaseError) as error:'),
        check_scope='source_only; receipt_and_draw_share_current_save_guard_before_return_or_random_selection')
    next(row for row in source_observations if row['path'] == 'native_gifts.py').update(
        receipt_guard=location('native_gifts.py', '    def _receipt_reply(self,request,previous):'),
        check_scope='source_only; includes_latest_receipt_current_save_guard_no_transaction_retest')
    next(row for row in source_observations if row['path'] == 'native_cultivation.py').update(
        check_scope='source_only; current_handle_bag_sort_lock_assert_and_OSError_response; no_sort_or_xinfa_retest')
    next(row for row in source_observations if row['path'] == 'native_npc_shops.py').update(
        current_save_check=location('native_npc_shops.py', '                self.mall.store.assert_current_save()'),
        failure_guard=location('native_npc_shops.py', '        except (PurchaseError,OSError) as exc:'),
        check_scope='source_only; latest_buy_receipt_current_save_lock_and_IO_failure_guard; NPC_quote_rebuilt_no_transaction_retest')
    root_audit = dict(path=AUDIT.relative_to(CORE).as_posix(), sha256=source_hashes[AUDIT.relative_to(CORE).as_posix()],
        store_version=audit['store_version'], build_store_version=build_store_version,
        evidence_status='historical_purchase_audit' if not all(row['matches'] for row in audit_hash_comparison) or audit['store_version'] != build_store_version
            else 'source_matched_purchase_audit',
        store_version_matches=audit['store_version'] == build_store_version,
        source_count=len(audit_hash_comparison), matched_source_count=sum(row['matches'] for row in audit_hash_comparison),
        drifted_source_count=sum(not row['matches'] for row in audit_hash_comparison),
        store_source_comparison=dict(baseline_path=STORE254_BACKUP.relative_to(CORE).as_posix(),
            baseline_sha256=source_hashes[STORE254_BACKUP.relative_to(CORE).as_posix()],
            current_sha256=source_hashes['native_purchase_store.py'], unified_diff=store_source_diff,
            interpretation='exact_source_delta_only; no_quote_or_transaction_retest; external_edits_preserved'),
        root_quote_eligibility_revalidated=False,
        quote_evidence='supplied_store' + str(audit['store_version']) + '_final_audit; graph_build_does_not_repeat_transactions_or_mall_quotes',
        current_quote_verified=all(row['matches'] for row in audit_hash_comparison) and audit['store_version'] == build_store_version,
        source_hashes_match_current=all(row['matches'] for row in audit_hash_comparison),
        source_hash_comparison=audit_hash_comparison,
        audit_purchase_transactions=audit['purchase_transactions'], audit_failures=len(audit['failures']),
        audit_character_hashes_stable=audit['character_hashes_stable'],
        previous_store254_final_audit=dict(path=HISTORICAL_FINAL_AUDIT.relative_to(CORE).as_posix(),
            sha256=source_hashes[HISTORICAL_FINAL_AUDIT.relative_to(CORE).as_posix()],
            store_version=historical_final_audit['store_version'], product_details_unchanged=True,
            scope='historical_test_time_evidence; not_current_source_consistency'),
        intermediate_store254_audit=dict(path=INTERMEDIATE_AUDIT.relative_to(CORE).as_posix(),
            sha256=source_hashes[INTERMEDIATE_AUDIT.relative_to(CORE).as_posix()],
            store_version=intermediate_audit['store_version'], product_details_unchanged=True),
        previous_root_audit=dict(path=PREVIOUS_AUDIT.relative_to(CORE).as_posix(),
            sha256=source_hashes[PREVIOUS_AUDIT.relative_to(CORE).as_posix()],
            store_version=previous_audit['store_version'], build_store_version=build_store_version,
            root_counts_unchanged=True, quote_revalidated_in_this_build=False,
            drifted_sources=previous_drift))
    input_verification = dict(checked_count=len(source_hashes), stable_during_build=True,
            snapshot_only_sources=[dict(path=name, sha256=source_hashes[name],
                scope='source_hash_observation_only; not_expanded_provider_or_behavior_validation')
                for name in SNAPSHOT_ONLY_SOURCES],
            root_audit_source_count=len(audit_hash_comparison),
            root_audit_mismatches=[row for row in audit_hash_comparison if not row['matches']],
            previous_round_inputs=dict(path=ROUND_PREVIOUS_GRAPH.relative_to(CORE).as_posix(),
                sha256=source_hashes[ROUND_PREVIOUS_GRAPH.relative_to(CORE).as_posix()],
                captured_at=round_previous_graph['generated_at'], checked_count=len(snapshot_comparison),
                historical_verification=dict(input_count=342, graph_controls_passed=20,
                    control_report=ROUND_PREVIOUS_CHECKS.relative_to(CORE).as_posix(),
                    control_report_sha256=source_hashes[ROUND_PREVIOUS_CHECKS.relative_to(CORE).as_posix()],
                    meaning='accepted_342_snapshot_at_its_test_time; not_current_final_input_verification'),
                matched_count=sum(row['matches'] for row in snapshot_comparison),
                changes=[row for row in snapshot_comparison if not row['matches']]),
            previous_327_inputs=dict(path=PREVIOUS_GRAPH.relative_to(CORE).as_posix(),
                sha256=source_hashes[PREVIOUS_GRAPH.relative_to(CORE).as_posix()],
                checked_count=len(previous_inputs),
                matched_count=sum(row['matches'] for row in previous_input_comparison),
                changes=[row for row in previous_input_comparison if not row['matches']],
                comparison=previous_input_comparison),
            scope='new_graph_snapshot_stability; previous_327_drift; final_audit_43_sources_checked_separately')
    market['interpretation'].update(current_quote_verified=root_audit['current_quote_verified'],
        quote_verification_scope='final_audit_roots_and_43_inputs_only; not_role_or_path_feasibility')
    cook['interpretation'].update(current_quote_verified=root_audit['current_quote_verified'],
        quote_verification_scope='final_audit_roots_and_43_inputs_only; not_role_or_path_feasibility')
    fitting['interpretation'].update(current_quote_verified=root_audit['current_quote_verified'],
        quote_verification_scope='final_audit_roots_and_43_inputs_only; not_role_or_path_feasibility')
    npc['interpretation'].update(current_quote_verified=root_audit['current_quote_verified'],
        quote_verification_scope='final_audit_roots_and_43_inputs_only; not_role_or_npc_access')
    for report in (market, cook, fitting, npc):
        report.update(audit=root_audit, source_hashes=source_hashes,
            input_hash_verification=input_verification,
            generated_at=datetime.now().astimezone().isoformat(timespec='seconds'))
    cook['joint_closure_report'] = MARKET_OUTPUT.relative_to(CORE).as_posix()
    cook['scopes'] = {name: dict(summary=scope['summary']['cook_boxes'],
        summary_scope='market_plus_cook_before_fitting_and_npc; other_scope_fields_are_final_joint',
        root_template_count=scope['root_template_count'], reached_item_count=scope['reached_item_count'],
        activated_hyperedge_ids=[ident for ident in scope['activated_hyperedge_ids'] if ident.startswith('cook_box:')],
        pending=scope['cook_box_pending'],
        source_box_witnesses={str(rule['source']): scope['resource_lots'].get('item:' + str(rule['source']))
            for rule in cook['rules'].values()},
        witness_reference='source_box_witness ids resolve in joint_closure_report scopes.' + name + '.witness_events')
        for name, scope in market['scopes'].items()}
    fitting['joint_closure_report'] = MARKET_OUTPUT.relative_to(CORE).as_posix()
    fitting['scopes'] = {name: dict(summary=scope['summary']['fitting_lottery'],
        summary_scope='joint_before_npc; activation_ids_and_pending_are_final_joint',
        activated_hyperedge_ids=[ident for ident in scope['activated_hyperedge_ids'] if ident.startswith('fitting:')],
        pending=scope['fitting_pending'], witness_reference='joint_closure_report scopes.' + name + '.witness_events')
        for name, scope in market['scopes'].items()}
    npc['joint_closure_report'] = MARKET_OUTPUT.relative_to(CORE).as_posix()
    npc['scopes'] = {name: dict(summary=scope['summary']['npc_shops'],
        activated_hyperedge_ids=[ident for ident in scope['activated_hyperedge_ids'] if ident.startswith('npc:')],
        pending=scope['npc_shop_pending'], witness_reference='joint_closure_report scopes.' + name + '.witness_events')
        for name, scope in market['scopes'].items()}
    round_delta = {}
    for name, scope in market['scopes'].items():
        old = set(round_previous_graph['market_exchange_extension']['scopes'][name]['additional_items'])
        old.update(round_previous_graph['scopes'][name]['reachable_items'])
        # 旧scopes不校验钥匙；以数量图的实际旧节点修正，保留上一时点对照。
        old.difference_update(round_previous_graph['market_exchange_extension']['scopes'][name]['original_graph_items_missing_under_quantity_dependencies'])
        expected_old_count = round_previous_graph['summary']['current_dependency_closure' if name == 'current_quote_supported' else 'all_catalog_dependency_closure']
        assert len(old) == expected_old_count
        reached = set(scope['reached_items'])
        round_delta[name] = dict(previous_dependency_closure_count=len(old),
            current_dependency_closure_count=len(reached), net_new_template_count=len(reached - old),
            net_new_templates=sorted(reached - old), removed_templates=sorted(old - reached),
            npc_increment_under_same_current_inputs=scope['summary']['npc_shops'])
    npc['previous_snapshot_comparison'] = dict(captured_at=round_previous_graph['generated_at'],
        source_observations=source_observations, scopes=round_delta)
    verify_market(market)
    feedback_evidence = dict(template_id=9554053, status='explicit_use_rejection_item_preserved',
        reason='flying_boost_consumer_pending', result=-120008, chat_mid=SYSTEM_NOTICE,
        evidence=location('native_gifts.py', '        if source.template_id == 9554053:'),
        chat_evidence=location('native_system_chat.py', 'SYSTEM_NOTICE='),
        source_sha256=source_hashes['native_gifts.py'],
        purchase_audit_contains_source=any(row['path'] == 'native_gifts.py' for row in audit_hash_comparison),
        hash_verification_scope='independent_graph_input_snapshot; not_a_member_of_purchase_audit_43_sources')
    document = dict(schema='tianya-mall-current-reachability-rules-v1',
        generated_at=datetime.now().astimezone().isoformat(timespec='seconds'))
    document.update(
        audit=root_audit,
        interpretation=dict(complete_reachability=False, coverage_denominator_eligible=False,
            result_kind='lower_bound_of_modeled_conditional_item_delivery_graph',
            includes_attached_items=True, includes_first_buy_bonus=True,
            includes_first_wardrobe_bonus=True, includes_wallet_consumer_edges=True,
            scopes_include_market=False, market_scopes='market_exchange_extension.scopes',
            joint_scopes='market_exchange_extension.scopes; includes_cook_boxes_count_1_single_paid_fitting_and_npc_shop_units',
            top_level_items_current_reachable_scope='顶层items[].current_reachable沿用scopes.current_quote_supported.reachable_items的legacy实物边闭包；不是最终联合闭包标志，items也不是最终联合节点全集。',
            final_joint_reachability_source='跨provider及pending统计应读取static/mall/market_exchange_subgraph_20261125.json的scopes.current_quote_supported.reached_items与scopes.all_catalog_historical_root_contrast.reached_items；与顶层legacy标志的差异属于口径差异。',
            root_policy='仅使用当前审计product_details，不将规则加载器内部consumer_reward_roots加作图根。',
            comparison_policy='两组根均在同一当前规则图上独立求闭包；目录对照包含不可报价商品，不代表当前可购买。',
            feasibility='边表示当前处理器声明的条件发货可能性；未求解跨路径职业/性别/等级/材料/状态条件，不证明仅凭商城根可实际获得所有节点。',
            frontier='终端仅指本次已建模provider内无实物出边；不是道具已无后续消费者的证明。',
            quantities='保留每次grant数量和成本，不推算长期持有数量或概率；钥匙等前置条件不计为发货边。',
            legacy_totals_added=False, production_sources_modified=False,
            purchase_or_consume_requests_executed=False, role_saves_loaded=False),
        runtime_connections=[location('career_session.py', '            self.gifts=Gifts('),
                             location('career_session.py', '            self.key_boxes=KeyBoxes('),
                             location('career_session.py', '                result=self.gifts.handle_request('),
                             location('career_session.py', '                result=self.key_boxes.handle_request(')],
        source_hashes=source_hashes, input_hash_verification=input_verification,
        round_update=dict(previous_snapshot_captured_at=round_previous_graph['generated_at'],
            selected_provider='npc_shops', source_observations=source_observations,
            new_rules=len(npc['rules']), new_hyperedges=len(npc['hyperedges']), scopes=round_delta,
            selection_evidence=dict(accepted_4051_snapshot_direct_candidates=176,
                interpretation='176是先前只读筛选候选；本轮独立重算同源联合闭包，未将候选直接加作最终净增量')),
        runtime_explicit_rejection_evidence=[feedback_evidence], gift_loader_stages=stages,
        loaded_catalog_counts=dict(gift_rules=len(gifts['items']), gift_unsupported=len(gifts['unsupported']),
                                   key_box_rules=len(boxes['items']), key_box_unsupported=len(boxes['unsupported'])),
        providers=providers, missing_providers=missing, missing_provider_inventory_exhaustive=False,
        market_exchange_extension=dict(report=MARKET_OUTPUT.relative_to(CORE).as_posix(),
            catalog_counts=market['catalog_counts'],
            interpretation=market['interpretation'],
            scopes={name: scope['summary'] for name, scope in market['scopes'].items()}),
        identity_cook_boxes_extension=dict(report=COOK_OUTPUT.relative_to(CORE).as_posix(),
            summary=cook['summary'], interpretation=cook['interpretation'],
            scopes={name: scope['summary'] for name, scope in cook['scopes'].items()},
            remaining_gaps=cook['remaining_gaps']),
        fitting_lottery_extension=dict(report=FITTING_OUTPUT.relative_to(CORE).as_posix(),
            summary=fitting['summary'], interpretation=fitting['interpretation'],
            scopes={name: scope['summary'] for name, scope in fitting['scopes'].items()},
            remaining_gaps=fitting['remaining_gaps']),
        npc_shops_extension=dict(report=NPC_OUTPUT.relative_to(CORE).as_posix(),
            summary=npc['summary'], interpretation=npc['interpretation'],
            scopes={name: scope['summary'] for name, scope in npc['scopes'].items()},
            remaining_gaps=npc['remaining_gaps']),
        scopes=scopes, product_delivery_edges=product_edges, item_delivery_edges=used_edges,
        rules=used_rules, items=nodes,
        runtime_preflight_blocks=[row for row in blocked if row['source'] in all_reached],
        key_box_unsupported=boxes['unsupported'],
        summary=dict(current_direct_roots=len(roots(current)), all_catalog_direct_roots=len(roots(details)),
                     current_conditional_rule_closure=len(current_reached),
                     all_catalog_conditional_rule_closure=len(all_reached),
                     modeled_provider_count=len(providers),
                     explicitly_unexpanded_provider_groups=sum(row['status'] == 'not_expanded' for row in missing),
                     partially_expanded_provider_groups=sum(row['status'] == 'partially_expanded' for row in missing),
                     current_dependency_closure=market['scopes']['current_quote_supported']['reached_item_count'],
                     all_catalog_dependency_closure=market['scopes']['all_catalog_historical_root_contrast']['reached_item_count'],
                     market_current=market['scopes']['current_quote_supported']['summary']))
    return document, market, cook, fitting, npc


def verify(document):
    assert document['interpretation']['complete_reachability'] is False
    assert document['summary']['current_direct_roots'] == 1678
    assert document['summary']['all_catalog_direct_roots'] == 2031
    edges = document['item_delivery_edges']
    adjacency = defaultdict(list)
    for edge in edges:
        assert edge['rule_id'] in document['rules']
        adjacency[edge['source']].append(edge)
    assert len({edge['id'] for edge in edges}) == len(edges)
    for scope in document['scopes'].values():
        recomputed = closure(set(scope['root_templates']), adjacency, edges)
        for field, value in recomputed.items():
            assert value == scope[field], field
    assert all(edge['target'] in document['scopes']['all_catalog_historical_root_contrast']['reachable_items']
               for edge in edges)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    parser.add_argument('--market-output', type=Path, default=MARKET_OUTPUT)
    parser.add_argument('--cook-output', type=Path, default=COOK_OUTPUT)
    parser.add_argument('--fitting-output', type=Path, default=FITTING_OUTPUT)
    parser.add_argument('--npc-output', type=Path, default=NPC_OUTPUT)
    args = parser.parse_args()
    for output in (args.output, args.market_output, args.cook_output, args.fitting_output, args.npc_output):
        if output.exists():
            raise FileExistsError('保留已有产物；请先按协作约定备份，或指定系统临时输出: ' + str(output))
    evidence = SourceEvidence(args.output, args.market_output, args.cook_output, args.fitting_output, args.npc_output)
    sys.addaudithook(evidence.hook)
    document, market, cook, fitting, npc = build(evidence)
    verify(document)
    npc_payload = json.dumps(npc, ensure_ascii=False, indent=2) + '\n'
    npc_sha256 = hashlib.sha256(npc_payload.encode('utf8')).hexdigest()
    market['npc_shops_extension']['sha256'] = npc_sha256
    document['npc_shops_extension']['sha256'] = npc_sha256
    fitting_payload = json.dumps(fitting, ensure_ascii=False, indent=2) + '\n'
    fitting_sha256 = hashlib.sha256(fitting_payload.encode('utf8')).hexdigest()
    market['fitting_lottery_extension']['sha256'] = fitting_sha256
    document['fitting_lottery_extension']['sha256'] = fitting_sha256
    cook_payload = json.dumps(cook, ensure_ascii=False, indent=2) + '\n'
    cook_sha256 = hashlib.sha256(cook_payload.encode('utf8')).hexdigest()
    market['identity_cook_boxes_extension']['sha256'] = cook_sha256
    document['identity_cook_boxes_extension']['sha256'] = cook_sha256
    market_payload = json.dumps(market, ensure_ascii=False, indent=2) + '\n'
    document['market_exchange_extension']['sha256'] = hashlib.sha256(market_payload.encode('utf8')).hexdigest()
    payload = json.dumps(document, ensure_ascii=False, indent=2) + '\n'
    evidence.stable_hashes()
    evidence.writing_output = True
    with args.output.open('x', encoding='utf8', newline='\n') as stream:
        stream.write(payload)
    with args.market_output.open('x', encoding='utf8', newline='\n') as stream:
        stream.write(market_payload)
    with args.cook_output.open('x', encoding='utf8', newline='\n') as stream:
        stream.write(cook_payload)
    with args.fitting_output.open('x', encoding='utf8', newline='\n') as stream:
        stream.write(fitting_payload)
    with args.npc_output.open('x', encoding='utf8', newline='\n') as stream:
        stream.write(npc_payload)
    evidence.writing_output = False
    print(json.dumps({key: value for key, value in document['summary'].items() if key != 'market_current'}, ensure_ascii=False))
    print(json.dumps({name: {key: value for key, value in scope['summary'].items() if not isinstance(value, list)}
                      for name, scope in market['scopes'].items()}, ensure_ascii=False))
    print(str(args.output.resolve()))
    print(str(args.market_output.resolve()))
    print(str(args.cook_output.resolve()))
    print(str(args.fitting_output.resolve()))
    print(str(args.npc_output.resolve()))


if __name__ == '__main__':
    main()
