"""Original pet propagation definitions and client eligibility; no settlement.

No random draw, offspring, cost deduction or parent mutation is performed here.
Native probability fields remain raw integers with deliberately unknown units.
"""
import copy
import hashlib
import struct
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path

from identity_hunting_pet_catalog import row as pet_resource

SOURCE_OFFSET = 1636265384
SOURCE_SIZE = 14739
SOURCE_SHA256 = '7cb45c26d0c29c77d734313aa78c48a7729fc92c4c573311c05e388f72477d41'
PATH = Path(__file__).resolve().parent / 'static/identity/pet_propagation_table_1636265384.xml'
MONEY_TYPE = 0  # Original MONEY_YINLIANG, not a combined wallet.
CAPABILITY_INDEX = 30  # ITAE_SELF_PROPATATION; hunter talent26, level1.
MAX_ORDINARY_SLOTS = 464  # Expanded ordinary bag; excludes special/tool region.
INTEGER_FIELDS = ('Id', 'iPet1ID', 'iPet2ID', 'iTwinsProb', 'iNewChildProb', 'iNewChildPetID', 'iCostMoney')


def _integer(value, minimum, maximum, label):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(label)
    return value


def parse_source(blob):
    """Accept only the complete retained original table, including its SHA."""
    if type(blob) is not bytes or len(blob) != SOURCE_SIZE or hashlib.sha256(blob).hexdigest() != SOURCE_SHA256:
        raise ValueError('original PetPropagationTable source SHA/size')
    # This table's sole schema annotation is not an XML attribute name.
    fixed = blob.replace(b' [XlsProp]="1"', b' XlsProp="1"')
    root = ET.fromstring(fixed)
    tables = root.findall('PetPropagationTable')
    if len(tables) != 1:
        raise ValueError('original propagation table identity')
    rows = []
    pairs = set()
    for node in tables[0].iter('m_vecPetPropagation'):
        if 'Id' not in node.attrib:
            continue
        attrs = dict(node.attrib)
        if set(attrs) - set(INTEGER_FIELDS) - {'szTwinsDesc'} or not set(INTEGER_FIELDS) <= set(attrs):
            raise ValueError('original propagation row fields')
        values = {k: int(attrs[k]) for k in INTEGER_FIELDS}
        for key, value in values.items():
            _integer(value, 0 if key not in ('Id', 'iPet1ID', 'iPet2ID') else 1, 2**31-1, key)
            if str(value) != attrs[key]:
                raise ValueError('original propagation canonical integer')
        pair = tuple(sorted((values['iPet1ID'], values['iPet2ID'])))
        if pair in pairs or values['Id'] != len(rows) + 1:
            raise ValueError('original propagation unique pair/order')
        pairs.add(pair)
        if values['Id'] > 1:
            a, b = (pet_resource(values[k]) for k in ('iPet1ID', 'iPet2ID'))
            if a['original']['eModelType'] != b['original']['eModelType']:
                raise ValueError('original propagation model join')
            pet_resource(values['iNewChildPetID'])
        rows.append(dict(values, original=attrs))
    if len(rows) != 73 or (rows[0]['iPet1ID'], rows[0]['iPet2ID'], rows[0]['iNewChildPetID']) != (1, 1, 0):
        raise ValueError('original propagation73/default row')
    return dict(schema='original-pet-propagation-definitions-v1', source=dict(offset=SOURCE_OFFSET,
        size=SOURCE_SIZE, sha256=SOURCE_SHA256), rows=rows, money_type=MONEY_TYPE,
        capability_index=CAPABILITY_INDEX, probability_denominator=None,
        offspring_fallback=None, inheritance_algorithm=None)


@lru_cache(maxsize=1)
def _catalog():
    return parse_source(PATH.read_bytes())


def catalog():
    return copy.deepcopy(_catalog())


def pair_definition(first_type, second_type):
    """18EA040: unordered template pair; first table row is fallback."""
    for value in (first_type, second_type):
        _integer(value, 1, 2**31-1, 'original pet template')
        pet_resource(value)
    pair = tuple(sorted((first_type, second_type)))
    rows = _catalog()['rows']
    chosen = next((r for r in rows if tuple(sorted((r['iPet1ID'], r['iPet2ID']))) == pair), rows[0])
    return dict(row=copy.deepcopy(chosen), matched=chosen is not rows[0], money_type=MONEY_TYPE,
                amount=chosen['iCostMoney'], source_sha256=SOURCE_SHA256)


