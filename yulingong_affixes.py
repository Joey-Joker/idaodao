"""羽林宫本地规则：挑战次数、实物洗炼与可执行的 NPC 词缀。

本地费用为首次 19201×1，随后 19202×1，仅消费普通背包中
expire_time == 0 的永久材料；限时材料即使尚未到期也不参与本地洗炼。
数量权重按 1..6 条解释；全零权重取一条，品质按原 AffixNum 映射。
只抽取 apply_npc_row 能实际落实数值的怪物词缀，保留原相对权重；
无词缀组的统领借用同路线首个词缀组。这些是本地政策，不是原服规则。
修改接口使用调用方/Bacon 已初始化的 local，仅修改 nodes 和 State.items；
不提交、不读写存档。主线程应在建怪前对基础 row 调用一次 apply_npc_row；
apply_npc_stats 是已有 CombatStats 的替代入口，不与 row 入口重复叠加。
"""
from dataclasses import replace
from fractions import Fraction
import random

from native_items import NormalItem
from yulingong_catalog import challenge_node, resources


# Buff ID 来自 runtime；百分比为显式本地数值实现，客户端加 Buff 不代替计算。
_NPC_EFFECTS = {
    780120: {'hit_rate': 10}, 780121: {'hit_rate': 8},
    780122: {'hit_rate': 12}, 780123: {'hit_rate': 14},
    780130: {'fengmang_defense': 10}, 780131: {'fengmang_defense': 8},
    780132: {'fengmang_defense': 12},
    780140: {'attack': 10}, 780141: {'attack': 8}, 780142: {'attack': 12},
    780190: {'hp': 10}, 780191: {'hp': 8},
    780192: {'hp': 12}, 780193: {'hp': 14},
    780200: {'crit_damage': 10}, 780201: {'crit_damage': 8},
    780202: {'crit_damage': 12}, 780203: {'crit_damage': 14},
    780110: {'crit_rate': 10}, 780111: {'crit_rate': 8},
    780112: {'crit_rate': 12}, 780230: {'attack': 15},
    982101: {'defense': 20}, 982202: {'hp': 10},
    982203: {'attack': 5}, 982215: {'hp': 50, 'defense': 50},
    982220: {'hp': 50, 'defense': 50},
    982227: {'hp': 100, 'attack': 100, 'defense': 100},
}
_NODE_FIELDS = {'attempts', 'refreshes', 'quality', 'affixes'}
_INT32_MAX = 2**31 - 1


def _node_key(node_id):
    if type(node_id) is not int or str(node_id) not in resources()['node_catalog']:
        raise ValueError('本地羽林宫节点不存在')
    return str(node_id)


def _affix_rows(affix_ids):
    if type(affix_ids) not in (list, tuple) or len(affix_ids) > 40:
        raise ValueError('本地羽林宫词缀必须为至多40项的整数列表')
    definitions = resources()['affix_catalog']['definitions']
    rows = []
    for affix in affix_ids:
        if type(affix) is not int or str(affix) not in definitions:
            raise ValueError('本地羽林宫词缀ID错误')
        rows.append(definitions[str(affix)])
    return rows


def validate_nodes(nodes):
    if type(nodes) is not dict:
        raise ValueError('本地羽林宫节点记录必须为字典')
    for key, record in nodes.items():
        if type(key) is not str or key not in resources()['node_catalog']:
            raise ValueError('本地羽林宫节点键错误')
        if type(record) is not dict or record.keys() != _NODE_FIELDS:
            raise ValueError('本地羽林宫节点记录字段错误')
        for name in ('attempts', 'refreshes', 'quality'):
            if type(record[name]) is not int or record[name] < 0:
                raise ValueError('本地羽林宫节点计数和品质必须为自然整数')
        if record['attempts'] > _INT32_MAX or record['refreshes'] > _INT32_MAX:
            raise ValueError('本地羽林宫节点计数超出int32上限')
        if record['quality'] > 4:
            raise ValueError('本地羽林宫节点品质超出0..4')
        if type(record['affixes']) is not list:
            raise ValueError('本地羽林宫节点词缀必须为列表')
        _affix_rows(record['affixes'])


