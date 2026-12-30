"""Owned wardrobe materials, native outfits and durable per-role state."""
from dataclasses import replace
import hashlib,json,struct
from pathlib import Path
from fashion_protocol import (decode_fashion_request,build_collect_result,build_set_result,
                              build_equip_result,build_set_wire,build_wardrobe_info,
                              ADVANCE,ADVANCE_INFO,UPGRADE,UPGRADE_INFO,RENEW,SET_UPGRADE)
from native_items import NormalItem,EquipmentItem
from fashion_expiry import effective_set_wire
from timed_fashion_catalog import aliases
from achievement_protocol import COMPLETE_REQ,BATCH_COMPLETE_REQ
from wardrobe_achievements import handle_completion,refresh_packets
import wardrobe_title
from native_head_print import initial as head_print_sync

CATALOG=Path(__file__).resolve().parent/'static/mall/fashion_resources/fashion_catalog.json'
CATALOG_1223=Path(__file__).resolve().parent/'static/mall/fashion_resources/fashion_catalog_1223.json'

def load_fashion_catalog():
    data=json.loads(CATALOG.read_text(encoding='utf-8'))
    if CATALOG_1223.exists():
        extra=json.loads(CATALOG_1223.read_text(encoding='utf-8'))
        fashions=dict(data['fashions'])
        by_item={k:list(v) for k,v in data['by_item'].items()}
        for fid,entry in extra.get('fashions',{}).items():
            fashions.setdefault(fid,entry)
        for tid,fids in extra.get('by_item',{}).items():
            if tid not in by_item:
                by_item[tid]=list(fids)
        data=dict(data,fashions=fashions,by_item=by_item)
    return data