def _f32(value):
    return struct.unpack('<f', struct.pack('<f', value))[0]


def life_fraction(pet, now):
    """18E9FA0, with caller-supplied server epoch seconds and binary32 math.

    Status bit5 set ignores frozen_time. Otherwise a positive frozen_time is
    the effective timestamp, not a duration to subtract from current time.
    This function does not change any stored birth/frozen fields.
    """
    if type(pet) is not dict or not {'birth_time', 'frozen_time', 'status_mask', 'type_id'} <= set(pet):
        raise ValueError('pet record')
    birth = _integer(pet['birth_time'], 0, 2**31-1, 'pet birth time')
    frozen = _integer(pet['frozen_time'], 0, 2**31-1, 'pet frozen time')
    mask = _integer(pet['status_mask'], 0, 2**32-1, 'pet status mask')
    now = _integer(now, 0, 2**31-1, 'server epoch seconds')
    resource = pet_resource(_integer(pet['type_id'], 1, 2**31-1, 'pet type'))['original']
    lifetime = int(resource['iLifeTime'])
    if not 0 < lifetime < 2**31 or birth + lifetime >= 2**32:
        raise ValueError('original pet lifetime bounds')
    effective = frozen if not mask & 32 and frozen > 0 else now
    if effective <= birth:
        return 0.0
    if effective > birth + lifetime:
        return 1.0
    return _f32(_f32(effective - birth) / _f32(lifetime))


def qualify_pair(owned, male_rid, female_rid, *, now, self_propagation,
                 free_bag_slots, silver_balance):
    """Read-only original eligibility quote, with explicit owner-owned map.

    The two reserved slots are ordinary item bag space for cage outputs,
    independent of owned pet capacity. Currency is exactly native money0.
    No cooldown, vitality/material cost or genetic outcome is invented.
    """
    if type(owned) is not dict or type(self_propagation) is not bool:
        raise ValueError('owned pet map/capability')
    if not self_propagation:
        raise ValueError('XYERR_PET_PROPAGATION_LIMITED')
    for rid in (male_rid, female_rid):
        _integer(rid, 1, 2**64-1, 'owned pet RID')
    if male_rid == female_rid:
        raise ValueError('distinct owned parents required')
    parents = []
    for rid, gender in ((male_rid, 0), (female_rid, 1)):
        pet = owned.get(str(rid))
        if type(pet) is not dict or type(pet.get('rid')) is not int or pet['rid'] != rid:
            raise ValueError('XYERR_PET_NOT_EXIST')
        if not {'type_id', 'gender', 'propagate_count', 'birth_time', 'frozen_time', 'status_mask'} <= set(pet):
            raise ValueError('complete original parent qualification fields required')
        if type(pet.get('gender')) is not int or pet['gender'] != gender:
            raise ValueError('XYERR_PET_PROPAGATION_GENDER')
        resource = pet_resource(pet['type_id'])['original']
        count = _integer(pet['propagate_count'], 0, 2**31-1, 'pet propagation count')
        if count >= int(resource['iPropagateNum']):
            raise ValueError('XYERR_PET_PROPAGATION_COUNT_LIMIT')
        percent = _f32(life_fraction(pet, now) * 100.0)
        if not int(resource['iChildPercent']) <= percent < int(resource['iAdultPercent']):
            raise ValueError('XYERR_PET_PROPAGATION_ADULT')
        parents.append((pet, resource, percent))
    if parents[0][1]['eModelType'] != parents[1][1]['eModelType']:
        raise ValueError('XYERR_PET_PROPAGATION_MODEL')
    if _integer(free_bag_slots, 0, MAX_ORDINARY_SLOTS, 'ordinary bag free slots') < 2:
        raise ValueError('XYERR_PET_PROPAGATION_BAG_LEFT')
    fee = pair_definition(parents[0][0]['type_id'], parents[1][0]['type_id'])
    if _integer(silver_balance, 0, 2**64-1, 'money0 silver balance') < fee['amount']:
        raise ValueError('XYERR_PET_PROPAGATION_MONEY')
    return dict(male_rid=male_rid, female_rid=female_rid, definition=fee,
                parent_life_percent=[p[2] for p in parents], reserved_item_slots=2,
                settlement_supported=False)
