"""Atomic material consumption and native wardrobe dye transactions."""
from collections import Counter
from dataclasses import replace
import copy,hashlib,struct
from fashion_dye_catalog import basic_cost,catalog,material_counts
from fashion_dye_protocol import EMPTY_DYE,decode_dye_request,decode_dye,build_dye_result
from fashion_protocol import decode_set_wire
from native_items import NormalItem
from native_purchase_store import PurchaseError,transaction_lock

def handle(fashion,inner):
    try:request=decode_dye_request(inner,fashion.items.actor)
    except ValueError as error:
        fashion.emit('fashion_dye_rejected',reason=str(error));return []
    store=fashion.mall.store
    with transaction_lock(store):
        try:
            store.assert_current_save()
        except (PurchaseError,OSError) as error:
            fashion.emit('fashion_dye_rejected',reason=str(error),ids=list(request['fashion_ids']))
            return [build_dye_result(request['client_data'],error=-120008)]
        try:
            return _apply(fashion,inner,request)
        except PurchaseError as error:
            fashion.emit('fashion_dye_rejected',reason=str(error),ids=list(request['fashion_ids']))
            return [build_dye_result(request['client_data'],error=-120008)]


def _apply(fashion,inner,request):
    from native_hair_palette import mount_cost, snapshot as palette_snapshot

    state=fashion.mall.store.state;callback=request['client_data'];key=hashlib.sha256(inner).hexdigest()
    hair=request['dye']['type']==4 and not request['restore']
    first=request['fashion_ids'][0]
    history=state.fashion_dyes.get(first,{}).get('history',{})
    if key in history:
        return [*fashion.mall.snapshot_packets(),fashion.initial(),
            *([palette_snapshot(state)] if hair else []),build_dye_result(callback)]
    try:
        reason=fashion.validate_outfit_ids(request['fashion_ids'])
        if reason:raise ValueError(reason)
        if len(history)>=4096:raise ValueError('fashion_dye_history_full')
        if hair and len(request['fashion_ids'])!=1:raise ValueError('hair_palette_requires_one_fashion')
        records=copy.deepcopy(state.fashion_dyes);scaled=Counter();selected={}
        gender=int.from_bytes(bytes.fromhex(fashion.role['model'])[:4],'big');resources=catalog()
        for fid in request['fashion_ids']:
            record=records.setdefault(fid,dict(flag=0,current=EMPTY_DYE.hex(),saved=[None]*16))
            old=decode_dye(bytes.fromhex(record['current']));dye=request['dye']
            if request['restore']:
                wire=EMPTY_DYE
                cost=Counter()
            else:
                if hair:
                    item,amount=mount_cost(fashion,state,request,gender,resources)
                    cost=Counter({item:amount*100})
                else:
                    cost=basic_cost(fid,gender,dye,save=bool(request['save']),resources=resources)
                wire=dye['wire']
                if dye['type']==1:
                    defaults=resources['basic'][(fid,gender)]['limits'][2::3]
                    values=list(old['values'])if old['type']==1 else [0,*defaults]
                    for channel in range(4):
                        if dye['bits']&(1<<channel):values[channel]=dye['values'][channel]
                    bits=dye['bits']|(old['bits']if old['type']==1 else 0)
                    wire=struct.pack('>BB4fQi',1,bits,*values,0,0)
            index=0
            if request['save']:
                encoded=wire.hex()
                if encoded in record['saved']:
                    index=record['saved'].index(encoded)+1;cost=Counter()
                elif None in record['saved']:
                    index=record['saved'].index(None)+1;record['saved'][index-1]=encoded
                else:raise ValueError('fashion_dye_saved_slots_full')
            scaled.update(cost)
            record['current']=wire.hex();record['flag']=int(wire[0]!=0);selected[fid]=index
        costs=material_counts(scaled);bag={(item.container,item.position):item for item in state.items}
        for tid,count in costs.items():
            sources=sorted(((item.container,item.position) for item in fashion.mall.store._exchange_candidates(state,tid)
                            if item.container==2),key=lambda k:(not bool(bag[k].flags&1),k[1]))
            if sum(bag[k].count for k in sources)<count:raise ValueError('fashion_dye_material_insufficient')
            remaining=count
            for source in sources:
                item=bag[source];take=min(item.count,remaining);remaining-=take
                if take==item.count:del bag[source]
                elif take:bag[source]=replace(item,count=item.count-take)
                if not remaining:break
        sets=dict(state.fashion_sets)
        if state.fashion_active:
            wire=bytearray.fromhex(sets[state.fashion_active]);outfit=decode_set_wire(wire)
            dye_start=145+len(outfit['name'])
            for slot,fid in enumerate(outfit['fashion_ids']):
                if fid in selected:struct.pack_into('>i',wire,dye_start+4*slot,selected[fid])
            sets[state.fashion_active]=wire.hex()
    except ValueError as error:
        fashion.emit('fashion_dye_rejected',reason=str(error),ids=list(request['fashion_ids']))
        return [build_dye_result(callback,error=-120008)]
    history=dict(history);history[key]=callback;records[first]['history']=history
    try:
        cleanup=fashion.commit(bag=bag.values(),sets=sets,dyes=records)
    except OSError as error:
        if fashion.mall.store.state is not state:raise
        fashion.emit('fashion_dye_rejected',reason=str(error),ids=list(request['fashion_ids']))
        return [build_dye_result(callback,error=-120008)]
    fashion.emit('fashion_dye_committed',ids=list(request['fashion_ids']),type=request['dye']['type'],
        costs=costs,saved=bool(request['save']),restore=bool(request['restore']))
    return [*cleanup,*fashion.mall.snapshot_packets(),fashion.initial(),
        *([palette_snapshot(fashion.mall.store.state)] if hair else []),build_dye_result(callback),
        *(fashion.post_commit()if fashion.post_commit else[])]
