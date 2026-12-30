"""Original nearby deed exchange and its fixed material boxes."""
from functools import cache
import hashlib
import json
from math import radians
from pathlib import Path


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'static/mall/house_deed_exchange_original_20261120.json'
SOURCE_SHA256 = 'cd5ea7b720fb55229a7318a0cf134dfcc6a932ff9e2288d4fd7573d76862f7d7'
SHOP = 4039
NPC = 10104703
FUNCTION = 1010470303
BUILD_HELP = 1010470301
BUILD_FUNCTION = 1010470302


@cache
def original():
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('Original house deed exchange has changed')
    return json.loads(raw)


def add_world_npcs(catalog):
    from static.dungeons.build_all_entry_world import merge_world_catalog

    data = original()
    service = data['service']
    building = dict(id=BUILD_FUNCTION, attributes=dict(
        service['attributes'], iId=str(BUILD_FUNCTION), szMemo='建造房屋', szTitle='建造房屋',
        iIcon_idx='2', iFunc_type='135'),
        arrays=dict(service['arrays'], func_params=[0] * 4))
    help_node = dict(id=BUILD_HELP, attributes=dict(
        building['attributes'], iId=str(BUILD_HELP), szMemo='查看房屋建造规则', szTitle='查看房屋建造规则',
        iText_idx='801', iFunc_type='0'),
        arrays=dict(building['arrays'], child_idx=[BUILD_FUNCTION] + [0] * 9))
    roots = [BUILD_HELP, BUILD_FUNCTION, FUNCTION]
    binding = dict(unconditional_roots=roots, unconditional_leaves=[BUILD_FUNCTION, FUNCTION],
                   nodes={str(node['id']): dict(tree=node) for node in (help_node, building, service)})
    worlds = {}
    for key, row in data['points'].items():
        map_id = int(key)
        point = dict(row['point'])
        if 'direction_degrees' in point:
            point['heading'] = radians(point.pop('direction_degrees'))
        worlds[map_id] = (dict(map_id=map_id, npcs=[point], definitions={str(NPC): data['npc']}),
                          dict(npcs={str(NPC): binding}))
    return merge_world_catalog(catalog, worlds)


def add_shop(catalog):
    data = original()
    shelves = {}
    for row in data['shelves']:
        shelf = row['dwID']
        costs = [dict(money_type=row['nMoneyType1'], cost_param1=row['nCost1Param1'],
                      price_param1=[], cost_range=0, cost_param2=row['nCost1Param2Array'])]
        costs += [dict(money_type=0, cost_param1=0, price_param1=[], cost_range=0, cost_param2=[]) for _ in range(2)]
        shelves[str(shelf)] = dict(shelf_id=shelf, item_id=row['dwItemID'], item_name=row['szName'],
            shop_ids=row['dwShopIDArray'], quantity_per_unit=row['nPackNum'],
            condition_blockers=[], costs=costs, source=dict(bound=int(row['bBound']), limited=False,
                personal_limit=0, combine_limit=False, reference_price=0, suit_subitems=[], time_limit_condition=0))
    return dict(catalog, shops={**catalog['shops'], str(SHOP): data['shop']},
                shelves={**catalog['shelves'], **shelves})


def apply_gift_rules(catalog):
    from gift_catalog import compile_row

    data = original()
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    bindings = {int(tid): flag for tid, flag in data['box_bindings'].items()}
    for key, script in data['box_scripts'].items():
        row = rows[key]
        if row['other_effect'] != script or row['batch_max'] != 1:
            raise ValueError('Original house deed material box has changed')
        catalog['items'][key] = compile_row(row, items, bindings)
        catalog['unsupported'].pop(key, None)
