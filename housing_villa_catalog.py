"""桃源原始土地目录与竞拍参数；住宅地块和公摊地块分别索引。"""

from functools import cache
from hashlib import sha256
import json
from pathlib import Path


SOURCE = Path(__file__).with_name('static') / 'mall/villa_original_catalog_20261128.json'
MAP = 260007
PLANE = 517315
MATERIAL_SAVE_VERSION = 273
CRAFT_SAVE_VERSION = 274


@cache
def original():
    data = json.loads(SOURCE.read_bytes())
    if data['LandResTable']['sha256'] != 'b7ab0c3fdb796a92a5926d4218ea615e09ca92e9ed3a2fc158e5a2f6d1575b11':
        raise ValueError('别业原始土地目录不符')
    return data


@cache
def lands():
    return {int(row['iLandID']): row for row in original()['LandResTable']['rows']}


@cache
def private_lands():
    return {tid: row for tid, row in lands().items() if row.get('bIsShared') != 'TRUE'}


@cache
def bid_terms():
    row, = original()['VillaBidTable']['rows']
    return {key: (int(value) if value.isdecimal() else value) for key, value in row.items()}


@cache
def transfer_terms():
    source = SOURCE.with_name('villa_transfer_rules_20261128.json')
    table = json.loads(source.read_bytes())['VillaTransferTable']
    if table['sha256'] != '279f14738d8a69c8d2410e296a5ab41ca86de2935afbb9da50123d2f83808342':
        raise ValueError('别业原始转让配置不符')
    row, = table['rows']
    return {key: int(value) for key, value in row.items()}


def increments():
    row = bid_terms()
    return tuple(zip(*(map(int, row[name].split(';')) for name in
                       ('iBidPriceFrom', 'iBidPriceTo', 'iBidPriceMinInc'))))


@cache
def furniture():
    source = SOURCE.with_name('villa_furniture_original_20261128.json')
    return {int(tid): row for tid, row in json.loads(source.read_bytes())['rows'].items()}


def furniture_material(tid):
    return int(furniture().get(tid, {}).get('iBindEntityId', 0)) or tid


@cache
def levels():
    table = original()['VillaLevelTable']
    if table['sha256'] != 'd31cb85affa0dc8ee7c3dd4ceab596187dc5fbdc0b7a9b4195387140c862275b':
        raise ValueError('别业原始等级表不符')
    return {int(row['iLevel']): {key: int(value) for key, value in row.items()}
            for row in table['rows']}


@cache
def variant_materials():
    return frozenset(int(row['iBindEntityId']) for row in furniture().values()
                     if int(row.get('iBindEntityId', 0)))


@cache
def level_materials():
    return frozenset(tid for tid, row in furniture().items()
                     if row.get('eUnlockType') == 'E_UNLOCK_VILLA_LEVEL'
                     and row.get('bShow') != 'FALSE'
                     and 'E_GET_MANUFACTURE' in row.get('eGroupGetType', '').split(';')
                     and not int(row.get('iBindEntityId', 0)))


@cache
def bag_furniture():
    return {int(row['iItemRewardId']): tid for tid, row in furniture().items()
            if int(row.get('iItemRewardId', 0))}


@cache
def union_patterns():
    source = SOURCE.with_name('villa_union_shapes_original_20261201.json').read_bytes()
    if sha256(source).hexdigest() != '1583657aee9d903b8adafa23063aa84181ba01cdc4b5fa597a0e58efdcdd3515':
        raise ValueError('别业原始共建形状表不符')
    return {tuple(sorted(row['slots'])): row['pattern_type'] for row in json.loads(source)['patterns']}


def local_lands():
    # 土地 RID 由本地服务分配，四坊各一条线；不冒用旧宅的 RID 位域。
    return {0x7300000000000000 | grand << 32 | tid: (grand, 1, tid)
            for grand in range(4) for tid in private_lands()}


@cache
def local_areas():
    return {0x7300000000000000 | grand << 32 | tid: (grand, 1, tid)
            for grand in range(4) for tid in lands()}


@cache
def shared_slots():
    source = SOURCE.with_name('villa_shared_slots_original_20261202.json').read_bytes()
    if sha256(source).hexdigest() != '2cfe48eb235591db1df9d40d5a323ff6210e15d553e00b872ee7b442f1be3a88':
        raise ValueError('别业原始公摊关联表不符')
    return {row['shared_slot']: tuple(row['required_slots']) for row in json.loads(source)['rows']}


@cache
def shared_private_slots():
    required = shared_slots()
    def expand(slot):
        return (slot,) if slot not in required else tuple(private for near in required[slot] for private in expand(near))
    return {slot: tuple(sorted(set(expand(slot)))) for slot in required}
