"""原30分支神兵秘匣：按抽中行保留章节，复用原子开盒与共享112。"""
from functools import cache
from hashlib import sha256
from pathlib import Path
import json

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/"static/gifts/literal_chapter30_20261206.json"
SOURCE_SHA256="dcfe836815736d99cddfc30e51ae27d684438da2286c32ad9963f4d394438a26"


@cache
def resources():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:
        raise ValueError("Original literal chapter resources changed")
    return json.loads(raw)


def apply_rules(doc):
    from family_league_rewards import VICTORY_GIFT_MODE
    from gift_catalog import compile_row
    from gift_simple_rules import gift_money_capacity
    from gift_inventory_rules import resources as inventory_resources
    from native_identity_cook_boxes import resources as shared_resources
    from native_shenbing_catalog import default_catalog
    data=resources();key=str(data["source_id"])
    rows=json.loads((ROOT/"static/gifts/item_gift_rows.json").read_bytes())["items"]
    items=json.loads((ROOT/"static/mall/item_catalog.json").read_bytes())["items"]
    policies=json.loads((ROOT/"static/mall/general_item_resources_20261112/all_item_policies_39654.json").read_bytes())
    audit=json.loads((ROOT/"static/mall/original_resource_audit_20261111.json").read_bytes())
    row=rows[key];entries=data["entries"];size=data["random_size"];inventory=inventory_resources()
    if row!=data["row"]:
        raise ValueError("Original literal chapter script changed")
    for tid,entry in data["original_items"].items():
        if items[tid]!=entry["item"]or policies[tid]!=entry["policy"]:
            raise ValueError("Original literal chapter item changed: "+tid)
    limit=data["item_use_limit"];lid=str(limit["id"])
    if (policies[key]["count_limit_id"]!=limit["id"]or inventory["item_use_limits"][key]!=limit["id"]
            or inventory["count_limit_rows"][lid]!=limit or shared_resources()["limits"][lid]!=limit):
        raise ValueError("Original literal chapter shared use limit changed")
    shenbing=default_catalog()
    for weapon,_,_,_,_,chapter in entries:
        if (shenbing.parents[chapter]!=weapon
                or shenbing.child_levels[chapter,16]!=data["original_chapters"][str(chapter)]):
            raise ValueError("Original literal chapter ownership changed")
    rule=compile_row(dict(row,other_effect=";".join(f"AddGoods({v[1]},1)"for v in entries)),
        items,{int(k):v["binding"]for k,v in policies.items()})
    choices=[dict(drop_id=0,reward_id=chapter,weight=min(last,size)-first+1,grants=[grant])
        for grant,(_,_,first,last,_,chapter)in zip(rule["grants"],entries,strict=True)]
    rule.update(script=row["other_effect"],mode=VICTORY_GIFT_MODE,grants=[],batch_max=1,
        weighted_draws=[dict(control_id=0,batch_scaled=False,total_weight=size,choices=choices)],
        league_victory_chapters={chapter:(weapon,chapter,soul)for weapon,_,_,_,soul,chapter in entries},
        cached_wallets=[dict(currency="shenbing_soul",count=25)],
        wallet_capacity_checks=[gift_money_capacity(audit["money_limits"],13,required=0)],
        item_use_limit=limit,policy=data["policy"])
    doc["items"][key]=rule
    doc["unsupported"].pop(key,None)
