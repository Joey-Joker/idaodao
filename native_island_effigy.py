"""69种原心像道具；重复和品质采用用户批准的本地规则。"""
from functools import cache
from hashlib import sha256
from pathlib import Path
import json,re,struct

SOURCE=Path(__file__).resolve().parent/'static/gifts/effigy_items_20261205.json'
SOURCE_SHA256='d3f4c834f1f464276a19c198cdc354d9c09cd9a92e6daa36aeb22ccce7b51f93'
SAVE_VERSION=280


@cache
def resources():
    raw=SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:
        raise ValueError('Original effigy item resources changed')
    return json.loads(raw)


@cache
def warehouse_ids():
    return frozenset(entry['warehouse_id']for entry in resources()['items'].values()if entry['warehouse_id'])


def apply_rules(catalog):
    from gift_catalog import compile_row
    root=SOURCE.parents[2]
    rows=json.loads((root/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((root/'static/mall/item_catalog.json').read_bytes())['items']
    policies=json.loads((root/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    achievements=json.loads((root/'static/achievements/catalog.json').read_bytes())
    data=resources()
    for field in ('requirements','definitions'):
        if any(achievements[field][key]!=value for key,value in data[field].items()):
            raise ValueError('Original effigy achievement definitions changed')
    for key,entry in data['items'].items():
        row=entry['item'];warehouse=entry['warehouse_id'];quality=entry['effigy_kind'];index=entry['effigy_index']
        script=(f'LuaVillaWarehouseIncItem({warehouse},1) ' if warehouse else '')+f'LuaIslandEffigyUse({quality},{index})'
        notice=''
        if warehouse:
            condition=re.fullmatch(r'if LuaVWhIsUnlock\('+str(warehouse)+r'\) then LuaSendNotice\("([^"]+)"\) return false else return true end',row['condition'])
            if condition is None:raise ValueError('Original effigy warehouse condition changed: '+key)
            notice=condition[1]
        if (rows[key]!=row or policies[key]!=entry['policy'] or row['other_effect']!=script
                or (not warehouse and row['condition'])):
            raise ValueError('Original effigy item or policy changed: '+key)
        rule=compile_row(dict(row,condition='',other_effect=f'AddGoods({key},1,true)'),items,
                         {int(key):entry['policy']['binding']})
        rule.update(mode='local_approved_effigy',script=script,grants=[],
                    effigy=dict(quality=quality,index=index,warehouse=warehouse,warehouse_notice=notice))
        catalog['items'][key]=rule
        catalog['unsupported'].pop(key,None)


def validate(progress):
    if type(progress)is not dict:raise ValueError('Invalid effigy progress')
    if not progress:return
    if set(progress)!={'owned','unlocked'}:raise ValueError('Invalid effigy progress fields')
    owned,facts=progress['owned'],progress['unlocked']
    if type(owned)is not dict or len(owned)>24 or type(facts)is not list or len(facts)>96:
        raise ValueError('Invalid effigy progress capacity')
    highest={};seen=set()
    for pair in facts:
        if (type(pair)is not list or len(pair)!=2 or type(pair[0])is not int or not 0<=pair[0]<=3
                or type(pair[1])is not int or not 1<=pair[1]<=24 or tuple(pair)in seen):
            raise ValueError('Invalid effigy unlock fact')
        quality,index=pair;seen.add(tuple(pair));key=str(index)
        highest[key]=max(highest.get(key,-1),quality)
    for key,quality in owned.items():
        if (type(key)is not str or key not in {str(n)for n in range(1,25)}
                or type(quality)is not int or not 0<=quality<=3):
            raise ValueError('Invalid effigy quality')
    if owned!=highest or facts!=sorted(facts):raise ValueError('Effigy qualities differ from unlock facts')


def unlock(state,rule):
    from native_purchase_store import PurchaseError
    from achievement_state import ensure
    warehouse,index,quality=rule['warehouse'],rule['index'],rule['quality']
    if warehouse and warehouse in state.furniture:
        raise PurchaseError(rule['warehouse_notice'])
    progress=state.effigy
    current=progress['owned'].get(str(index),-1)if progress else -1
    if current>=quality and not warehouse:
        raise PurchaseError('已拥有相同或更高品质的心像，道具已保留。')
    if not progress:
        progress=state.effigy=dict(owned={},unlocked=[])
    if warehouse:state.furniture[warehouse]=1
    progress['owned'][str(index)]=max(current,quality)
    pair=[quality,index]
    if pair not in progress['unlocked']:
        progress['unlocked'].append(pair);progress['unlocked'].sort()
        counters=ensure(state)['counters']
        # 旧档计数没有逐品质事实，取已证下界，不能重复加到旧计数上。
        for key,req in resources()['requirements'].items():
            if req['eAchvReqType']!=355:continue
            count = unlock_count(state, req['iAchvReqParam1'], req['iAchvReqParam2'])
            if count:counters[key]=max(counters.get(key,0),count)


def unlock_count(state, quality, index):
    return sum(quality == saved_quality and (not index or index == saved_index)
               for saved_quality, saved_index in state.effigy.get('unlocked', ()))


def collection_count(state,quality,index):
    owned=state.effigy.get('owned',{})
    return sum((quality==-2 or quality==q)and (not index or index==int(key))for key,q in owned.items())


def snapshot(state):
    from skill_protocol import response
    owned=state.effigy.get('owned',{})
    body=struct.pack('>i',len(owned))+b''.join(struct.pack('>ii',int(key),quality)
        for key,quality in sorted(owned.items(),key=lambda row:int(row[0])))
    # 本批不生产领取位、访客或每日奖励，使用原7D70空尾块。
    return response(0x7d70,body+struct.pack('>Ii',0,0))


def packets(state,rule,store):
    values=[snapshot(state)]
    if rule['warehouse']:
        from housing_villa_placement import warehouse_snapshot
        values.append(warehouse_snapshot(state,store=store))
    return values
