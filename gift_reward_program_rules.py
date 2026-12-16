"""完整原奖励脚本的有限分支与原奖池组合；不执行Lua。"""
from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import re
import struct

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'static/gifts/offline_reward_program_20261207.json'
SOURCE_SHA256 = '0bdd1f761a4c5642addd3ef20ffe216fa7cd263f666b1cff4112c2e3d3b1ba9b'
MODE = 'offline_original_reward_program'
SPACE = re.compile(r'[\s;]*')
LEAF = re.compile(r'(?:AddGoods|LuaAddActorMoney|LuaActorUseRandomBox)\(\s*\d+\s*(?:,\s*\d+\s*)?(?:,\s*(?:true|false)\s*)?\)')
CONDITION = re.compile(r'CheckActorMinLevel\(\s*(\d+)\s*\)|GetActorCareer\(\)\s*==\s*(\d+)|ActorGenderIsMatching\(\s*([012])\s*\)|a\s*<=\s*(\d+)')
ASSIGN = re.compile(r'local\s+a\s*=\s*LuaRandomInt\(\s*([1-9]\d*)\s*\)\s*')


def parse(script):
    offset = 0

    def skip():
        nonlocal offset
        offset = SPACE.match(script, offset).end()

    def branch(keyword):
        nonlocal offset
        offset += len(keyword)
        skip()
        match = CONDITION.match(script, offset)
        if match is None:
            raise ValueError('unsupported_original_reward_predicate')
        index = next(i for i, value in enumerate(match.groups()) if value is not None)
        condition = dict(kind=('level', 'career', 'gender', 'ticket')[index], value=int(match[index + 1]))
        offset = match.end()
        skip()
        if not script.startswith('then', offset):
            raise ValueError('incomplete_original_reward_then')
        offset += 4
        yes = block()
        skip()
        if script.startswith('elseif', offset):
            no = [branch('elseif')]
        else:
            no = []
            if script.startswith('else', offset):
                offset += 4
                no = block()
                skip()
            if not script.startswith('end', offset):
                raise ValueError('incomplete_original_reward_end')
            offset += 3
        return dict(kind='branch', condition=condition, yes=yes, no=no)

    def block():
        nonlocal offset
        nodes = []
        while True:
            skip()
            if offset == len(script) or re.match(r'(?:elseif|else|end)\b', script[offset:]):
                return nodes
            if match := ASSIGN.match(script, offset):
                offset = match.end()
                skip()
                if not script.startswith('if', offset):
                    raise ValueError('original_reward_random_branch_missing')
                node = branch('if')
                def ticket_only(path):
                    for child in path:
                        if child['kind'] == 'branch':
                            if child['condition']['kind'] != 'ticket':
                                raise ValueError('mixed_original_reward_random_predicate')
                            ticket_only(child['yes'])
                            ticket_only(child['no'])
                ticket_only([node])
                if node['condition']['kind'] != 'ticket':
                    raise ValueError('original_reward_random_predicate_missing')
                nodes.append(dict(kind='random', size=int(match[1]), body=[node]))
            elif script.startswith('if', offset):
                node = branch('if')
                if node['condition']['kind'] == 'ticket':
                    raise ValueError('original_reward_ticket_without_draw')
                nodes.append(node)
            elif match := LEAF.match(script, offset):
                nodes.append(dict(kind='call', script=match[0]))
                offset = match.end()
            else:
                raise ValueError('unsupported_original_reward_statement:' + script[offset:offset + 100])

    nodes = block()
    skip()
    if offset != len(script) or not nodes:
        raise ValueError('incomplete_original_reward_program')
    return nodes