def node_info(travel, node_id):
    key = _node_key(node_id)
    nodes = travel.get('yulingong', {}).get('local', {}).get('nodes', {})
    record = nodes.get(key)
    if record is None:
        return dict(attempts=0, quality=0, affixes=[])
    return dict(attempts=record['attempts'], quality=record['quality'],
                affixes=list(record['affixes']))


def _nodes(travel):
    progress = travel['yulingong']
    if 'local' not in progress:
        raise ValueError('请先初始化羽林宫本地进度 local')
    return progress['local']['nodes']


def admitted(proposed, node_id, training):
    info = node_info(proposed.travel, node_id)
    if training:
        return info
    nodes = _nodes(proposed.travel)
    key = str(node_id)
    record = nodes.get(key, dict(refreshes=0, **info))
    if record['attempts'] >= _INT32_MAX:
        raise ValueError('本地羽林宫挑战次数已达int32上限')
    nodes[key] = dict(record, attempts=record['attempts'] + 1,
                      affixes=list(record['affixes']))
    return node_info(proposed.travel, node_id)


def npc_buffs(affix_ids):
    """只返回怪物词缀的 Buff；排除玩家 Buff/属性/数量类型，去重保序。"""
    return tuple(dict.fromkeys(int(row['BuffId']) for row in _affix_rows(affix_ids)
                              if row['Type'] == 'E_MAP_AFFIX_MONSTER_BUFF'))


def _modifiers(affix_ids):
    result = {}
    for buff in npc_buffs(affix_ids):
        for name, percent in _NPC_EFFECTS.get(buff, {}).items():
            factor = Fraction(percent, 100)
            if name in ('hit_rate', 'crit_rate'):
                result[name] = result.get(name, 0) + factor
            else:
                result[name] = result.get(name, 1) * (1 + factor)
    return result


def apply_npc_stats(stats, affix_ids):
    """返回真实 CombatStats 副本；命中/会心本地按百分点相加，其余相乘。"""
    mods = _modifiers(affix_ids)
    values = {}
    for name in ('external_attack', 'internal_attack'):
        if 'attack' in mods:
            values[name] = tuple(float(value * mods['attack']) for value in getattr(stats, name))
    for name, modifier in (('external_defense', 'defense'), ('internal_defense', 'defense'),
                           ('fengmang_defense', 'fengmang_defense'), ('crit_damage', 'crit_damage')):
        if modifier in mods:
            values[name] = float(getattr(stats, name) * mods[modifier])
    for name in ('hit_rate', 'crit_rate'):
        if name in mods:
            values[name] = float(getattr(stats, name) + mods[name])
    return replace(stats, **values)


def apply_npc_row(row, affix_ids):
    """建怪前对基础 row 调用一次：同时落实血量/战斗属性及出生 Buff。"""
    mods = _modifiers(affix_ids)
    attrs = dict(row['original_definition']['attributes'])
    result = dict(row, original_definition=dict(row['original_definition'], attributes=attrs))
    fields = {'attack': ('nWAIGONG_ATK_MIN', 'nWAIGONG_ATK_MAX',
                         'nNEIGONG_ATK_MIN', 'nNEIGONG_ATK_MAX'),
              'defense': ('nWAIGONG_DEF', 'nNEIGONG_DEF'),
              'fengmang_defense': ('nFENGMANG_DEF',), 'crit_damage': ('fCriticalHitTimes',)}
    for modifier, names in fields.items():
        if modifier in mods:
            for name in names:
                default = 1.5 if name == 'fCriticalHitTimes' else 0
                attrs[name] = str(float(Fraction(str(attrs.get(name, default))) * mods[modifier]))
    for name, field, default in (('hit_rate', 'fHitRate', 1), ('crit_rate', 'fCriticalHitRate', 0)):
        if name in mods:
            attrs[field] = str(float(Fraction(str(attrs.get(field, default))) + mods[name]))
    if 'hp' in mods:
        result['max_hp'] = min(2**31 - 1, int(row['max_hp'] * mods['hp']))
        attrs['nMAX_HP'] = str(result['max_hp'])
    result['node_buffs'] = tuple(dict.fromkeys((*row.get('node_buffs', ()), *npc_buffs(affix_ids))))
    return result


