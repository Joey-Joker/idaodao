"""Typed access to the extracted original partner progression tables."""
import json
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESOURCE_DIR = HERE / 'static' / 'companions'

TABLE_FILES = {
    'partners': 'PartnerTable_0_rows.json',
    'advanced_partners': 'PartnerAdvancedTable_0_rows.json',
    'params': 'PartnerParamTable_0_rows.json',
    'groups': 'PartnerGroupTable_0_rows.json',
    'experience': 'PartnerExpTable_0_rows.json',
    'experience_items': 'PartnerExpChipTable_0_rows.json',
    'qualities': 'PartnerQualityTable_0_rows.json',
    'skills': 'PartnerSkillTable_0_rows.json',
    'attributes': 'PartnerAttriTable_0_rows.json',
    'advancement': 'PartnerAdvTable_0_rows.json',
    'attribute_transfer': 'PartnerAttrTransTable_0_rows.json',
    'favor': 'PartnerFavorTable_0_rows.json',
    'favor_items': 'PartnerFavorItemTable_0_rows.json',
    'together': 'PartnerTogetherTable_0_rows.json',
    'dispatch': 'PartnerDispatchTable_0_rows.json',
    'equipment': 'PartnerEquipTable_0_rows.json',
    'equipment_forge': 'PartnerEquipForgeTable_0_rows.json',
    'equipment_guarantee': 'PartnerEquipBaoDiTable_0_rows.json',
    'equipment_prob': 'PartnerEquipProbTable_0_rows.json',
    'promote': 'PartnerPromoteTable_0_rows.json',
    'change_comm': 'PartnerChangeCommTable_0_rows.json',
}


@lru_cache(maxsize=1)
def tables():
    result = {}
    for name, filename in TABLE_FILES.items():
        rows = json.loads((RESOURCE_DIR / filename).read_text(encoding='utf-8'))
        result[name] = tuple(row for row in rows if row['tag'] not in ('NewObj', 'GameObj'))
    return result


def _index(table, key):
    result = {}
    for row in tables()[table]:
        value = int(row[key])
        if value in result:
            raise ValueError(f'duplicate partner resource key: {table}.{key}={value}')
        result[value] = row
    return result


@lru_cache(maxsize=1)
def partners():
    return _index('partners', 'id')


@lru_cache(maxsize=1)
def advanced_partners():
    return _index('advanced_partners', 'id')


@lru_cache(maxsize=1)
def experience_items():
    return _index('experience_items', 'item_id')


@lru_cache(maxsize=1)
def dispatches():
    return _index('dispatch', 'nId')


@lru_cache(maxsize=1)
def equipment():
    return _index('equipment', 'nId')


@lru_cache(maxsize=1)
def equipment_forge():
    return _index('equipment_forge', 'nId')


@lru_cache(maxsize=1)
def equipment_guarantees():
    return _index('equipment_guarantee', 'nId')


@lru_cache(maxsize=1)
def experience_levels():
    result = {}
    for row in tables()['experience']:
        key = (int(row['exp_id']), int(row['level']))
        if key in result:
            raise ValueError(f'duplicate partner experience row: {key}')
        result[key] = int(row['exp'])
    return result


@lru_cache(maxsize=1)
def advancement_rows():
    result = {}
    for row in tables()['advancement']:
        key = (int(row['levelupcfg']), int(row['level']), int(row['progress']))
        if key in result:
            raise ValueError(f'duplicate partner advancement row: {key}')
        result[key] = row
    return result


@lru_cache(maxsize=1)
def favor_stages():
    result = {}
    for row in tables()['favor']:
        key = (int(row['favor_set_id']), int(row['index']))
        if key in result:
            raise ValueError(f'duplicate partner favor row: {key}')
        result[key] = row
    return result


@lru_cache(maxsize=1)
def favor_items():
    return _index('favor_items', 'nId')


@lru_cache(maxsize=1)
def together():
    return _index('together', 'id')