def compile_source(row, items, audit, pools, restored, limits, *, conditional_bindings):
    from gift_catalog import compile_row, reward_grants
    from gift_cached_random_rules import compile_cached, LIFETIME
    from gift_offline_controlled_rules import compile_source as compile_controlled
    from gift_simple_rules import MONEY, CAPPED_MONEY, gift_money_capacity, bound_silver_capacity, qingmei_capacity, langwen_smelt_capacity
    from timed_fashion_catalog import aliases

    policies = audit['item_policies']
    bindings = {int(key): value['binding'] for key, value in policies.items()}
    if row['extra_type'] != 0 or row['batch_max'] != 1:
        raise ValueError('unrecovered_original_reward_program_extra_or_batch')
    base = compile_row(dict(row, condition='', other_effect=f'AddGoods({row["id"]},1,true)'), items, bindings)
    base.update(mode=MODE, script=row['other_effect'], condition=row['condition'], batch_max=1,
        grants=[], wallet_grants=[], script_leaves=[], wallet_capacity_checks=[], cached_wallets=[])
    if row['condition']:
        condition = re.fullmatch(r'return JudgeActorFreeBag\((\d+)\)', row['condition'])
        money_condition = re.fullmatch(r'if not LuaCanAddActorMoney[(]6,([0-9]+),false[)] then LuaSendNotice[(]"([^"\n]+)"[)] return false else return true end', row['condition'])
        if condition is not None:
            base['required_free_slots'] = int(condition[1])
        elif money_condition is not None:
            base['wallet_capacity_checks'] = [dict(gift_money_capacity(audit['money_limits'], 6, int(money_condition[1])), notice=money_condition[2])]
        else:
            raise ValueError('unrecovered_original_reward_program_condition')
    program = parse(row['other_effect'])

    def compile_nodes(nodes):
        for node in nodes:
            if node['kind'] == 'branch':
                compile_nodes(node['yes'])
                compile_nodes(node['no'])
            elif node['kind'] == 'random':
                compile_nodes(node['body'])
            else:
                script = node.pop('script')
                part = dict(row, condition='', other_effect=script)
                call = re.fullmatch(r'LuaActorUseRandomBox\(\s*(\d+)\s*\)', script)
                if call:
                    pid = int(call[1])
                    controlled = any(group['m_nDropCtrlId'] or any(n['m_nIndepDropCtrlId'] for n in group['m_vecNpcDropItems'])
                        for parcel in pools[pid]['m_vecNpcDropParcels'] for group in parcel['m_vecNpcDropItemGroups'])
                    if controlled:
                        leaf = compile_controlled(part, items, audit, pools, restored, limits, conditional_bindings=conditional_bindings)
                    else:
                        leaf = compile_cached(part, items, audit, decoded_pools=pools, restored_lifetimes=restored,
                            restored_use_limits=limits, allow_random_counts=True,
                            conditional_bindings=conditional_bindings, additional_money_types=(5, 11, 17))
                else:
                    leaf = compile_row(dict(part, other_effect=script if script.startswith('AddGoods(') else f'AddGoods({row["id"]},1,true)'), items, bindings)
                    leaf.update(mode='native_simple_rewards', wallet_grants=[], batch_max=1)
                    if script.startswith('LuaAddActorMoney('):
                        match = re.fullmatch(r'LuaAddActorMoney\(\s*(\d+)\s*,\s*([1-9]\d*)\s*(?:,\s*(true|false)\s*)?\)', script)
                        if match is None:
                            raise ValueError('unrecovered_original_reward_money_call')
                        money, count = int(match[1]), int(match[2])
                        if money not in (0, 1, 2, 3, 5, 6, 9, 11, 12, 13, 14, 15, 16, 17, 19, 21, 23, 35):
                            raise ValueError('unrecovered_original_reward_money_type:' + str(money))
                        if match[3] == 'false' and money != 6:
                            raise ValueError('unrecovered_original_reward_money_flag')
                        currency = 'native_money_14' if money == 14 else 'dangjian' if money == 5 else 'score' if money == 3 else 'native_money_11' if money == 11 else MONEY[money] if money in MONEY else CAPPED_MONEY[money][0]
                        leaf.update(grants=[], wallet_grants=[dict(currency=currency, count=count)])
                        if money in (3, 5):
                            offset = 0x68 if money == 3 else 0x78
                            if any(struct.unpack_from('<q', bytes.fromhex(r['raw_hex']), offset)[0] for r in audit['money_limits']):
                                raise ValueError('original_reward_unlimited_currency_changed')
                        elif money == 1:
                            leaf['wallet_capacity_checks'] = [bound_silver_capacity(audit['money_limits'])]
                        elif money == 14:
                            caps = {struct.unpack_from('<q', bytes.fromhex(row['raw_hex']), 0xc0)[0] for row in audit['money_limits']}
                            if [row['level'] for row in audit['money_limits']] != list(range(1, 201)) or len(caps) != 1 or min(caps) <= 0:
                                raise ValueError('unrecovered_original_reward_money14_capacity')
                            leaf['wallet_capacity_checks'] = [dict(currency=currency, required=0, maximum=next(iter(caps)), min_level=1, max_level=200)]
                        elif money in CAPPED_MONEY or money == 11:
                            leaf['wallet_capacity_checks'] = [gift_money_capacity(audit['money_limits'], money)]
                        elif money == 15:
                            leaf['wallet_capacity_checks'] = [qingmei_capacity(audit['money_limits'])]
                        elif money == 19:
                            leaf['wallet_capacity_checks'] = [langwen_smelt_capacity(audit['money_limits'])]
                node.update(kind='leaf', index=len(base['script_leaves']))
                base['script_leaves'].append(leaf)

    compile_nodes(program)
    base['reward_program'] = program
    for leaf in base['script_leaves']:
        base['cached_wallets'].extend(leaf.get('wallet_grants', []))
        base['cached_wallets'].extend(leaf.get('cached_wallets', []))
        for check in leaf.get('wallet_capacity_checks', []):
            if check['required']:
                raise ValueError('unrecovered_original_reward_branch_capacity_predicate')
            if check not in base['wallet_capacity_checks']:
                base['wallet_capacity_checks'].append(check)
    required = {str(row['id']), *(str(g['template_id']) for leaf in base['script_leaves'] for g in reward_grants(leaf))}
    timed = aliases()
    fields = LIFETIME[:-1]
    for key in required:
        policy = policies[key]
        lifetime = {field: policy[field] for field in fields}
        if any(lifetime.values()) and lifetime != restored.get(key):
            compatibility = timed.get(key)
            if (compatibility is None or policy['expire_type'] != 3 or policy['expire_duration'] != compatibility['duration']
                    or any(policy[f] for f in ('expire_type2', 'expire_duration2', 'expire_cron_bytes', 'expire_cron2_bytes'))):
                raise ValueError('unrecovered_original_reward_program_lifetime:' + key)
        if policy['count_limit_id'] and limits.get(int(key)) != policy['count_limit_id']:
            raise ValueError('unrecovered_original_reward_program_count_limit:' + key)
    base['offline_program_policy'] = 'approved646-complete-original-reward-program-v1'
    base['original_server_equivalence'] = False
    return base


