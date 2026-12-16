"""以原contains边界语义核对既有纯XY函数；不执行游戏代码。"""
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from identity_fishing_regions import contains_row

doc = json.loads((HERE / 'resources_force_area_catalog.json').read_text('utf-8'))
cases = []
for entry in doc['maps'].values():
    for row in entry['areas']:
        x, y = row['x'], row['y']
        points = [((x, y), True), ((x, y, -999999), True)]
        if row['shape'] == 'AREA_SHAPE_CIRCLE':
            r = row['radius']
            points.extend([((x+r-1, y), True), ((x+r, y), False),
                           ((x+r+1, y), False), ((x, y-r), False)])
        else:
            hx, hy = row['half_x'], row['half_y']
            points.extend([((x+hx, y), True), ((x, y-hy), True),
                           ((x+hx, y+hy), True), ((x+hx+1, y), False),
                           ((x, y-hy-1), False)])
        for point, expected in points:
            observed = contains_row(row, point)
            assert observed == expected, (row['area_id'], point, observed, expected)
            cases.append(dict(map_id=row['map_id'], area_id=row['area_id'],
                              position=point, expected=expected, observed=observed))
(HERE / 'resources_force_area_verification.json').write_text(
    json.dumps(dict(scope='Original saved-code formulas vs existing pure XY helper; no native execution',
                    cases=cases), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print('8原Area共%d个中心/Z忽略/边界/外侧用例通过。' % len(cases))