class Fashion:
    def __init__(self,mall,role,emit,*,catalog=None,post_commit=None,prepare_effects=None,gongli_provider=None,title_profile_hooks=None):
        self.mall=mall;self.items=mall.items;self.role=role;self.emit=emit
        self.post_commit=post_commit
        self.prepare_effects=prepare_effects
        self.gongli_provider=gongli_provider
        self.title_profile_hooks=title_profile_hooks
        self.catalog=catalog or load_fashion_catalog()
        self.definitions={int(k):v for k,v in self.catalog['fashions'].items()}
        self.timed_definitions={r['fashion_id']for r in aliases().values()}
        self.completed={};self.expiry_seen=set()
        now=self.mall.store.wall_clock()
        self.title_expiry_seen=wardrobe_title.expired(self.mall.store.state,now)
        self.head_print_expiry_seen={(style,deadline)for style,deadline in self.mall.store.state.head_print.get('timed',{}).items()
                                     if deadline<=now}
        if not self.mall.store.state.fashion_sets:
            self.commit(sets={1:build_set_wire(name='默认搭配').hex()},active=1)

    def commit(self,*,bag=None,owned=None,sets=None,active=None,dyes=None,effects_only=False,used_fashion=None,action=None):
        effect=self.items.bag.effect_handler
        proposed=self.mall.store.inventory_proposal(self.items.bag.items.values() if bag is None else bag,
            {i:effect.powers[i] for i in (0,1)},effect.ready_at,
            equipped=self.items.equipment,fashion_owned=owned,fashion_sets=sets,fashion_active=active,fashion_dyes=dyes)
        if proposed.story_opening.get('quest')==3302 and used_fashion==5092:
            proposed.story_opening['bits']=1
        return self.commit_proposal(proposed,effects_only=effects_only,action=action)

    def commit_proposal(self,proposed,*,effects_only=False,action=None,title_powers=None):
        if title_powers is not None:proposed.powers=dict(title_powers)
        stage=self.prepare_effects(proposed)if self.prepare_effects else None
        if action is not None:
            from native_fashion_expiry_action import install_effects
            return install_effects(self,action,proposed,stage)
        if effects_only and stage is None and (title_powers is None or proposed.powers==self.mall.store.state.powers):
            if title_powers is not None:self.items.bag.effect_handler.powers.update(title_powers)
            return []
        self.mall.store._commit(proposed)
        self.mall._restore()
        return stage.install()if stage is not None else[]

    def initial(self,*,now=None):
        state=self.mall.store.state
        if now is None:now=self.mall.store.wall_clock()
        return build_wardrobe_info(state.fashion_owned.items(),
            sets={i:effective_set_wire(bytes.fromhex(v),state.fashion_owned,now) for i,v in state.fashion_sets.items()},selected=state.fashion_active,
            locked=tuple(0 if i==1 or i in state.fashion_sets else 1 for i in range(1,31)),dyes=state.fashion_dyes,
            tie_dyes=state.fashion_tie_dyes)

    def initial_titles(self):
        state=self.mall.store.state;now=self.mall.store.wall_clock()
        packets=wardrobe_title.initial(state,now=now)
        return [wardrobe_title.actor_sync(state,self.mall.actor,now=now),*packets]if packets else[]

    def expire(self,action=None):
        if action is not None:
            from native_fashion_expiry_action import expire
            return expire(self,action)
        state=self.mall.store.state;now=self.mall.store.wall_clock()
        packets=[]
        expired_titles=wardrobe_title.expired(state,now)
        from native_title_attributes import expired_profile,expired_primary_profile
        current_profile=self.title_profile_hooks[2]()if self.title_profile_hooks is not None else None
        title_profile_expiry=(current_profile is not None and expired_profile(
            current_profile,expired_titles-self.title_expiry_seen))
        primary_expiry=(current_profile is not None and expired_primary_profile(
            current_profile,expired_titles-self.title_expiry_seen))
        profile=None;proposed=None;title_powers=None
        if primary_expiry:
            effect=self.items.bag.effect_handler
            proposed=self.mall.store.inventory_proposal(self.items.bag.items.values(),
                {i:effect.powers[i]for i in(0,1)},effect.ready_at,equipped=self.items.equipment)
            profile=self.title_profile_hooks[0](proposed)
            from progression_state import clamped_powers
            title_powers=clamped_powers(effect.powers,profile)
        if expired_titles-self.title_expiry_seen:
            packets.extend(wardrobe_title.expiry_packets(state,now,expired_titles-self.title_expiry_seen,actor=self.mall.actor))
        expired_head_prints={(style,deadline)for style,deadline in state.head_print.get('timed',{}).items()
                             if deadline<=now}
        if expired_head_prints-self.head_print_expiry_seen:
            packets.extend(head_print_sync(state,now))
        expired={(fid,deadline)for fid,deadline in state.fashion_owned.items()if deadline and deadline<=now}
        fashion_expiry=expired-self.expiry_seen
        if primary_expiry:
            packets.extend(self.commit_proposal(proposed,effects_only=True,title_powers=title_powers))
            if fashion_expiry:
                packets.extend([self.initial(),build_equip_result(state.fashion_active)])
            packets.extend(self.title_profile_hooks[1](profile))
        elif fashion_expiry:
            cleanup=self.commit(effects_only=True)
            packets.extend([*cleanup,self.initial(),build_equip_result(state.fashion_active),*(self.post_commit()if self.post_commit else[])])
        elif title_profile_expiry:
            packets.extend(self.post_commit())
        if fashion_expiry:
            from child_fashion import definitions, project
            if state.children['children'] and any(fid in definitions() for fid, _ in fashion_expiry):
                from child_protocol import build_full
                packets.append(build_full(project(self.mall.store.state,now)))
            self.expiry_seen=expired
        self.head_print_expiry_seen.update(expired_head_prints)
        self.title_expiry_seen.update(expired_titles)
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
        if old is None and alias is None:return None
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
        if mid==wardrobe_title.SELECT:
            packets=wardrobe_title.handle_select(self.mall,inner,self.emit,profile_hooks=self.title_profile_hooks)
            return [wardrobe_title.actor_sync(self.mall.store.state,self.mall.actor,now=self.mall.store.wall_clock()),*packets]if packets else[]
        if mid==0xc93:
            from native_fashion_tie_dye import pattern_info
            return [pattern_info(self,inner)]
        if mid in (COMPLETE_REQ,BATCH_COMPLETE_REQ):
            return handle_completion(self.mall,self.role,self.emit,mid,inner,
                gongli=self.gongli_provider() if self.gongli_provider else None)
        if mid in (0x49d,0x49f):
            from native_hair_palette import UNMOUNT,unmount,decompose
            return (unmount if mid==UNMOUNT else decompose)(self,inner)
        if mid!=0x48a:return None
        if len(inner)>28 and inner[28] in (UPGRADE,UPGRADE_INFO):
            from native_fashion_upgrade import handle
            return handle(self,inner)
        if len(inner)>28 and inner[28]==RENEW:
            from native_fashion_renew import handle
            return handle(self,inner)
        if len(inner)>28 and inner[28] in (ADVANCE,ADVANCE_INFO):
            from native_fashion_advance import handle
            return handle(self,inner)
        if len(inner)>28 and inner[28]==SET_UPGRADE:
            from native_fashion_shenchi_upgrade import handle
            return handle(self,inner)
        if len(inner)>28 and inner[28]==5:
            from native_fashion_dye import handle
            return handle(self,inner)
        if len(inner)>28 and inner[28]==11:
            from native_fashion_tie_dye import handle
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
            cleanup=self.commit(sets=sets)
            self.emit('fashion_set_saved',index=request['set_index'],ids=list(request['fashion_ids']))
            return [*cleanup,build_set_result(request['set_index'],request['set_wire'],client_data),
                    *(self.post_commit()if self.post_commit else[])]
        index=request['set_index'];state=self.mall.store.state
        saved=state.fashion_sets.get(index)
        wire=effective_set_wire(bytes.fromhex(saved),state.fashion_owned,self.mall.store.wall_clock())if saved else None
        reason='outfit_not_saved' if index and wire is None else self.validate_outfit(struct.unpack_from('>35i',wire)) if wire else None
        if reason is None and wire:reason=self.validate_dye_outfit(wire)
        if reason:
            self.emit('fashion_equip_rejected',reason=reason,index=index)
            return [build_equip_result(index,client_data,error=-120008)]
        cleanup=self.commit(active=index)
        self.emit('fashion_outfit_equipped',index=index)
        return [*cleanup,*([self.initial()]if saved and wire!=bytes.fromhex(saved)else[]),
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
        outfit=decode_set_wire(wire);state=self.mall.store.state
        for kind,records in (('dye',state.fashion_dyes),('tie_dye',state.fashion_tie_dyes)):
            for fid,index in zip(outfit['fashion_ids'],outfit[kind]):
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
            state=self.mall.store.state
            return [*self.mall.snapshot_packets(),build_collect_result(fid,client_data,
                    expire=state.fashion_owned[fid],notify=notify),
                    *(self.initial_titles() if fid in wardrobe_title.MOUNTS else []),
                    *refresh_packets(state,self.role['career'],collected=fid)]
        source=(request['container'],request['position']);item=self.items.bag.items.get(source)
        choices=self.catalog['by_item'].get(str(item.template_id),[]) if item is not None else []
        alias=aliases().get(str(item.template_id))if item is not None else None
        if alias:choices=[alias['fashion_id']]
        now=self.mall.store.wall_clock();expiry=0
        reason=None
        if source[0]!=2 or not isinstance(item,(NormalItem,EquipmentItem)):reason='fashion_material_missing'
        elif len(choices)!=1:reason='fashion_mapping_missing_or_ambiguous'
        elif not 0<choices[0]<10000:reason='fashion_id_outside_native_wardrobe'
        elif len(self.completed)>=4096:reason='fashion_request_history_full'
        if reason is None:
            if alias:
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
        fashion_id=choices[0];store=self.mall.store;previous_state=store.state
        previous_owned=previous_state.fashion_owned
        owned=dict(previous_owned);owned[fashion_id]=expiry
        title_unlocked=(fashion_id in wardrobe_title.MOUNTS and wardrobe_title.owns_title(owned)
                        and not wardrobe_title.owns_title(previous_owned))
        proposed=dict(self.items.bag.items)
        if isinstance(item,NormalItem) and item.count>1:proposed[source]=replace(item,count=item.count-1)
        else:del proposed[source]
        # Only the committed snapshot may replace the live bag or acknowledge use.
        if fashion_id in wardrobe_title.MOUNTS:
            from native_purchase_store import PurchaseError,transaction_lock
            with transaction_lock(store):
                try:
                    if store.state is not previous_state:
                        raise PurchaseError('角色存档已更新，请重新操作。')
                    store.assert_current_save()
                except PurchaseError as error:
                    self.emit('fashion_collect_rejected',source=source,reason=str(error))
                    return [build_collect_result(0,client_data,error=-120008)]
                try:
                    cleanup=self.commit(bag=proposed.values(),owned=owned,used_fashion=fashion_id)
                except OSError as error:
                    if store.state is not previous_state:raise
                    self.emit('fashion_collect_rejected',source=source,reason=str(error))
                    return [build_collect_result(0,client_data,error=-120008)]
        else:
            try:
                cleanup=self.commit(bag=proposed.values(),owned=owned,used_fashion=fashion_id)
            except OSError as error:
                if store.state is not previous_state:raise
                self.emit('fashion_collect_rejected',source=source,reason=str(error))
                return [build_collect_result(0,client_data,error=-120008)]
        self.completed[key]=(fashion_id,item.template_id)
        self.emit('fashion_collected',template_id=item.template_id,fashion_id=fashion_id,source=source,expire=expiry)
        from fashion_protocol import decode_set_wire
        selected=self.mall.store.state.fashion_active
        refresh=(selected and fashion_id in decode_set_wire(bytes.fromhex(self.mall.store.state.fashion_sets[selected]))['fashion_ids'])
        return [*cleanup,*self.mall.snapshot_packets(),build_collect_result(fashion_id,client_data,expire=expiry,notify=notify),
                *([wardrobe_title.acquired()] if title_unlocked else []),
                *([self.initial(),build_equip_result(selected)]if refresh else[]),
                *(self.post_commit()if refresh and self.post_commit else[]),
                *refresh_packets(self.mall.store.state,self.role['career'],collected=fashion_id)]