def draw(row, role, progress, randbelow, *, equipped=()):
    from gift_cached_random_rules import draw_cached
    from gift_local_control_rules import MODE as CONTROL_MODE, draw as draw_controlled
    planned, outcomes, wallets = [], [], []

    def execute(nodes, ticket=None):
        for node in nodes:
            kind = node['kind']
            if kind == 'branch':
                condition = node['condition']
                value = condition['value']
                if condition['kind'] == 'level':
                    passed = role['level'] >= value
                elif condition['kind'] == 'career':
                    passed = role['career'] == value
                elif condition['kind'] == 'gender':
                    passed = int.from_bytes(bytes.fromhex(role['model'])[:4], 'big') == value
                else:
                    passed = ticket <= value
                execute(node['yes'] if passed else node['no'], ticket)
            elif kind == 'random':
                selected = randbelow(node['size'])
                outcomes.append(dict(script_random_size=node['size'], ticket=selected))
                execute(node['body'], selected)
            else:
                leaf = row['script_leaves'][node['index']]
                if leaf.get('original_pool_preflight'):
                    from gift_equipped_reward_rules import prepare_original_pools
                    leaf, pool_outcomes = prepare_original_pools(leaf, equipped, randbelow)
                    outcomes.extend(pool_outcomes)
                if leaf['mode'] == CONTROL_MODE:
                    goods, rolls, money = draw_controlled(leaf, 1, progress, randbelow)
                elif leaf['mode'] == 'native_cached_random':
                    goods, rolls, money = draw_cached(leaf, randbelow, include_wallets=True)
                else:
                    goods, rolls, money = [(g, 1) for g in leaf['grants']], [], []
                planned.extend(goods)
                outcomes.extend(rolls)
                wallets.extend(money)
                wallets.extend(leaf['wallet_grants'])
    execute(row['reward_program'])
    return planned, outcomes, wallets


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('Frozen original reward program resources changed')
    return json.loads(raw)


