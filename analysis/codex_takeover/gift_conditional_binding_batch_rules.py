"""冻结礼包的原等级分支和绑银容量条件；不决定动态绑定替代政策。"""
import re

from gift_cached_random_rules import compile_cached
from gift_simple_rules import bound_silver_capacity

BRANCH = re.compile(r'(if|elseif)\s+CheckActorMinLevel\(\s*(\d+)\s*\)\s+then\s+LuaActorUseRandomBox\(\s*(\d+)\s*\)\s*;?\s*')


def compile_source(row, items, audit, pools, restored, limits, *, conditional_bindings):
    options = dict(decoded_pools=pools, restored_lifetimes=restored,
        restored_use_limits=limits, allow_random_counts=True,
        conditional_bindings=conditional_bindings, additional_money_types=(5, 11, 17))
    if row['condition']:
        condition = re.fullmatch(r'return LuaCanAddActorMoney\(1,(\d+)\)', row['condition'])
        if condition is None:
            raise ValueError('Unsupported frozen gift condition')
        required = int(condition[1])
        rule = compile_cached(dict(row, condition=''), items, audit, **options)
        checks = rule.setdefault('wallet_capacity_checks', [])
        checks[:] = [check for check in checks if check['currency'] != 'bound_silver']
        checks.append(bound_silver_capacity(audit['money_limits'], required))
        rule['condition'] = row['condition']
        return rule
    script = row['other_effect']
    start = re.search(r'\bif\s+CheckActorMinLevel\(', script)
    if start is None:
        return compile_cached(row, items, audit, **options)
    prefix, offset = script[:start.start()], start.start()
    maximum, variants = 255, []
    while match := BRANCH.match(script, offset):
        keyword, minimum, pool_id = match.groups()
        minimum = int(minimum)
        if keyword != ('if' if not variants else 'elseif') or not 1 <= minimum <= maximum:
            raise ValueError('Unsupported frozen gift level branch order')
        rule = compile_cached(dict(row, other_effect=prefix + f'LuaActorUseRandomBox({pool_id})'),
            items, audit, **options)
        rule['script'] = script
        variants.append(dict(min_level=minimum, max_level=maximum, rule=rule))
        maximum, offset = minimum - 1, match.end()
    if not variants or re.fullmatch(r'end\s*;?\s*', script[offset:]) is None:
        raise ValueError('Unsupported frozen gift level branch suffix')
    if maximum >= 0:
        rule = compile_cached(dict(row, other_effect=prefix), items, audit, **options)
        rule['script'] = script
        variants.append(dict(min_level=0, max_level=maximum, rule=rule))
    return dict(variants[-1]['rule'], level_variants=variants)
