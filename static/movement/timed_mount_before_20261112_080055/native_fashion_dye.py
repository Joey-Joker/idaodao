"""Atomic material consumption and native wardrobe dye transactions."""
from collections import Counter
from dataclasses import replace
import copy,hashlib,struct
from fashion_dye_catalog import basic_cost,catalog,material_counts
from fashion_dye_protocol import EMPTY_DYE,decode_dye_request,decode_dye,build_dye_result
from fashion_protocol import decode_set_wire
from native_items import NormalItem

def handle(fashion,inner):
    try:request=decode_dye_request(inner,fashion.items.actor)
    except ValueError as error:
        fashion.emit('fashion_dye_rejected',reason=str(error));return []
    state=fashion.mall.store.state;callback=request['client_data'];key=hashlib.sha256(inner).hexdigest()
    first=request['fashion_ids'][0]
    history=state.fashion_dyes.get(first,{}).get('history',{})
    if key in history:
        return [*fashion.mall.snapshot_packets(),fashion.initial(),build_dye_result(callback)]
    try:
        reason=fashion.validate_outfit_ids(request['fashion_ids'])
        if reason:raise ValueError(reason)
        if len(history)>=4096:raise ValueError('fashion_dye_history_full')
        records=copy.deepcopy(state.fashion_dyes);scaled=Counter();selected={}
        gender=int.from_bytes(bytes.fromhex(fashion.role['model'])[:4],'big');resources=catalog()
        for fid in request['fashion_ids']:
            record=records.setdefault(fid,dict(flag=0,current=EMPTY_DYE.hex(),saved=[None]*16))
            old=decode_dye(bytes.fromhex(record['current']));dye=request['dye']
            if request['restore']:
                wire=EMPTY_DYE
                cost=Counter()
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
        costs=material_counts(scaled);bag=dict(fashion.items.bag.items)
        for tid,count in costs.items():
            sources=sorted((k for k,item in bag.items()if k[0]==2 and type(item)is NormalItem and item.template_id==tid),
                key=lambda k:(not bool(bag[k].flags&1),k[1]))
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
    fashion.commit(bag=bag.values(),sets=sets,dyes=records)
    fashion.emit('fashion_dye_committed',ids=list(request['fashion_ids']),type=request['dye']['type'],
        costs=costs,saved=bool(request['save']),restore=bool(request['restore']))
    return [*fashion.mall.snapshot_packets(),fashion.initial(),build_dye_result(callback),
        *(fashion.post_commit()if fashion.post_commit else[])]
