"""Wardrobe pattern dye application from the original 48A action 11."""

from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import re
import struct

from fashion_dye_protocol import EMPTY_TIE_DYE,TIE_UNIT,build_tie_dye_result,decode_tie_dye_request
from fashion_protocol import decode_set_wire
from native_items import response
from native_purchase_store import PurchaseError,transaction_lock
from skill_protocol import request_body


ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'static/mall/fashion_resources/fashion_tie_dye_catalog_20261119.json'
PATTERN_INFO_REQ=0xc93


@cache
def catalog():
    data=json.loads(SOURCE.read_bytes())
    if data['schema']!='tianya-original-tie-dye-catalog-v1':raise ValueError('Unknown pattern dye catalog')
    return data


@cache
def auto_patterns():
    return frozenset(int(pid) for pid,row in catalog()['patterns'].items() if row['auto'])


def validate_unlocked(patterns):
    if type(patterns)is not list or any(type(pid)is not int or str(pid) not in catalog()['patterns']
                                      or pid in auto_patterns() for pid in patterns) or patterns!=sorted(set(patterns)):
        raise ValueError('Invalid unlocked dye pattern list')


def pattern_sync(state):
    ids=sorted(auto_patterns().union(state.fashion_tie_patterns))
    return response(0xc94,struct.pack('>'+str(1+len(ids))+'i',len(ids),*ids))


def pattern_info(fashion,inner):
    if request_body(PATTERN_INFO_REQ,inner)!=b'\0' or struct.unpack_from('>Q',inner,16)[0]!=fashion.items.actor:
        raise ValueError('Pattern collection query envelope')
    return pattern_sync(fashion.mall.store.state)


def unlock(state,pattern_id,duplicate_notice):
    if pattern_id in auto_patterns() or pattern_id in state.fashion_tie_patterns:
        raise PurchaseError(duplicate_notice)
    state.fashion_tie_patterns=sorted([*state.fashion_tie_patterns,pattern_id])


def apply_gift_rules(doc):
    from gift_catalog import compile_row

    rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    policies=json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    for pattern_id,pattern in catalog()['patterns'].items():
        item=pattern['item'];key=str(item)
        row=rows[key];policy=policies[key]
        effect=re.fullmatch(r"UnlockTieDyePattern\("+pattern_id+r"\);LuaSendNotice\('([^']+)'\);",row['other_effect'])
        condition=re.fullmatch(r'if IsTieDyePatternUnlock\('+pattern_id+
                               r'\) then LuaSendNotice\("([^"]+)"\) return false else return true end',row['condition'])
        if (effect is None or condition is None or row['batch_max']!=1 or policy['binding']!=2 or
            any(policy[k] for k in ('expire_type','expire_duration','expire_type2','expire_duration2',
                                    'expire_cron_bytes','expire_cron2_bytes','count_limit_id'))):
            raise ValueError('Invalid original dye pattern unlock '+key)
        rule=compile_row(dict(row,condition='',other_effect=f'AddGoods({item},1,true)'),items,{item:policy['binding']})
        rule.update(script=row['other_effect'],mode='native_tie_dye_pattern',grants=[],tie_dye_pattern=int(pattern_id),
                    pattern_notice=effect[1],pattern_duplicate_notice=condition[1])
        doc['items'][key]=rule
        doc['unsupported'].pop(key,None)


def handle(fashion,inner):
    try:request=decode_tie_dye_request(inner,fashion.items.actor)
    except ValueError as error:
        fashion.emit('fashion_tie_dye_rejected',reason=str(error));return []
    store=fashion.mall.store
    callback=request['client_data']
    try:
        with transaction_lock(store):
            store.assert_current_save()
            state=store.state
            ids=request['fashion_ids']
            resources=catalog()
            # The wardrobe confirmation posts one item, even though its wire array has five slots.
            if len(ids)!=1 or request['fashion_set_id'] not in resources['fashion_sets'].get(str(ids[0]),()):
                raise PurchaseError('该外装不支持染纹。')
            fid,=ids
            key=sha256(inner).hexdigest()
            old=state.fashion_tie_dyes.get(fid)
            if old is not None and key in old['history']:
                return [*fashion.mall.snapshot_packets(),fashion.initial(),build_tie_dye_result(callback)]
            reason=fashion.validate_outfit_ids(ids)
            if reason:raise PurchaseError(reason)
            wire=EMPTY_TIE_DYE
            count=0
            cost=resources['cost']
            if not request['restore']:
                units=[];complex_count=0
                unlocked=auto_patterns().union(state.fashion_tie_patterns)
                for unit in request['units']:
                    valid,pattern_id,method,area,_,_,whole,horizontal,vertical,angle,density,_=unit
                    if not valid:
                        units.append(bytes(TIE_UNIT.size));continue
                    if pattern_id not in unlocked:
                        raise PurchaseError('该染纹尚未收藏。')
                    pattern=resources['patterns'][str(pattern_id)]
                    complex_count+=pattern['complex']
                    if method not in (0,1) or area not in (0,1):raise PurchaseError('染纹模式或区域无效。')
                    for field,value in zip(('WholeScale','HorScale','VerScale','Rotation','Density'),
                                           (whole,horizontal,vertical,angle,density),strict=True):
                        low,high,_=pattern['limits'][field]
                        if value and not low<=value<=high:raise PurchaseError('染纹参数超出范围。')
                    units.append(TIE_UNIT.pack(*unit))
                    count+=cost['iTilingBodyCostNum' if method else 'iNonTilingBodyCostNum']
                if not count:raise PurchaseError('至少选择一个染纹。')
                if complex_count>1:raise PurchaseError('最多只能选择一个复杂纹样。')
                wire=b''.join(units)
            proposed=deepcopy(state)
            record=proposed.fashion_tie_dyes.setdefault(fid,dict(current=EMPTY_TIE_DYE.hex(),saved=[None]*16,history={}))
            if len(record['history'])>=4096:raise PurchaseError('染纹记录已满。')
            index=0
            encoded=wire.hex()
            if request['save'] and wire!=EMPTY_TIE_DYE:
                if encoded in record['saved']:
                    index=record['saved'].index(encoded)+1
                    count=0
                elif None in record['saved']:
                    index=record['saved'].index(None)+1
                    record['saved'][index-1]=encoded
                else:raise PurchaseError('染纹保存栏已满。')
            if count:store._consume_exchange_items(proposed,cost['iCostItemId'],count)
            record['current']=encoded
            record['history'][key]=callback
            active=state.fashion_active
            if active:
                outfit_wire=bytearray.fromhex(proposed.fashion_sets[active])
                outfit=decode_set_wire(outfit_wire)
                tie_start=285+len(outfit['name'])
                for slot,selected in enumerate(outfit['fashion_ids']):
                    if selected==fid:struct.pack_into('>i',outfit_wire,tie_start+4*slot,index)
                proposed.fashion_sets[active]=outfit_wire.hex()
            cleanup=fashion.commit_proposal(proposed)
    except (PurchaseError,OSError) as error:
        fashion.emit('fashion_tie_dye_rejected',reason=str(error))
        return [build_tie_dye_result(callback,error=-120008)]
    fashion.emit('fashion_tie_dye_committed',fashion_id=fid,material=cost['iCostItemId'],count=count,saved_slot=index)
    return [*cleanup,*fashion.mall.snapshot_packets(),fashion.initial(),build_tie_dye_result(callback),
            *(fashion.post_commit()if fashion.post_commit else[])]
