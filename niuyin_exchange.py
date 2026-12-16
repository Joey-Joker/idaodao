"""Original event ornament sale rewards and the associated voucher shop."""
from functools import cache
import json
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'static/mall/niuyin_waist_sale_original_contract_20261119.json'
SHOP, COIN = 4247, 1801390
WAIST = frozenset((8102638, 8102640, 8102642, 8102644, 8102646, 8102726, 8102728))
FIXED_GIFTS = (1001530, 1001543, 1001544, 1801049, 1801055)


@cache
def original():
    doc = json.loads(SOURCE.read_bytes())
    rows = doc['original_equipment']['rows']
    if (doc['schema'] != 'tianya-niuyin-sale-original-contract-v1' or set(map(int, rows)) != WAIST
            or any(int(key) != row['dwStringID'] or
                   (row['bSellAble'], row['nSellMoneyType'], row['nSellCost'], row['nSellItem'], row['nSellItemNum'])
                   != (True, 2, 0, COIN, 5) for key, row in rows.items())):
        raise ValueError('Original Niuyin equipment sale rules changed')
    return doc


@cache
def market_rows():
    source = original()['npc_shop']
    if source['id'] != SHOP or len(source['rows']) != 20:
        raise ValueError('Unexpected original Niuyin coin shop')
    raw = (ROOT / 'static/mall/Data_Table_ShopTable_ShopTable.xml').read_bytes()
    attributes, = (dict(node.attrib) for node in ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp')).iter('mShops')
                   if node.get('dwShopID') == str(SHOP))
    shelves = {}
    simple = {'ShopGoodsLabelID', '_offset', '_size', 'bBound', 'dwID', 'dwItemID', 'dwShopIDArray',
              'eShopFilterType', 'nCost1Param1', 'nCost1Param2Array', 'nMoneyType1', 'nPackNum', 'nPersonalLimit',
              'nSortOrder', 'szName'}
    for row in source['rows']:
        sid = row['dwID']
        if (str(sid) in shelves or any(value for key, value in row.items() if key not in simple)
                or row['dwShopIDArray'] != [SHOP] or row['nMoneyType1'] != 7 or row['nCost1Param2Array'] != [COIN]
                or row['bBound'] is not True or row['nPackNum'] != 1 or row['nPersonalLimit'] < 1):
            raise ValueError(f'Unexpected original Niuyin shelf {sid}')
        costs = [dict(money_type=row[f'nMoneyType{i}'], cost_param1=row[f'nCost{i}Param1'],
                      price_param1=row[f'nPrice{i}Param1Array'], cost_range=row[f'nCost{i}Range'],
                      cost_param2=row[f'nCost{i}Param2Array']) for i in (1, 2, 3)]
        shelves[str(sid)] = dict(shelf_id=sid, item_id=row['dwItemID'], item_name=row['szName'],
            quantity_per_unit=row['nPackNum'], costs=costs, condition_blockers=[],
            source=dict(shop_ids=row['dwShopIDArray'], bound=int(row['bBound']), limited=int(row['bLimit']),
                        personal_limit=row['nPersonalLimit'], combine_limit=int(row['isCombineLimit']),
                        reference_price=int(row['bReferencePrice']), suit_subitems=row['szSuitSubItemIDsArray'],
                        time_limit_condition=row['timeLimitCondition'], teji=[row['nTeJi1'], row['nTeJi2']],
                        max_buy_num=row['nMaxBuyNum'], buy_condition=row['buyCondition']))
    ordered = sorted(source['rows'], key=lambda row: row['nSortOrder'])
    return dict(shop_id=SHOP, attributes=attributes, shelf_ids=[row['dwID'] for row in ordered]), shelves


def apply_gift_rules(doc):
    from gift_catalog import compile_row, parse_fixed
    from gift_weighted_rules import LIFETIME
    from select_gift_catalog import compile_select

    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    for tid in FIXED_GIFTS:
        key = str(tid)
        row = rows[key]
        keys = {key, *(str(grant['template_id']) for grant in parse_fixed(row['other_effect']))}
        if row['batch_max'] != 1 or any(policies[key][field] for key in keys for field in LIFETIME):
            raise ValueError('Original Niuyin exchange gift has an additional restriction')
        doc['items'][key] = compile_row(row, items, {int(key): policies[key]['binding'] for key in keys})
        doc['unsupported'].pop(key, None)
    choice = '1801392'
    resources = json.loads((ROOT / 'static/gifts/choice_bag_resources_20261101_103857.json').read_bytes())
    doc['items'][choice] = compile_select(rows[choice], items, resources)
    doc['unsupported'].pop(choice, None)
