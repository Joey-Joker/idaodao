"""用户确认的离线普通武学鉴定概率；章节和产物沿用原表。"""
from functools import cache
import json

from wenxin_item import ROOT, catalog, fixed_identification_rules, item_rows


POLICY = 'offline-wenxin-weighted-identification-v1'
# 基础、中等、优秀、稀有、满属性；各档内按整数等概率。
RATE_WEIGHTS = (5000, 3000, 1500, 450, 50)
RATE_BANDS = {
    'ITEM_QUALITY_2': ((5, 8), (9, 11), (12, 13), (14, 14), (15, 15)),
    'ITEM_QUALITY_3': ((16, 20), (21, 24), (25, 27), (28, 29), (30, 30)),
    'ITEM_QUALITY_4': ((31, 35), (36, 39), (40, 42), (43, 44), (45, 45)),
    'ITEM_QUALITY_5': ((46, 50), (51, 54), (55, 57), (58, 59), (60, 60)),
    'ITEM_QUALITY_6': ((61, 74), (75, 86), (87, 94), (95, 99), (100, 100)),
}
# None 表示无特技；原表 QUALITY_NONE 则是有 20%/25% 加成的普通特技。
TECHNIQUE_TIERS = (None, 'WENXIN_TEJI_QUALITY_NONE', 'WENXIN_TEJI_QUALITY_ZI',
                   'WENXIN_TEJI_QUALITY_JIN', 'WENXIN_TEJI_QUALITY_CHENG')
TECHNIQUE_WEIGHTS = (7500, 1500, 700, 250, 50)


@cache
def rules():
    result = {}
    for row in item_rows():
        if int(row['cost_money_type']) != 0:
            raise ValueError('普通文心鉴定费用必须使用银两')
        # 与固定鉴定共用费用契约；None 表示属性比例和特技须随机生成。
        result[int(row['cost_item_id'])] = (int(row['xilian_pos']), int(row['item_id']),
                                           None, None, int(row['cost_money_num']))
    return result


@cache
def techniques():
    groups = {}
    for row in json.loads((ROOT / 'WenxinXilianTejiTable_rows.json').read_bytes()):
        key = (int(row['req_xinjing_id']), row['teji_quality'])
        groups.setdefault(key, []).append((int(row['id']), int(row['param1'])))
    return groups


def draw(template, rng):
    realm, quality, _ = catalog()[0][template]
    first, second = fixed_identification_rules()[1][realm]
    attrs = [*rng.choices(tuple(first), weights=tuple(first.values()), k=2),
             *rng.choices(tuple(second), weights=tuple(second.values()), k=2)]
    low_high, = rng.choices(RATE_BANDS[quality], weights=RATE_WEIGHTS)
    rate = rng.randint(*low_high)
    tier, = rng.choices(TECHNIQUE_TIERS, weights=TECHNIQUE_WEIGHTS)
    technique = 0 if tier is None else rng.choice([tid for tid, attr in techniques()[realm, tier]
                                                 if attr in attrs])
    return dict(xinjing_id=realm, attr_ids=attrs, teji_id=technique, attr_rate=rate)