def _compatible(left, right):
    a, b = left['MutuallyExclusiveGroupId'], right['MutuallyExclusiveGroupId']
    return ((a == '0' or a != b)
            and a not in right.get('MutuallyExclusiveGroupList', '').split(';')
            and b not in left.get('MutuallyExclusiveGroupList', '').split(';'))


def _roll(node, route_id, refreshes, previous):
    catalog = resources()
    group_id = node.get('AffixGroupId')
    if not group_id:
        group_id = next(catalog['node_catalog'][str(n)]['AffixGroupId']
                        for n in catalog['level_nodes'][str(route_id)]
                        if n and catalog['node_catalog'][str(n)].get('AffixGroupId'))
    definitions = catalog['affix_catalog']['definitions']
    pool = [(int(row['affix_id']), row['weight'])
            for row in catalog['affix_catalog']['groups'][group_id]['weighted_affixes']
            if row['weight'] > 0
            and definitions[row['affix_id']]['Type'] == 'E_MAP_AFFIX_MONSTER_BUFF'
            and int(definitions[row['affix_id']]['BuffId']) in _NPC_EFFECTS]
    if not pool:
        raise ValueError('该节点没有可执行的本地怪物词缀候选')
    rng = random.Random(f'local-yulingong-affixes-v1:{node["Id"]}:{refreshes}')
    weights = [int(value) for value in node.get('AffixNumWeight', '0').split(';') if value]
    count = rng.choices(range(1, len(weights) + 1), weights=weights)[0] if any(weights) else 1
    selected = []
    remaining = list(pool)
    for _ in range(min(count, 40)):
        if not remaining:
            break
        affix = rng.choices([a for a, _ in remaining], weights=[w for _, w in remaining])[0]
        selected.append(affix)
        remaining = [(a, w) for a, w in remaining if a != affix
                     and _compatible(definitions[str(a)], definitions[str(affix)])]
    if set(selected) == set(previous):
        choices = [(a, w) for a, w in pool if a not in selected
                   and all(_compatible(definitions[str(a)], definitions[str(b)]) for b in selected[:-1])]
        if not choices:
            raise ValueError('该节点没有不同的本地刷新结果')
        selected[-1] = rng.choices([a for a, _ in choices], weights=[w for _, w in choices])[0]
    quality = next(int(key) - 1 for key, row in catalog['node_qualities'].items()
                   if len(selected) in [int(value) for value in row['AffixNum'].split(';')])
    return quality, sorted(selected)


def recon(proposed, req):
    """req 使用 decode 后的一基 camp_pos/node_pos；所有检查通过后才扣物品。"""
    progress = proposed.travel['yulingong']
    cycle = progress.get('local', {}).get('cycles', {}).get(str(req['level']))
    selected = challenge_node(req['level'], req['camp_pos'], req['node_pos'], progress['cleared_nodes'],
                              round_nodes=cycle['cleared_nodes'] if cycle is not None else None)
    if selected is None:
        raise ValueError('该羽林宫节点尚未解锁或缺少场景')
    node, _ = selected
    nodes = _nodes(proposed.travel)
    key = node['Id']
    record = nodes.get(key, dict(attempts=0, refreshes=0, quality=0, affixes=[]))
    if record['refreshes'] >= _INT32_MAX:
        raise ValueError('本地羽林宫刷新次数已达int32上限')
    template = 19201 if record['refreshes'] == 0 else 19202
    candidates = [(index, item) for index, item in enumerate(proposed.items)
                  if type(item) is NormalItem and item.template_id == template
                  and item.container == 2 and item.subtype == 0 and item.expire_time == 0]
    if not candidates:
        raise ValueError(f'本地词缀刷新需要背包永久道具 {template}×1')
    quality, affixes = _roll(node, req['level'], record['refreshes'] + 1, record['affixes'])
    index, item = min(candidates, key=lambda pair: (not bool(pair[1].flags & 1), pair[1].position, pair[1].guid))
    if item.count == 1:
        del proposed.items[index]
    else:
        proposed.items[index] = replace(item, count=item.count - 1)
    nodes[key] = dict(record, refreshes=record['refreshes'] + 1, quality=quality, affixes=affixes)
    return node_info(proposed.travel, int(key))
