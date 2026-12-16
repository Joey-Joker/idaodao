"""贵客礼原两轮奖池和IdentityEquip箭囊，沿用已有离线直入背包规则。"""
from copy import deepcopy
from functools import cache
from hashlib import sha256
from pathlib import Path
import json,struct

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'static/gifts/offline_legacy_tool_rewards_20261208.json'
SOURCE_SHA256='26e3997d41b0e4915112985a1aed46f44420f04d77a193108cf8c246c0cec278'


@cache
def resources():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:raise ValueError('Frozen original legacy tool gifts changed')
    data=json.loads(raw)
    if data['schema']!='offline-original-legacy-tool-rewards-v1':raise ValueError('Legacy tool gifts schema')
    return data


def apply_rules(doc):
    from gift_cached_random_rules import compile_cached
    from identity_tools import row as original_tool,policies as tool_policies
    from gift_decoded_cached_rules import LEGACY_TOOL_GIFT_POOLS
    data=resources()
    rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=deepcopy(data['items']);policies=deepcopy(data['policies'])
    for key,saved in data['tool_records'].items():
        tool=original_tool(int(key))
        if tool!=saved:raise ValueError('Original gift tool changed:'+key)
        raw=bytes.fromhex(tool['raw']);equipment=tool['equipment']
        uses=struct.unpack_from('<i',raw,0xbc)[0]
        if (equipment['positions']!=[2]or equipment['binding']!=1 or uses<=0
            or any(equipment[k]for k in ('expire_type','expire_duration','expire_type2','expire_duration2',
                'count_limit_id','ext_param_type','type_param','equip_ext_type'))):
            raise ValueError('Original permanent gift quiver policy changed')
        for offset in (0x1c8,0x1f8):
            begin,end,capacity=struct.unpack_from('<QQQ',raw,offset)
            if end!=begin or capacity<end:raise ValueError('Original gift quiver expiry schedule changed')
        if tool_policies()[int(key)].use_count!=uses:raise ValueError('Runtime gift tool use count changed')
        items[key]=dict(kind='equipment',source_table=tool['source_table'])
        policies[key]=dict(kind='equipment',binding=equipment['binding'],count_limit_id=0,
            expire_type=0,expire_duration=0,expire_type2=0,expire_duration2=0,expire_cron_bytes=0,expire_cron2_bytes=0)
    pools=deepcopy(data['pools'])
    for pool in pools.values():
        for parcel in pool['m_vecNpcDropParcels']:
            for group in parcel['m_vecNpcDropItemGroups']:
                reference=str(group['m_nItemListId'])
                if reference not in data['drop_item_lists']or group['m_vecNpcDropItems']:
                    raise ValueError('Original legacy gift reward reference changed')
                group['m_vecNpcDropItems']=data['drop_item_lists'][reference]
                group['m_nItemListId']=0
    audit=dict(item_policies=policies,npc_drop_client=dict(matches=[]))
    for key,row in data['sources'].items():
        if rows[key]!=row or row['other_effect']!=f'LuaActorUseRandomBox({LEGACY_TOOL_GIFT_POOLS[int(key)]})':
            raise ValueError('Original legacy gift source changed:'+key)
        rule=compile_cached(row,items,audit,decoded_pools={int(k):v for k,v in pools.items()},
                            restored_lifetimes=data['restored_lifetimes'])
        rule['policy']='Approved offline direct bag distribution; original single group, two weighted rounds, item counts, binding and cooldown retained. Root dispatch fields preserved in frozen original evidence.'
        doc['items'][key]=rule;doc['unsupported'].pop(key,None)
