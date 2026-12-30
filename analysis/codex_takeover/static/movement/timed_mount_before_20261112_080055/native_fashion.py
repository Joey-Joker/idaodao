"""Owned wardrobe materials, native outfits and durable per-role state."""
from dataclasses import replace
import hashlib,json,struct
from pathlib import Path
from fashion_protocol import (decode_fashion_request,build_collect_result,build_set_result,
                              build_equip_result,build_set_wire,build_wardrobe_info)
from native_items import NormalItem,EquipmentItem
from fashion_expiry import effective_set_wire
from timed_fashion_catalog import aliases

CATALOG=Path(__file__).resolve().parent/'static/mall/fashion_resources/fashion_catalog.json'

class Fashion:
    def __init__(self,mall,role,emit,*,catalog=None,post_commit=None):
        self.mall=mall;self.items=mall.items;self.role=role;self.emit=emit
        self.post_commit=post_commit
        self.catalog=catalog or json.loads(CATALOG.read_text(encoding='utf-8'))
        self.definitions={int(k):v for k,v in self.catalog['fashions'].items()}
        self.timed_definitions={r['fashion_id']for r in aliases().values()if r['kind']=='appearance'}
        self.completed={};self.expiry_seen=set()
        if not self.mall.store.state.fashion_sets:
            self.commit(sets={1:build_set_wire(name='默认搭配').hex()},active=1)

    def commit(self,*,bag=None,owned=None,sets=None,active=None,dyes=None):
        effect=self.items.bag.effect_handler
        self.mall.store.commit_inventory(self.items.bag.items.values() if bag is None else bag,
            {i:effect.powers[i] for i in (0,1)},effect.ready_at,
            equipped=self.items.equipment,fashion_owned=owned,fashion_sets=sets,fashion_active=active,fashion_dyes=dyes)
        self.mall._restore()

    def initial(self):
        state=self.mall.store.state;now=self.mall.store.wall_clock()
        return build_wardrobe_info(state.fashion_owned.items(),
            sets={i:effective_set_wire(bytes.fromhex(v),state.fashion_owned,now) for i,v in state.fashion_sets.items()},selected=state.fashion_active,
            locked=tuple(0 if i==1 or i in state.fashion_sets else 1 for i in range(1,31)),dyes=state.fashion_dyes)

    def expire(self):
        state=self.mall.store.state;now=self.mall.store.wall_clock()
        expired={(fid,deadline)for fid,deadline in state.fashion_owned.items()if deadline and deadline<=now}
        if not expired-self.expiry_seen:return []
        packets=[self.initial(),build_equip_result(state.fashion_active),*(self.post_commit()if self.post_commit else[])]
        self.expiry_seen=expired
        return packets

    def handle_legacy_material(self,mid,inner):
        """旧装备模板的原容器请求，转换为已核实的限时衣柜收藏。"""
        if mid!=0x3e80 or len(inner)<29 or inner[28]not in(1,3):return None
        from native_items import decode_use,build_result
        from equipment_protocol import decode_request
        try:
            request=decode_request(mid,inner,self.items.actor)if inner[28]==1 else decode_use(inner)
            if int.from_bytes(inner[16:24],'big')!=self.items.actor:raise ValueError('fashion material actor')
        except ValueError as error:
            self.emit('fashion_legacy_request_rejected',reason=str(error));return []
        source=(request['source'],request['source_slot'])if request['action']==1 else(request['container'],request['position'])
        key=hashlib.sha256(inner).hexdigest();old=self.completed.get(key)
        item=self.items.bag.items.get(source)
        alias=aliases().get(str(item.template_id))if item is not None else None
        if old is None and(alias is None or alias['kind']!='appearance'):return None
        if request['action']==1:
            valid=(source[0]==2 and request['destination']in(1,8)and request['count']in(0,1)
                   and(old is not None or request['destination_slot']in alias['positions']))
        else:
            valid=(source[0]==2 and request['batch']in(0,1)and request['target_type']==0
                   and not any(request['target'])and not request['reward']and not request['slots']and not request['amounts'])
        tid=old[1]if old is not None else item.template_id
        if not valid:return [build_result(request['action'],-120008,tid,request['callback'])]
        packets=self.collect(inner,dict(container=source[0],position=source[1],client_data=0),notify=1)
        result=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x48b)
        error=int.from_bytes(result[12:16],'big',signed=True)
        return [*packets,build_result(request['action'],error,tid,request['callback'])]

    def decorate_replies(self,mid,packets):
        # At320 the client can still be in the character-room mode, where its
        #48C consumer deliberately clears every outfit. Sync after map-ready.
        return packets

    def handle_request(self,mid,inner):
        if mid!=0x48a:return None
        if len(inner)>28 and inner[28]==5:
            from native_fashion_dye import handle
            return handle(self,inner)
        if len(inner)<=28 or inner[28] not in (1,2,3):
            self.emit('fashion_request_unsupported',action=inner[28] if len(inner)>28 else None)
            return None
        try:request=decode_fashion_request(inner,self.items.actor)
        except ValueError as exc:
            # An uninitialized native outfit can emit an automatic save for
            # index0. It must not overwrite a valid outfit or drop the socket.
            self.emit('fashion_request_rejected',reason=str(exc),length=len(inner),
                      action=inner[28] if len(inner)>28 else None)
            return []
        action=request['action'];client_data=request['client_data']
        if action==1:return self.collect(inner,request)
        if action==2:
            reason=self.validate_outfit(request['fashion_ids'])
            if reason is None:reason=self.validate_dye_outfit(request['set_wire'])
            if reason:
                self.emit('fashion_set_rejected',reason=reason,index=request['set_index'])
                return [build_set_result(request['set_index'],request['set_wire'],client_data,error=-120008)]
            sets=dict(self.mall.store.state.fashion_sets)
            sets[request['set_index']]=request['set_wire'].hex()
            self.commit(sets=sets)
            self.emit('fashion_set_saved',index=request['set_index'],ids=list(request['fashion_ids']))
            return [build_set_result(request['set_index'],request['set_wire'],client_data),
                    *(self.post_commit()if self.post_commit else[])]
        index=request['set_index'];state=self.mall.store.state
        saved=state.fashion_sets.get(index)
        wire=effective_set_wire(bytes.fromhex(saved),state.fashion_owned,self.mall.store.wall_clock())if saved else None
        reason='outfit_not_saved' if index and wire is None else self.validate_outfit(struct.unpack_from('>35i',wire)) if wire else None
        if reason is None and wire:reason=self.validate_dye_outfit(wire)
        if reason:
            self.emit('fashion_equip_rejected',reason=reason,index=index)
            return [build_equip_result(index,client_data,error=-120008)]
        self.commit(active=index)
        self.emit('fashion_outfit_equipped',index=index)
        return [*([self.initial()]if saved and wire!=bytes.fromhex(saved)else[]),
                build_equip_result(index,client_data),*(self.post_commit()if self.post_commit else[])]

    def validate_outfit(self,ids):
        reason=self.validate_outfit_ids(ids)
        if reason:return reason
        for slot,fashion_id in enumerate(ids):
            if fashion_id==0:continue
            allowed=self.definitions[fashion_id].get('allowed_set_slots')
            if allowed is None or slot not in allowed:return 'fashion_slot_mismatch_or_unknown'
        return None

    def validate_outfit_ids(self,ids):
        owned=self.mall.store.state.fashion_owned
        for fashion_id in ids:
            if fashion_id==0:continue
            definition=self.definitions.get(fashion_id)
            if definition is None:return 'unknown_fashion'
            if fashion_id not in owned and not definition.get('not_need_collect'):
                return 'fashion_not_owned'
            if owned.get(fashion_id,0) and owned[fashion_id]<=self.mall.store.wall_clock():return 'fashion_expired'
            if fashion_id in self.timed_definitions:
                if self.role['level']<definition['min_level']or definition['max_level']and self.role['level']>definition['max_level']:return 'fashion_level_mismatch'
                careers=definition['martial_art_demand']
                if careers and -1 not in careers and self.role['career']not in careers:return 'fashion_career_mismatch'
                demand=definition['sex_demand']
                if demand and set(demand)!={1,2,3}:
                    model=self.role.get('model')
                    if model is None:return 'fashion_gender_not_available'
                    gender=int.from_bytes(bytes.fromhex(model)[:4],'big')+1
                    if gender not in demand:return 'fashion_gender_mismatch'
        return None

    def validate_dye_outfit(self,wire):
        from fashion_protocol import decode_set_wire
        from fashion_dye_state import selected_wire
        outfit=decode_set_wire(wire);records=self.mall.store.state.fashion_dyes
        for fid,index in zip(outfit['fashion_ids'],outfit['dye']):
            if not index:continue
            if not fid or fid not in records:return 'fashion_dye_not_owned'
            try:selected_wire(records[fid],index)
            except ValueError:return 'fashion_dye_slot_missing'
        return None

    def collect(self,inner,request,*,notify=0):
        client_data=request['client_data'];key=hashlib.sha256(inner).hexdigest()
        old=self.completed.get(key)
        if old is not None:
            fid=old[0]
            return [*self.mall.snapshot_packets(),build_collect_result(fid,client_data,
                    expire=self.mall.store.state.fashion_owned[fid],notify=notify)]
        source=(request['container'],request['position']);item=self.items.bag.items.get(source)
        choices=self.catalog['by_item'].get(str(item.template_id),[]) if item is not None else []
        alias=aliases().get(str(item.template_id))if item is not None else None
        if alias and alias['kind']=='appearance':choices=[alias['fashion_id']]
        now=self.mall.store.wall_clock();expiry=0
        reason=None
        if source[0]!=2 or not isinstance(item,(NormalItem,EquipmentItem)):reason='fashion_material_missing'
        elif len(choices)!=1:reason='fashion_mapping_missing_or_ambiguous'
        elif not 0<choices[0]<10000:reason='fashion_id_outside_native_wardrobe'
        elif len(self.completed)>=4096:reason='fashion_request_history_full'
        if reason is None:
            if alias and alias['kind']=='appearance':
                from native_item_lifetime import activate
                try:expiry=activate(item,now).expire_time
                except ValueError as error:reason=str(error)
                if reason is None and not 0<expiry<2**31:reason='fashion_expiry_outside_native_range'
            elif item.expire_time or item.expire_duration:reason='fashion_lifetime_mapping_missing'
            previous=self.mall.store.state.fashion_owned.get(choices[0])
            if previous==0 or previous is not None and previous>now and expiry:reason='fashion_already_collected'
        if reason:
            self.emit('fashion_collect_rejected',source=source,reason=reason)
            return [build_collect_result(0,client_data,error=-120008)]
        fashion_id=choices[0];owned=dict(self.mall.store.state.fashion_owned);owned[fashion_id]=expiry
        proposed=dict(self.items.bag.items)
        if isinstance(item,NormalItem) and item.count>1:proposed[source]=replace(item,count=item.count-1)
        else:del proposed[source]
        # Only the committed snapshot may replace the live bag or acknowledge use.
        self.commit(bag=proposed.values(),owned=owned)
        self.completed[key]=(fashion_id,item.template_id)
        self.emit('fashion_collected',template_id=item.template_id,fashion_id=fashion_id,source=source,expire=expiry)
        from fashion_protocol import decode_set_wire
        selected=self.mall.store.state.fashion_active
        refresh=(selected and fashion_id in decode_set_wire(bytes.fromhex(self.mall.store.state.fashion_sets[selected]))['fashion_ids'])
        return [*self.mall.snapshot_packets(),build_collect_result(fashion_id,client_data,expire=expiry,notify=notify),
                *([self.initial(),build_equip_result(selected)]if refresh else[]),
                *(self.post_commit()if refresh and self.post_commit else[])]
