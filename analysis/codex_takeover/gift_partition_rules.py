"""原羽林宫直接装备盒与仓储嘉奖礼；复用完整奖池和既有真实消费者。"""
from copy import deepcopy
from functools import cache
from hashlib import sha256
from pathlib import Path
import json
from gift_cached_random_rules import compile_cached,CLIENT_POLICY_SOURCE,CLIENT_POLICY_SHA256
from native_item_lifetime import rules as lifetimes

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'static/gifts/partition_box_resources_20261203.json'
SOURCE_SHA256='9e4d4ecd1418f3947784b728be9302f60105c2ef280cbce63803a322365fc630'
YULINGONG_POLICY=' Local Yulingong inventory policy: original destination 48 is stored in the existing ordinary inventory used by the local card and feather consumers; retain every original item, weight and binding. Dispatch mode 0 with one certain parcel uses its configured single weighted group; no NPC pickup is created.'

@cache
def resources():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:raise ValueError('Original partition box resources changed')
    return json.loads(raw)

def compile_original(row,items,audit,pool,restored):
    entry=resources()['items'][str(row['id'])]
    if row!=entry['row'] or pool!=resources()['pools'][str(entry['pool_id'])]:
        raise ValueError('Original partition box definition changed')
    source=row
    if entry['kind']=='yulingong_direct':
        row=dict(row,condition='',other_effect=f"LuaActorUseRandomBox({entry['pool_id']})")
    result=compile_cached(row,items,audit,decoded_pools={entry['pool_id']:pool},restored_lifetimes=restored)
    if entry['kind']=='yulingong_direct':
        result.update(script=source['other_effect'],condition=source['condition'])
        result['policy']+=YULINGONG_POLICY
    return result

def apply_rules(catalog):
    doc=resources();rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    raw=CLIENT_POLICY_SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=CLIENT_POLICY_SHA256:raise ValueError('Original partition item policies changed')
    audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    audit['item_policies']=json.loads(raw);audit['npc_drop_client']['matches']=[]
    restored=lifetimes()
    for key,entry in doc['items'].items():
        catalog['items'][key]=compile_original(rows[key],items,audit,doc['pools'][str(entry['pool_id'])],restored)
        catalog['unsupported'].pop(key,None)
