"""伙伴装备词缀；已恢复静态Buff采用穿戴期间生效的离线约定。"""
from decimal import Decimal
from functools import cache
import json

import native_partner_catalog as catalog


# 原Buff26623186 PersistFunc: ModifyProperty(DmgEnhanceLvl, Add, 680), MaxStack=1。
PERSISTENT_BUFF_ATTRIBUTES = {26623186: ('dmg_enhance_lvl', Decimal(680))}


@cache
def equipment_accessories():
    return {int(row['iID']): row for row in json.loads(
        (catalog.RESOURCE_DIR / 'accessory_resources.json').read_text(encoding='utf-8'))['rows'] if 'iID' in row}


def pool_accessory_ids(pool_id):
    if not pool_id:
        return []
    from native_lingshi_catalog import tables, original_pool
    pool = next(r for r in tables()['RandomPoolTable'] if int(r['iPoolId']) == pool_id)
    selected = sorted(original_pool(pool_id), key=lambda pair: -pair[1])[:int(pool['iOutputNum'])]
    return [accessory_id for accessory_id, _ in selected]


def special_accessory_ids(template_id):
    template = catalog.equipment()[template_id]
    return [accessory_id for field in ('nAdvanAccessRandomPoolId', 'nExpedAccessRandomPoolId')
            for accessory_id in pool_accessory_ids(int(template.get(field, '0')))
            if '已失效' not in equipment_accessories()[accessory_id]['szName']]


def worn_effect_attributes(partner_id, equipment):
    """离线穿戴期投影：只作用于穿戴者，同Buff最多一层，不累计运行状态。"""
    buff_ids = {int(equipment_accessories()[accessory_id].get('nBuffIdAdd', '0'))
                for item in equipment if item['partner_id'] == partner_id
                for accessory_id in special_accessory_ids(item['template_id'])}
    attributes = {}
    for buff_id in buff_ids & PERSISTENT_BUFF_ATTRIBUTES.keys():
        name, amount = PERSISTENT_BUFF_ATTRIBUTES[buff_id]
        attributes[name] = attributes.get(name, Decimal(0)) + amount
    return attributes


def apply_damage_enhance(damage, partner_stats, target_level):
    """消费伙伴破伤总值，沿用离线伤害分母；调用方负责取整及HP下限。"""
    return damage * (1 + partner_stats.get('dmg_enhance_lvl', 0) / (200 + 40 * target_level))
