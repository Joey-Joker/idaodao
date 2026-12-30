"""原沐月宝盒的可重复绑定点券领取；不扩展未知负UseNum道具。"""
from pathlib import Path
import json
from gift_simple_rules import compile_simple
from native_item_lifetime import rules as lifetime_rules

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'static/gifts/item_gift_rows.json'

def apply_reusable_rules(doc):
    key='2490019';row=json.loads(SOURCE.read_bytes())['items'][key]
    lifetime=lifetime_rules()[key]
    if(row['use_num']!=-1 or row['cooldown']!=82800000 or row['batch_max']!=1 or
       row['other_effect']!='LuaAddActorMoney(2,200)'or lifetime!=dict(expire_type=2,expire_duration=2592000,
       expire_type2=0,expire_duration2=0,expire_cron_bytes=0,expire_cron2_bytes=0)):
        raise ValueError('Original reusable monthly box rule changed')
    item=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items'][key]
    policy=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['item_policies'][key]
    if policy['count_limit_id']:raise ValueError('Reusable monthly box count limit not recovered')
    result=compile_simple(dict(row,use_num=1),{key:item},{int(key):policy['binding']})
    result.update(mode='native_reusable_wallet_rewards',consume_source=False,original_use_num=-1)
    doc['items'][key]=result;doc['unsupported'].pop(key,None)
