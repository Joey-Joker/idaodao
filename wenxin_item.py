"""Original stWenxin equipment extension and resource domains."""
from functools import cache
import json
from pathlib import Path
import struct
from original_bag_layout import MAX_ORDINARY_SLOTS


ROOT = Path(__file__).resolve().parent/'static/learning'
WIRE_SIZE = struct.calcsize('>7i')
COLLECTION_CONTAINER = 54
# The original client receives the collection size from the server in 6F5.
# Use the offline inventory's supported normal-equipment span here.
COLLECTION_SLOTS = MAX_ORDINARY_SLOTS


@cache
def item_rows():
    return json.loads((ROOT/'WenxinXilianItemTable_rows.json').read_bytes())


@cache
def realm_rows():
    return json.loads((ROOT/'WenxinXinjingTable_rows.json').read_bytes())


@cache
def realm_levels():
    return {int(row['id']):int(row['open_actor_level']) for row in realm_rows()}


@cache
def client_equip_realms():
    # 4D7A580 searches the installed table's item_id, then 362B9E0 returns xilian_pos.
    return {int(row['item_id']):int(row['xilian_pos']) for row in item_rows()}


@cache
def catalog():
    qualities = json.loads((ROOT/'WenxinXilianTable_rows.json').read_bytes())
    techniques = json.loads((ROOT/'WenxinXilianTejiTable_rows.json').read_bytes())
    equipment = {int(row[key]):(int(row['xilian_pos']),row['quality'],key=='item_id_has_teji')
                 for row in item_rows() for key in ('item_id','item_id_has_teji')}
    slots = {int(row['id']):tuple(frozenset(int(v) for v in row[f'slot{slot}_attr_id'].split(';') if v)
                                 for slot in range(1,5)) for row in realm_rows()}
    rates = {row['quality']:(int(row['addit_begin_prob']),int(row['addit_end_prob'])) for row in qualities}
    teji = {int(row['id']):(int(row['req_xinjing_id']),int(row['param1']),int(row['param2']))
            for row in techniques}
    return equipment,slots,rates,teji


@cache
def decompose_rules():
    common, = json.loads((ROOT/'WenxinCommTable_rows.json').read_bytes())
    ink_ids = tuple(int(common[name]) for name in ('decompose_reward_item_id','decompose_reward_bound_item_id'))
    yields = {}
    for row in item_rows():
        yields[int(row['item_id'])] = int(row['decompose_reward_num'])
        yields[int(row['item_id_has_teji'])] = int(row['decompose_reward_num_for_has_teji'])
    return ink_ids,yields


@cache
def fixed_identification_rules():
    chapters = {}
    for row in realm_rows():
        groups = [
            tuple(zip((int(v) for v in row[f'slot{slot}_attr_id'].split(';') if v),
                      (int(v) for v in row[f'slot{slot}_attr_prob'].split(';') if v),strict=True))
            for slot in range(1,5)
        ]
        if groups[0]!=groups[1] or groups[2]!=groups[3] or dict(groups[0]).keys() & dict(groups[2]).keys():
            raise ValueError('Original fixed Wenxin chapter pairs do not match')
        chapters[int(row['id'])]=tuple(dict(group) for group in (groups[0],groups[2]))

    rules={}
    for row in item_rows():
        if 'special_cost_item_id' not in row:
            continue
        realm=int(row['xilian_pos'])
        if int(row['cost_money_type'])!=0:
            raise ValueError('Fixed Wenxin identification currency must be silver')
        vectors=(map(int,row[field].split(';')) for field in
                 ('special_cost_item_id','special_addit_rate','special_teji_addit_rate'))
        for source,rate,bonus in zip(*vectors,strict=True):
            rules[source]=(realm,int(row['item_id']),rate,bonus,int(row['cost_money_num']))
    return rules,chapters


def validate_item(template_id, extension):
    if type(extension) is not dict or set(extension)!={'xinjing_id','attr_ids','teji_id','attr_rate'}:
        raise ValueError('Invalid 文心武学 extension fields')
    xinjing,attrs,teji_id,rate=(extension[k] for k in ('xinjing_id','attr_ids','teji_id','attr_rate'))
    if any(type(v) is not int for v in (xinjing,teji_id,rate)) or type(attrs) is not list or len(attrs)!=4:
        raise ValueError('Invalid 文心武学 extension types')
    equipment,slots,rates,teji=catalog()
    rule=equipment.get(template_id)
    # The installed tooltip reads the technique from stWenxin for the standard
    # template. Keep the older explicit technique templates readable as well.
    if rule is None or rule[0]!=xinjing or (rule[2] and not teji_id):
        raise ValueError('文心武学 template, 心境 and 特技 variant mismatch')
    low,high=rates[rule[1]]
    if not low<=rate<=high or any(type(attr) is not int or attr not in allowed for attr,allowed in zip(attrs,slots[xinjing])):
        raise ValueError('文心武学 chapter or attribute rate outside original domain')
    if teji_id:
        technique=teji.get(teji_id)
        if technique is None or technique[0]!=xinjing or technique[1] not in attrs:
            raise ValueError('文心武学 特技 must refer to one of its chapters')


def encode_item(template_id, extension):
    # 3927630 case 7 -> 39007A0, fields named by 3927410.
    validate_item(template_id,extension)
    return struct.pack('>7i',extension['xinjing_id'],*extension['attr_ids'],extension['teji_id'],extension['attr_rate'])


def plan_item_error(loadout,templates_by_guid,*,level=None):
    for page in loadout['pages']:
        for realm,guid in enumerate(page['guids'],1):
            if not guid:continue
            template_id=templates_by_guid.get(guid)
            if template_id is None:return -7822708
            if client_equip_realms().get(template_id)!=realm:return -7822710
            if level is not None and level<realm_levels()[realm]:return -7822706
    return 0


def without_owned_items(fusion,removed_guids):
    """Clear references from every plan when an instance leaves the collection."""
    loadout=fusion.get('loadout')
    if loadout is None:
        return fusion
    pages=[dict(name=page['name'],guids=[0 if guid in removed_guids else guid for guid in page['guids']])
           for page in loadout['pages']]
    return dict(fusion,loadout=dict(loadout,pages=pages))


def attribute_sources(loadout,collection,*,level):
    from additional_attributes import normalize
    if not loadout['pages']:
        return []
    items={item.guid:item for item in collection}
    techniques=catalog()[3]
    sources=[]
    for realm,guid in enumerate(loadout['pages'][loadout['active']]['guids'],1):
        if not guid or level<realm_levels()[realm]:
            continue
        extension=items[guid].wenxin
        rate=extension['attr_rate']/100
        technique=techniques.get(extension['teji_id'])
        for aid in extension['attr_ids']:
            scale=(rate,(100+technique[2])/100) if technique and technique[1]==aid else rate
            sources.append(normalize(aid,scale=scale,source_kind='wenxin_chapter'))
    return sources
