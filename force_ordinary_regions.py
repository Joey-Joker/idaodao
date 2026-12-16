"""普通Quest使用原AreaCfg几何；地图图标和NPC距离不代替区域。"""
from functools import lru_cache
import json
from pathlib import Path

from identity_fishing_regions import contains_row


@lru_cache(maxsize=1)
def catalog():
    root = Path(__file__).resolve().parent / 'static/calendar'
    result = json.loads((root / 'resources_force_area_catalog.json').read_text('utf-8'))
    for entity_id in (2430014, 30502130, 30502124, 30120268, 30120271, 30120260, 30502117, 30502111, 30120253, 30502112, 30502114, 30120216, 2430013, 2430003, 2430008, 2430011, 2430007, 30502128, 30502110, 30120273, 30120240, 30120278, 30120276, 30502123, 30502133):  # 共用接取区只合并一次。
        entity = json.loads((root / f'resources_force_entity_{entity_id}_catalog.json').read_text('utf-8'))
        result['maps'][str(entity['map_id'])]['areas'].append(entity['accept_area'])
    return result


def contains(map_id, area_id, position):
    # 当前服务仅处理无私有位面的原world；调用方保证plane0。
    # 原2459350..2459384对PlayerXY作cvttss2si后调用Area.contains。
    xy = (int(position[0]), int(position[1]))
    world = catalog()['maps'].get(str(map_id))
    return bool(world) and any(row['area_id'] == area_id and contains_row(row, xy) for row in world['areas'])
