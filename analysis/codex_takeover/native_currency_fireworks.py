"""获批离线规则V1：本人修为与提交后的庆典视觉，不执行战斗技能。"""


def compile_rule(row, items, bindings, limits, visual):
    from gift_simple_rules import compile_xiuwei

    expected = {2400123: (331015, 10000), 2400124: (331016, 30000),
                2400239: (331127, 10000)}
    skill, amount = expected[row['id']]
    if (row['skill'] != skill or visual['skill_id'] != skill or visual['xiuwei'] != amount
            or row['condition'] != f'return LuaCanAddActorXiuwei({amount})'
            or row['other_effect'] != f'LuaAddActorXiuwei({amount})'
            or row['batch_max'] != 1):
        raise ValueError('Approved currency firework definition changed')
    # 只在获批本地规则中拆开原技能与裸return条件；原字段仍完整冻结/保留。
    rule = compile_xiuwei(dict(row, skill=0, condition=''), items, bindings, limits)
    rule.update(condition=row['condition'], currency_firework=visual)
    return rule


def prepare(actor, rule):
    from skill_protocol import build_cast_visual_probe

    visual = rule['currency_firework']
    return [build_cast_visual_probe(visual['skill_id'], actor, 0,
                                   routine=visual['routine'], target=actor)]
