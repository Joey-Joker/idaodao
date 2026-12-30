"""补齐神池礼包的原装备绑定枚举，仍走完整固定礼包校验。"""
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import struct

from gift_catalog import compile_row

ROOT=Path(__file__).resolve().parent
CAPTURE=ROOT/'static/fitting_lottery/reward_use_combined_bindings.json'
LIFETIME=('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes',
          'expire_cron2_bytes','count_limit_id','ext_param_type','type_param',
          'extra_effect_type','extra_effect_param','trade_limit_time')


@lru_cache(maxsize=1)
def rules(source_sha):
    source=ROOT/'static/feature_resources/runtime_20261030_150404/items.jsonl'
    raw=source.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=source_sha:raise ValueError('神池礼包原物品快照不一致')
    events=[json.loads(line)['payload']for line in raw.splitlines()]
    done=[e for e in events if e.get('kind')=='gift_resource_done']
    if len(done)!=1 or done[0]['errors']:raise ValueError('神池礼包源快照未完成')
    bindings={r['id']:r['binding']for e in events if e.get('kind')=='gift_item_binding_rows'for r in e['rows']}
    rows={str(r['id']):r for e in events if e.get('kind')=='gift_item_rows'for r in e['rows']}
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    captured=json.loads(CAPTURE.read_bytes())
    if captured['schema']!='tianya-fitting-reward-use-bindings-v1' or not captured['read_only'] or captured['missing']:
        raise ValueError('神池原装备绑定资料不完整')
    for key,policy in captured['item_policies'].items():
        data=bytes.fromhex(policy['raw_hex'])
        if (len(data)!=0x6e8 or hashlib.sha256(data).hexdigest()!=policy['raw_sha256'] or
            struct.unpack_from('<I',data)[0]!=int(key) or struct.unpack_from('<i',data,0x98)[0]!=policy['binding']):
            raise ValueError('神池装备绑定原行不一致')
        if policy['binding']not in (0,1,2)or any(policy[name]for name in LIFETIME):
            raise ValueError('神池装备包含未恢复的绑定或扩展规则')
        bindings[int(key)]=policy['binding']
    compiled={}
    for key,record in captured['source_boxes'].items():
        row=rows[key]
        if row['other_effect']!=record['script']:raise ValueError('神池礼包原脚本不一致')
        compiled[key]=compile_row(row,items,bindings)
    return compiled


def apply_fitting_rules(doc):
    for key,row in rules(doc['source_sha256']).items():
        if key in doc['items']:continue
        if doc['unsupported'][key]['reason']!='unknown_reward_binding':
            raise ValueError('神池礼包拒绝原因已改变：'+key)
        doc['items'][key]=row
        del doc['unsupported'][key]
