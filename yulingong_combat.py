"""羽林宫本地基础战斗规则；在 yulingong_affixes.apply_npc_row 之前调用。

等级 L：四项内外攻均缺失或为零时，补外功下限 2L、上限 3L，内功保持原样；
HP 为 0/1/100 时补为 20L，同步 row.max_hp 与 nMAX_HP，其余 HP 保留。
1/100 是当前 runtime 战斗模板的全部占位值；非零攻击通道不追加、不覆盖。
这是明确的本地可玩规则：150级为300..450外攻、3000HP。
量级参考静态130级五毒基础HP10390、外攻435/内攻230，及10940首领HP9406。
仅处理 runtime 编队及震木首领布点中的模板；捕捉树灵2692001/2保持原样。
只返回行与属性字典的副本，不修改资源、存档或提交事务。
"""
from functools import cache

from yulingong_catalog import resources


_ATTACK_FIELDS = ('nWAIGONG_ATK_MIN', 'nWAIGONG_ATK_MAX',
                  'nNEIGONG_ATK_MIN', 'nNEIGONG_ATK_MAX')


@cache
def _battle_templates():
    catalog = resources()
    templates = {member['template_id']
                 for route in catalog['maps'].values()
                 for scene in route.values()
                 for group in scene.get('groups', ())
                 for member in group['templates'] if member['rate'] > 0}
    templates.update(point['template_id']
                     for event in catalog['wood_events'].values()
                     for point in event['points'].values()
                     if point['template_id'] == 2692003)
    return frozenset(templates)


def apply_npc_row(row):
    result = dict(row)
    if row['template_id'] in (2692001, 2692002) or row['template_id'] not in _battle_templates():
        return result
    attrs = dict(row['original_definition']['attributes'])
    result['original_definition'] = dict(row['original_definition'], attributes=attrs)
    level = row['level']
    if not any(float(attrs.get(name, 0)) for name in _ATTACK_FIELDS):
        attrs['nWAIGONG_ATK_MIN'] = str(2 * level)
        attrs['nWAIGONG_ATK_MAX'] = str(3 * level)
    if row['max_hp'] in (0, 1, 100):
        result['max_hp'] = 20 * level
        attrs['nMAX_HP'] = str(result['max_hp'])
    return result
