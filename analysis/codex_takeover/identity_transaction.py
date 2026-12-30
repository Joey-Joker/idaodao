"""Identity debits, rewards, progress and receipts commit on one PurchaseStore.

Only trusted gameplay adapters construct plans. Native requests never supply
prices, arbitrary grants, absolute proficiency or a replacement identity state.
"""
import copy,hashlib
from dataclasses import replace,asdict
from native_items import NormalItem,EquipmentItem,build_update
from native_purchase_store import PurchaseError,Offer,integer,MAX_MONEY
from native_local_server import wire
from identity_state import validate_progress,remaining_receipt_capacity
from vitality_state import consume
from identity_vitality_policy import player_schedule

class IdentityTransaction:
    supports_pet_cages=True
    supports_wallet_grants=True
    supports_equipment_uses=True
    supports_item_assertions=True
    def __init__(self,mall,nonce,*,schedule):
        self.mall=mall;self.nonce=nonce;self.schedule=tuple(schedule);self.team=None
    def token(self,operation,inner):
        return 'id_'+hashlib.sha256(self.nonce.encode()+b'\0'+operation.encode()+b'\0'+inner).hexdigest()
    def previous(self,operation,command,inner):
        self.mall.store.assert_current_save()
        row=self.mall.store.state.identity['history'].get(self.token(operation,inner))
        if row is not None:
            if row['operation']!=operation or row['command']!=command:raise PurchaseError('Identity request collision')
            return [bytes.fromhex(v) for v in row['response']]
        return None
    def commit(self,operation,command,inner,plan,now,*,prepare=None):
        allowed={'expected_identity','identity','costs','template_costs','consumes','grants','title_grants','pet_cages','vitality_cost','vitality_restore','response','equipment_move','wallet_grants','equipment_uses','item_assertions','weekly_level','hunting_mounted','pet_life_stages'}
        if type(plan)is not dict or set(plan)-allowed:raise PurchaseError('Unsupported identity transaction plan fields')
        previous=self.previous(operation,command,inner)
        if previous is not None:return previous,False
        store=self.mall.store;before=store.state
        if plan.get('expected_identity')!=before.identity:raise PurchaseError('Identity quote is stale')
        proposed=copy.deepcopy(before);identity=copy.deepcopy(plan['identity'])
        # Gameplay cannot erase/replace earlier receipts or debit vitality by
        # supplying a forged absolute value in its proposed progress section.
        if identity['history']!=before.identity['history']:raise PurchaseError('Identity plan replaced history')
        if identity['vitality']!=before.identity['vitality']:raise PurchaseError('Identity plan replaced vitality')
        validate_progress(identity)
        if remaining_receipt_capacity(identity)<1:
            raise PurchaseError('Identity receipts full; pending settlements reserved')
        assertions=plan.get('item_assertions',());asserted=set()
        if type(assertions)not in(list,tuple)or len(assertions)>100:raise PurchaseError('Identity source assertion bounds')
        for row in assertions:
            if type(row)is not dict or set(row)!={'container','slot','uid','template_id','expected_amount','expected_flags'}:raise PurchaseError('Identity source assertion fields')
            key=(row['container'],row['slot'])
            if key in asserted:raise PurchaseError('Duplicate identity source assertion')
            asserted.add(key)
            item=next((i for i in proposed.items if(i.container,i.position)==key),None)
            if(type(item)is not NormalItem or item.guid!=row['uid']or item.template_id!=row['template_id']or
               item.count!=row['expected_amount']or item.flags!=row['expected_flags']):raise PurchaseError('身份玩法使用的物品实例已发生变化')
        move=plan.get('equipment_move')
        if move:
            src=move['source'];dst=move['to']
            if src['container'] not in (2,7) or dst[0] not in (2,7):raise PurchaseError('Identity tool transfer domain')
            source_rows=proposed.items if src['container']==2 else proposed.equipped
            dest_rows=proposed.items if dst[0]==2 else proposed.equipped
            source=next((i for i in source_rows if i.guid==src['guid']),None)
            destination=next((i for i in dest_rows if (i.container,i.position)==tuple(dst)),None)
            if type(source)is not EquipmentItem or asdict(source)!=src:raise PurchaseError('Identity source tool changed')
            if (asdict(destination) if destination else None)!=move['destination']:raise PurchaseError('Identity destination tool changed')
            from native_item_lifetime import activate
            if dst[0]==7:source=activate(source,store.wall_clock())
            if destination is not None and src['container']==7:destination=activate(destination,store.wall_clock())
            source_rows.remove(source)
            if destination is not None:dest_rows.remove(destination)
            flags=move.get('flags',{})
            dest_rows.append(replace(source,container=dst[0],position=dst[1],flags=flags.get(str(source.guid),source.flags)))
            if destination is not None:source_rows.append(replace(destination,container=source.container,position=source.position,flags=flags.get(str(destination.guid),destination.flags)))
        replies=list(plan.get('response',()))
        for packet in replies:wire(packet)
        uses=plan.get('equipment_uses',());seen_uses=set();updated_uses=[]
        if type(uses)not in(list,tuple)or len(uses)>20:raise PurchaseError('Identity equipment use bounds')
        for debit in uses:
            if type(debit)is not dict or set(debit)!={'guid','template_id','container','position','expected_use_count','amount'}:raise PurchaseError('Identity equipment use fields')
            guid=integer(debit['guid'],1,2**64-1,'used equipment GUID')
            if guid in seen_uses:raise PurchaseError('Duplicate equipment use debit')
            seen_uses.add(guid)
            matches=[(rows,item)for rows in(proposed.items,proposed.equipped)for item in rows if item.guid==guid]
            if len(matches)!=1:raise PurchaseError('身份工具实例不存在')
            collection,item=matches[0]
            if type(item)is not EquipmentItem or item.template_id!=debit['template_id']or item.container!=debit['container']or item.position!=debit['position']or item.use_count!=debit['expected_use_count']:raise PurchaseError('身份工具剩余次数已变化')
            amount=integer(debit['amount'],1,item.use_count,'equipment use quantity')
            updated=replace(item,use_count=item.use_count-amount);collection[collection.index(item)]=updated;updated_uses.append(updated)
        if updated_uses:replies.insert(0,build_update(updated_uses))
        costs=plan.get('costs',{})
        currencies = {'silver_total','bound_silver','silver','xiuwei'}
        if operation == 'pet_shop_purchase':
            currencies.update(('bound_points', 'native_money_11'))
        if type(costs)is not dict or costs.keys() - currencies:raise PurchaseError('Unsupported identity currency')
        for key,amount in costs.items():
            amount=integer(amount,0,MAX_MONEY,'identity cost')
            if not amount:continue
            if key=='silver_total':
                bound=proposed.wallets.get('bound_silver',0);silver=proposed.wallets.get('silver',0)
                if bound+silver<amount:raise PurchaseError('身份玩法银两不足')
                first=min(bound,amount);proposed.wallets['bound_silver']=bound-first;proposed.wallets['silver']=silver-(amount-first)
            else:
                available=proposed.wallets.get(key,0)
                if available<amount:raise PurchaseError('身份玩法货币或修为不足')
                if amount:proposed.wallets[key]=available-amount
        rewards=plan.get('wallet_grants',{})
        if type(rewards)is not dict or set(rewards)-{'silver','bound_silver'}:raise PurchaseError('Unsupported identity wallet reward')
        for key,amount in rewards.items():
            amount=integer(amount,0,MAX_MONEY,'identity wallet reward')
            if amount:proposed.wallets[key]=integer(proposed.wallets.get(key,0)+amount,0,MAX_MONEY,'identity rewarded balance')
        template_costs=plan.get('template_costs',())
        if type(template_costs) not in (list,tuple) or len(template_costs)>100:raise PurchaseError('Identity material bounds')
        for row in template_costs:
            tid=integer(row['template_id'],1,2**32-1,'identity material');amount=integer(row['count'],1,65535,'identity material count')
            store._consume_exchange_items(proposed,tid,amount)
        exact=plan.get('consumes',());seen=set()
        if type(exact) not in (list,tuple) or len(exact)>100:raise PurchaseError('Identity exact material bounds')
        for row in exact:
            key=(row['container'],row['slot'])
            if key in seen:raise PurchaseError('Duplicate identity material slot')
            seen.add(key)
            item=next((i for i in proposed.items if (i.container,i.position)==key),None)
            consumes_equipment = (type(item)is EquipmentItem and item.container==2
                                  and operation in ('craft_craft', 'craft_manufacture'))
            if type(item)is not NormalItem and not consumes_equipment:
                raise PurchaseError('身份材料已发生变化')
            count = 1 if consumes_equipment else item.count
            if (item.template_id!=row['template_id'] or count!=row['expected_amount']
                    or 'uid' not in row or item.guid!=row['uid']):raise PurchaseError('身份材料已发生变化')
            if 'expected_flags' in row and item.flags!=row['expected_flags']:raise PurchaseError('身份材料绑定状态已发生变化')
            if consumes_equipment:
                pending = proposed.cultivation['lingshi'].get('pending_refine')
                if pending and pending['guid']==item.guid:
                    raise PurchaseError('灵势重铸待确认的装备不能用作制造材料')
            amount=integer(row['amount'],1,count,'identity material quantity')
            if operation=='pet_adopt':
                from identity_pet_cage_catalog import cage
                from native_item_lifetime import activate
                activate(item,store.wall_clock())
                cooldown=cage(item.template_id)['raw']['cooldown']/1000
                if cooldown:
                    current=store.mono_clock()
                    if current<before.gift_ready_at.get(item.template_id,0):raise PurchaseError('宠物笼使用冷却')
                    proposed.gift_ready_at={tid:deadline for tid,deadline in proposed.gift_ready_at.items() if deadline>current}
                    proposed.gift_ready_at[item.template_id]=current+cooldown
            proposed.items.remove(item)
            if count>amount:proposed.items.append(replace(item,count=count-amount))
        vitality_cost=integer(plan.get('vitality_cost',0),0,2**31-1,'identity vitality cost')
        restore=integer(plan.get('vitality_restore',0),0,2**31-1,'identity vitality recovery')
        if restore and vitality_cost:raise PurchaseError('Cannot mix vitality spending and medicine recovery')
        if identity['vitality']:
            identity['vitality']=consume(before.identity['vitality'],vitality_cost,now,player_schedule(before,self.schedule))
            if restore:
                vital=identity['vitality']
                if vital['current']>=vital['maximum']:raise PurchaseError('活力已满')
                vital['current']=min(vital['maximum'],vital['current']+restore)
                if vital['current']==vital['maximum']:vital['next_restore']=2**32-1
        elif vitality_cost:raise PurchaseError('Vitality is not initialized')
        elif restore:raise PurchaseError('Vitality recovery requires original capacity')
        proposed.identity=identity
        if identity['activities'].get('pets') != before.identity['activities'].get('pets'):
            from native_bag_expansion import project_capacity
            project_capacity(proposed)
        grants=plan.get('grants',())
        if type(grants) not in (list,tuple) or len(grants)>100:raise PurchaseError('Identity grant bounds')
        for index,row in enumerate(grants):
            tid=integer(row['template_id'],1,2**32-1,'identity grant');amount=integer(row['amount'],1,65535,'identity grant count')
            flags=integer(row['flags'],0,255,'identity grant binding')
            offer=Offer('identity.'+str(index),tid,amount,'points',0,flags=flags)
            affix_fields={'affixes','affix_additions','affix_reset_id'}
            if affix_fields & row.keys():
                if operation not in ('craft_craft','craft_manufacture') or affix_fields-row.keys():raise PurchaseError('Equipment affixes require a complete manufacturing grant')
                store._deliver(proposed,offer,1,fish_weight=row.get('fish_weight',0),
                    equipment_affixes=row['affixes'],equipment_affix_additions=row['affix_additions'],affix_reset_id=row['affix_reset_id'])
            else:store._deliver(proposed,offer,1,fish_weight=row.get('fish_weight',0))
        pet_cages=plan.get('pet_cages',())
        if type(pet_cages)not in(list,tuple)or len(pet_cages)>2:raise PurchaseError('Pet propagation output bounds')
        if pet_cages:
            from identity_pet_cage_extension import validate_item
            free=[slot for slot in range(proposed.bag_slots) if all(i.position!=slot for i in proposed.items)]
            if len(free)<len(pet_cages):raise PurchaseError('Pet propagation needs ordinary bag space')
            existing={i.guid for i in [*proposed.items,*proposed.equipped,*proposed.installed_bags]}
            for grant,slot in zip(pet_cages,free):
                if type(grant)is not dict or set(grant)!={'template_id','amount','flags','pet_pro'}:raise PurchaseError('Pet propagation output fields')
                tid=integer(grant['template_id'],1,2**32-1,'pet cage template')
                if grant['amount']!=1 or type(grant['amount'])is not int or grant['flags']!=1 or type(grant['flags'])is not int:raise PurchaseError('Independent bound pet cage required')
                validate_item(tid,grant['pet_pro'])
                if any(grant['pet_pro'][k]!=self.mall.actor for k in ('invitor_actor','acceptor_actor')):raise PurchaseError('Foreign pet cage output')
                store._offer(Offer('pet.propagation',tid,1,'points',0,flags=1))
                while proposed.next_guid in existing:proposed.next_guid+=1
                guid=integer(proposed.next_guid,1,2**64-1,'pet cage GUID');proposed.next_guid+=1;existing.add(guid)
                proposed.items.append(NormalItem(tid,guid,1,slot,flags=1,subtype=17,pet_pro=copy.deepcopy(grant['pet_pro'])))
        title_grants=plan.get('title_grants',())
        if type(title_grants) not in (list,tuple) or len(title_grants)>20:raise PurchaseError('Identity title grant bounds')
        if title_grants:
            from achievement_state import ensure as ensure_achievements
            import wardrobe_title
            titles=ensure_achievements(proposed)['titles']
            for raw_tid in title_grants:
                tid=integer(raw_tid,1,1119,'identity title grant')
                if str(tid) not in titles:
                    titles[str(tid)]=int(now)
                    replies.append(wardrobe_title.acquired(tid,state=proposed))
        identity['history'][self.token(operation,inner)]=dict(operation=operation,command=copy.deepcopy(command),response=[p.hex() for p in replies])
        prepared=None
        if prepare is not None:
            prepared,powers=prepare(proposed)
            proposed.powers=copy.deepcopy(powers)
        # Validate packet bounds, inventory placement, all subsystem states and
        # the durable receipt before publishing any acknowledgement.
        if 'weekly_level' in plan:
            from weekly_calendar_events import record_identity,record
            record_identity(proposed,before,operation,command,plan['weekly_level'],now)
            if operation=='escort_finish'and rewards.get('bound_silver',0):
                # 真实护送结算的原碎银奖励；不拿净钱包差计入退款、起始余额或成本。
                record(proposed,4294,rewards['bound_silver'],plan['weekly_level'],now)
        from achievement_events import record_identity as record_achievements
        tongxin_distance = (self.team.tongxin_partner_distance()
                            if operation in ('escort_finish','arrest_finish','pet_propagate') and self.team is not None
                            else None)
        record_achievements(before,proposed,operation,command,tongxin_distance=tongxin_distance,
                            hunting_mounted=plan.get('hunting_mounted',False))
        if 'pet_life_stages' in plan:
            from achievement_events import record_pet_life_stages
            record_pet_life_stages(proposed, plan['pet_life_stages'])
        store._commit(proposed);self.mall._restore()
        self.prepared=prepared
        return replies,True
