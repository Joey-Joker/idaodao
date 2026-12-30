"""将门派武功长说明绑定到该职业、经脉选项和原修饰行。"""


def physical_description(option, decorators, tails):
    group = str(option['iSkillDecoID'])
    meta = decorators['server_meta'][group]
    if (meta['career'], meta['knack_option_id']) != (option['eCareer'], option['iKnackID']):
        raise ValueError(f'诀要与职业或选项不符 {group}')
    rows = [dict(row_id=sid, tips=tails[str(sid)]['tail']['tips'], sources=tails[str(sid)]['sources'])
            for sid in decorators['groups'][group]]
    if (int(group) not in {r['row_id'] for r in rows} or not tails[group]['tail']['tips']
            or any(not row['sources'] for row in rows)):
        raise ValueError(f'缺少诀要原行或完整长说明 {group}')
    return dict(original_detailed=tails[group]['tail']['tips'], physical_description_rows=rows,
                description_authority='bound_physical_decorator_tail')
