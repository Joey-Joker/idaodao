"""Xinfa reset using the original per-stage pill and paid ranks."""

import copy

import xinfa_catalog as catalog
from jingmai_catalog import node_tables
from xinfa_nodes import full_current_topology, selected_topology, topology
from xinfa_protocol import bag_update, reset_response
from xinfa_skills import cost_rows, metadata


def quote(progress, request):
    position = request['position']
    row = progress.get('bag', {}).get(str(position))
    if row is None:
        raise ValueError('该位置没有已收藏的心法')

    heart = row['id']
    cycle = row.get('cycle', 0)
    quality = catalog.definition(heart)['m_eQuality']
    awake_level = row.get('awake_level', 0)
    if row.get('is_awake', 0):
        raise ValueError('处于高阶突破状态，不可重置')
    if quality not in ('ITEM_QUALITY_3', 'ITEM_QUALITY_4', 'ITEM_QUALITY_5'):
        raise ValueError('该心法所需重置道具尚未核验')
    if cycle > 9 or progress.get('reset_cd', 0) > 0:
        raise ValueError('心法突破层数或重置冷却未满足原规则')

    rule = catalog.cycle_row(heart, cycle)
    pill = catalog.integer(rule, 'm_nResetItemID')
    count = catalog.integer(rule, 'm_nResetItemNum')
    if pill not in (150301, 150302) or count != 1:
        raise ValueError('该心法缺少已核验的原重置道具配置')

    # Current client checks breakthrough, node, or skill progress before opening reset.
    nodes = row.get('node_levels', {})
    skills = row.get('skills', [])
    if not cycle and not nodes and not skills:
        raise ValueError('心法尚无可重置的突破、穴位或技能')
    for stage in range(cycle):
        if not full_current_topology(dict(row, cycle=stage, is_awake=0)):
            raise ValueError('旧存档缺少已突破层数的完整穴位记录')

    current = selected_topology(row)
    allowed = {selected_topology(dict(row, cycle=stage, is_awake=0)) for stage in range(cycle + 1)}
    grants = []
    for stage in range(1, awake_level + 1):
        awakening = catalog.awakening_row(heart, level=stage)
        if awakening is None or catalog.integer(awakening, 'm_nCycle') > cycle:
            raise ValueError('旧存档中的已完成觉醒层数无效')
        completed = dict(row, cycle=catalog.integer(awakening, 'm_nCycle') - 1,
                         is_awake=1, awake_level=stage - 1)
        if not full_current_topology(completed):
            raise ValueError('旧存档缺少已完成觉醒层的穴位记录')
        allowed.add(selected_topology(completed))
        grants.extend(dict(item, flags=1) for item in catalog.awakening_materials(awakening))
    levels = node_tables()[0]
    active = {}
    paid_nodes = 0
    for key, rank in nodes.items():
        board, node = map(int, key.split(':'))
        place = topology().get((board, node))
        if board not in allowed or place is None or place.get('m_eTopologyType') != 'AcupointTopology_Normal':
            raise ValueError('心法旧穴位或砭石消耗尚未核验')
        group = catalog.integer(place, 'm_nAcupointGroup')
        if type(rank) is not int or rank <= 0 or (group, rank) not in levels:
            raise ValueError('心法穴位的已付等级无效')
        paid_nodes += sum(catalog.integer(levels[group, i], 'm_nExp') for i in range(1, rank + 1))
        if board == current:
            active[node] = rank
    if active != {entry['position']: entry['level'] for entry in row.get('active', [])}:
        raise ValueError('心法当前穴位与已付记录不一致')

    original_skills = {catalog.integer(entry, 'm_nSkillID') for entry in catalog.rows('XinFaSkillTable')
                       if catalog.integer(entry, 'm_nXinFaID') == heart
                       and catalog.integer(entry, 'm_nAwakeLevel') <= awake_level
                       and catalog.integer(entry, 'm_nXinFaCycle') <= cycle}
    identities = metadata()
    by_rank = {(identities[s].group_id, identities[s].level): s for s in original_skills}
    paid_skills = 0
    groups = set()
    for skill in skills:
        if skill not in original_skills:
            raise ValueError('心法已有技能的原费用尚未核验')
        entry = identities[skill]
        if entry.group_id in groups:
            raise ValueError('心法已有技能的等级记录重复')
        groups.add(entry.group_id)
        for rank in range(1, entry.level + 1):
            prior = by_rank.get((entry.group_id, rank))
            if prior is None:
                raise ValueError('心法已有技能缺少前置等级费用')
            paid_skills += cost_rows()[prior]['cost_xiuwei']

    # Legacy 459D spends xiuwei for level and within-level experience.
    catalog.remaining_to_cap(row)
    paid_exp = catalog.cumulative_cost(heart, row.get('level', 0)) + row.get('exp', 0)
    previous = progress.get('reset_xiuwei', 0)
    if type(previous) is not int or previous < 0:
        raise ValueError('心法返还修为余额无效')
    balance = previous + paid_nodes + paid_skills + paid_exp
    if balance >= 2**64:
        raise ValueError('心法返还修为超出原生余额范围')

    state = copy.deepcopy(progress)
    reset = state['bag'][str(position)]
    reset.update(level=0, exp=0, cycle=0, node_levels={}, active=[], skills=[], is_awake=0, awake_level=0)
    if awake_level:
        from xinfa_potential import total_standard_potential
        # Already-awakened hearts return their achieved potential as spendable points.
        reset.update(primary=[0]*8, primary_levels=[0]*8, primary_exp=[0]*8,
                     peiyang_value=total_standard_potential(row))
    state['reset_xiuwei'] = balance
    return dict(progress=state, costs={}, materials=[{'template_id': pill, 'count': count}],
                grants=grants, skills=[], notifications=[bag_update(position, reset, 0)],
                response=reset_response(position, balance),
                source={'pill': pill, 'paid_nodes': paid_nodes, 'paid_skills': paid_skills,
                        'paid_exp': paid_exp})
