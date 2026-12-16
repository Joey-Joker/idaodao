"""完整原IsBoundItem分支；高功力分支只比较历史最高功力。"""
import re


def compile_source(row, items, audit, pools, restored, use_limits, *, conditional_bindings):
    from gift_cached_random_rules import compile_cached
    from gift_offline_controlled_rules import compile_source as compile_controlled

    text = ' '.join(row['other_effect'].split())
    outer = re.fullmatch(r'if IsBoundItem\(\) then (.+) else (LuaActorUseRandomBox\(\d+\)) end', text)
    if outer is None:
        raise ValueError('Original source-binding gift branches changed')

    def leaf(script):
        match = re.fullmatch(r'LuaActorUseRandomBox\((\d+)\)', script)
        if match is None:
            raise ValueError('Original source-binding pool call changed')
        original = pools[int(match[1])]
        controlled = any(g['m_nDropCtrlId'] or any(n['m_nIndepDropCtrlId'] for n in g['m_vecNpcDropItems'])
                         for p in original['m_vecNpcDropParcels'] for g in p['m_vecNpcDropItemGroups'])
        part = dict(row, other_effect=script)
        if controlled:
            rule = compile_controlled(part, items, audit, pools, restored, use_limits,
                                      conditional_bindings=conditional_bindings)
        else:
            rule = compile_cached(part, items, audit, decoded_pools=pools, restored_lifetimes=restored,
                restored_use_limits=use_limits, allow_random_counts=True, conditional_bindings=conditional_bindings,
                additional_money_types=(5, 11, 17))
        rule['script'] = row['other_effect']
        return rule

    unbound = leaf(outer[2])
    power = re.fullmatch(r'if LuaActorGetHighestGongli\(\)\s*>=\s*(\d+) then '
        r'(LuaActorUseRandomBox\(\d+\)) else (LuaActorUseRandomBox\(\d+\)) end', outer[1])
    if power is None:
        bound = leaf(outer[1])
    else:
        branches = [leaf(power[2]), leaf(power[3])]
        bound = dict(branches[0], power_gate=dict(highest_gongli_minimum=int(power[1]),
            comparison='>=', kind='branch_script'), power_variants=branches)
    return dict(unbound, source_bound_variants=[unbound, bound])