def apply_rules(catalog):
    from gift_cached_random_rules import LIFETIME
    from gift_inventory_rules import resources as inventory_resources
    from native_item_lifetime import rules as lifetime_rules, registered_source_lifetimes
    data = resources()
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    for key, frozen in data['policies'].items():
        if policies[key] != frozen:
            raise ValueError('Original reward program item policy changed:' + key)
        if key not in items:
            items[key] = dict(kind=frozen['kind'])
    audit = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())
    audit.update(item_policies=policies, npc_drop_client=dict(matches=[]))
    if audit['money_limits'] != data['money_limits']:
        raise ValueError('Original reward program money limits changed')
    pools = {int(key): deepcopy(entry['pool']) for key, entry in data['pools'].items()}
    for pool in pools.values():
        pool.update(is_limitplay=0, m_enDispatchMode=0, m_fDispatchParam1=1, m_fDispatchParam2=1, m_bNeedCheckPickCondion=False)
        for parcel in pool['m_vecNpcDropParcels']:
            if parcel['m_eDurationType'] == 1:
                parcel['m_eDurationType'] = 0
            for group in parcel['m_vecNpcDropItemGroups']:
                if group['m_nItemListId']:
                    if group['m_vecNpcDropItems']:
                        raise ValueError('Mixed original reward program item references')
                    group['m_vecNpcDropItems'] = data['drop_item_lists'][str(group['m_nItemListId'])]
                    group['m_nItemListId'] = 0
    restored = {key: {field: value[field] or 0 for field in LIFETIME[:-1]} for key, value in lifetime_rules().items()}
    limits = dict(inventory_resources()['item_use_limits'])
    limits.update({key: value['id'] for key, value in registered_source_lifetimes()['item_use_limits'].items()})
    limits = {int(key): value for key, value in limits.items()}
    bindings = {int(key): value for key, value in data['conditional_bindings'].items()}
    compiled = {}
    for key, entry in data['sources'].items():
        if rows[key] != entry['row']:
            raise ValueError('Original reward program source changed:' + key)
        rule = compile_source(rows[key], items, audit, pools, restored, limits, conditional_bindings=bindings)
        if rule != entry['expected_rule']:
            raise ValueError('Original reward program compiled contract changed:' + key)
        compiled[key] = rule

    # 同心礼盒没有开盒脚本。离线沿用七夕同心礼的分级奖池，期限仍按同心礼盒判定。
    row, policy = rows['2400098'], policies['2400098']
    if (row != dict(rows['1000757'], id=2400098, name='同心礼盒', min_level=30,
                    other_effect='', explain=row['explain'])
            or policy['binding'] != 2 or any(policy[field] for field in LIFETIME)):
        raise ValueError('同心礼盒的使用条件、绑定或期限发生变化')
    tongxin = deepcopy(compiled['1000757'])
    for part in (tongxin, *tongxin['script_leaves']):
        part.update(id=row['id'], name=row['name'], min_level=row['min_level'], max_level=row['max_level'],
                    binding=policy['binding'], cooldown_ms=round(row['cooldown']), batch_max=row['batch_max'])
    tongxin.update(script=row['other_effect'], offline_program_policy='tongxin-2400098-from-1000757-v1')
    compiled['2400098'] = tongxin

    if compiled.keys() & catalog['items'].keys():
        raise ValueError('Original reward program source already registered')
    catalog['items'].update(compiled)
    for key in compiled:
        catalog['unsupported'].pop(key, None)
