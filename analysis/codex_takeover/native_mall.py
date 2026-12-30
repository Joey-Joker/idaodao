"""Local original-mall purchases; native price validation and one durable commit.

The adjacent .mall.json becomes authoritative for bag and wallets together.
The old consumable save remains intact as a migration backup.
"""
import hashlib
import struct
from contextlib import nullcontext
from pathlib import Path
from mall_protocol import (decode_empty_query,decode_buy_request,build_account_info,
                           build_consume_info,build_salegift_info,build_buy_result,build_first_buy_info)
from native_mall_catalog import (
    CatalogError, COMBINED_WEEKLY_GROUPS, MallCatalog, STEP_PRODUCT, WARDROBE_OWNED_NOTICE, WENXIN_BUY_NOTICE, WOMEN_ONLY_NOTICE,
    HOUSE_BUILD_ITEM_PURCHASE_NOTICE, HOUSE_BUILD_ITEM_UNAVAILABLE,
    SHIP_SAIL_PAINT, SHIP_SAIL_PAINT_PURCHASE_NOTICE, SHIP_SAIL_PAINT_UNAVAILABLE,
    GENDER_CHANGE_PILLS, GENDER_CHANGE_SESSION_UNAVAILABLE, GENDER_CHANGE_SESSION_NOTICE,
    PAINT_DRAW_PURCHASE_NOTICE, PAINT_DRAW_UNAVAILABLE,
    YANXIN_GIFT_PURCHASE_NOTICE, YANXIN_GIFT_UNAVAILABLE,
    RALLY_PURCHASE_NOTICE, RALLY_UNAVAILABLE,
    QIZHEN_PURCHASE_NOTICE, QIZHEN_DRAW_UNAVAILABLE,
    QINGLONG_TICKET_PRODUCT,
)
from native_purchase_store import PurchaseStore,PurchaseError,transaction_lock,purchase_save_guard
from native_items import build_update
from money_protocol import build_money_sync
from mall_period_policy import product_identity
from mall_promotions import primary_commodity
from original_bag_layout import ORDINARY_SLOTS,total_slots,update_packets
from native_power4 import inventory_powers

INITIAL_WALLETS={'points':1000000,'bound_points':1000000,'score':1000000}

class Mall:
    def __init__(self,items,session_nonce,emit,*,catalog=None,wallets=None,role=None,rally_available=False,purchase_context=None):
        self.items=items;self.actor=items.actor;self.emit=emit;self.nonce=session_nonce;self.role=role
        self.rally_available=rally_available
        self.purchase_context=purchase_context
        self.gender_change_check=None
        self.gender_change_guard=None
        self.catalog=catalog or MallCatalog()
        effect=items.bag.effect_handler
        path=Path(items.save_path).with_suffix('.mall.json')
        self.store=PurchaseStore(path,self.actor,self.catalog.policies,
            initial_items=items.bag.items.values(),
            initial_equipped=getattr(items,'equipment',()),
            initial_powers=inventory_powers(effect.powers),
            initial_ready_at=effect.ready_at,
            initial_wallets=INITIAL_WALLETS if wallets is None else wallets,
            mono_clock=effect.clock)
        # The local scene currently initializes other money types to zero.
        # If replay supplies a full snapshot, retain all its unrelated metadata.
        self.money_template=build_money_sync(self.actor,(0,)*38)
        self._restore()
        items.save_path=path
        items.transfers.stack_limits.update({tid:p.stack_limit for tid,p in self.catalog.policies.items()})
        # Ordinary use/move must preserve the same wallet and receipt state.
        items.persist=self.persist
        emit('mall_initialized',actor=self.actor,path=str(path),
             wallets=dict(self.store.state.wallets),products=len(self.catalog.products))

    def _restore(self):
        state=self.store.state;effect=self.items.bag.effect_handler
        self._bag_snapshot_span=max(getattr(self,'_bag_snapshot_span',0),
            total_slots(getattr(self.items,'bag_slots',ORDINARY_SLOTS)),total_slots(state.bag_slots))
        self.items.bag.items={(i.container,i.position):i for i in state.items}
        self.items.equipment=tuple(state.equipped)
        from equipment_state import active_container
        self.items.active_equipment_container=active_container(state.cultivation['equipment'])
        self.items.installed_bags=tuple(state.installed_bags)
        self.items.bag_slots=state.bag_slots
        self.items.transfers.bag_slots=state.bag_slots
        self.items.transfers.original_layout=True
        effect.powers.update(state.powers);effect.ready_at=dict(state.ready_at)
        self._restored_items=tuple(state.items)

    def persist(self):
        with transaction_lock(self.store),purchase_save_guard:
            if self._restored_items!=tuple(self.store.state.items):
                raise PurchaseError('背包已在其他会话更新，请稍后重试。')
            effect=self.items.bag.effect_handler
            self.store.commit_inventory(self.items.bag.items.values(),
                inventory_powers(effect.powers),effect.ready_at,equipped=self.items.equipment)
            self._restored_items=tuple(self.store.state.items)

    def poll_replies(self):
        with transaction_lock(self.store),purchase_save_guard:
            if self._restored_items==tuple(self.store.state.items):
                return []
            self._restore()
            return self.snapshot_packets()

    def consume(self):
        # Cumulative unbound-points spending. Receipt lines are charged only once.
        return sum(line['unit_price']*line['quantity']
                   for r in self.store.state.receipts.values()
                   for line in self.store._receipt_lines(r) if line['currency']=='points')

    def account(self):
        return build_account_info(self.store.state.wallets['points'],self.consume())

    def recover_currency_books(self,event_id,quantities):
        from currency_consumer_catalog import recover_books
        return recover_books(self,event_id,quantities)

    def money(self):
        packet=bytearray(self.money_template)
        for key,index in (('silver',0),('bound_silver',1),('dangjian',5),('native_money_6',6),('native_money_8',8),('tiankui',9),
                          ('native_money_11',11),('native_money_12',12),('shenbing_soul',13),('native_money_14',14),('qingmei_tokens',15),('native_money_16',16),('martial_tokens',17),('native_money_35',35),
                          ('expedition_money',34),
                          ('native_money_26',26),('native_money_27',27),('native_money_28',28),('native_money_30',30),
                          ('langwen_smelt_points',19),('family_points',20),('villa_shells',21),('partner_tokens',23)):
            if key in self.store.state.wallets:
                struct.pack_into('>Q',packet,20+index*8,self.store.state.wallets[key])
        struct.pack_into('>QQ',packet,20+2*8,self.store.state.wallets['bound_points'],
                         self.store.state.wallets['score'])
        return bytes(packet)

    def snapshot(self):
        """Legacy one-frame container2 helper. Gameplay uses snapshot_packets."""
        occupied={i.position for i in self.store.state.items}
        return build_update(self.store.state.items,clear=[(2,p) for p in range(total_slots(self.store.state.bag_slots)) if p not in occupied])

    def snapshot_packets(self,state=None,*,clear_slots=None):
        """Absolute current bag/install slots, bounded to600 records per3E82.

        A prepared proposal may be encoded before committing it. Include the
        old span when shrinking so no stale special items survive relocation.
        """
        from native_bag_expansion import capacity_packet,INSTALLED_SLOTS
        state=self.store.state if state is None else state
        span=max(total_slots(state.bag_slots),getattr(self,'_bag_snapshot_span',0),clear_slots or 0)
        occupied={(i.container,i.position) for i in [*state.items,*state.installed_bags]}
        clear=[(2,p) for p in range(span) if (2,p) not in occupied]
        clear.extend((3,p) for p in range(INSTALLED_SLOTS) if (3,p) not in occupied)
        from native_rare_bag import snapshot as rare_snapshot
        return [capacity_packet(state.bag_slots),*update_packets([*state.items,*state.installed_bags,*state.wenxin_collection,
                *state.cloud_city_items],clear),
                *(rare_snapshot(state) if state.rare_items else [])]

    def personal_counts(self,now=None):
        counts={}
        if now is None:now=self.store.wall_clock()
        identities={product_identity(p,now):p['id'] for p in self.catalog.products.values()
                    if p['personal_limit_count'] and p['personal_limit_period'] in (1,2,3,4)}
        identities.update({identity+'.first':tid for identity,tid in list(identities.items())})
        for receipt in self.store.state.receipts.values():
            for line in self.store._receipt_lines(receipt):
                identity=line['product_id']
                if identity.startswith(f'c{STEP_PRODUCT}.0.p2.'):
                    identity=identity.partition('.step')[0]
                commodity=identities.get(identity)
                if commodity is not None:counts[commodity]=counts.get(commodity,0)+line['quantity']
                else:
                    # Native 343BF90 patches its personal-count map; omission
                    # leaves the old value intact. Explicitly clear past windows.
                    parts=identity.removesuffix('.first').split('.')
                    if len(parts)==4 and parts[0].startswith('c') and parts[0][1:].isdigit() and parts[1]=='0':
                        old=self.catalog.products.get(int(parts[0][1:]))
                        if old and old['personal_limit_count'] and old['personal_limit_period'] in (1,2,3) and parts[2]==f'p{old["personal_limit_period"]}':
                            counts.setdefault(old['id'],0)
        return counts

    def first_bought(self):
        return {tid for receipt in self.store.state.receipts.values()for line in self.store._receipt_lines(receipt)
                if (tid:=primary_commodity(line['product_id']))is not None}

    def first_buy_info(self):
        bought=self.first_bought()
        return build_first_buy_info(row['first']['id']for tid,row in self.catalog.promotions.items()if tid in bought and 'first'in row)

    def limits(self):
        from mall_protocol import build_limit_info
        return build_limit_info(personal=sorted(self.personal_counts().items()))

    def decorate_replies(self,mid,packets):
        for packet in packets:
            if int.from_bytes(packet[4:8],'big')==0x6cd and len(packet)==len(self.money_template):
                if int.from_bytes(packet[12:20],'big')==self.actor:self.money_template=packet
        if mid==0x320:
            collection=update_packets(self.store.state.wenxin_collection)
            return [*packets,*collection,self.money(),self.account(),self.limits(),self.first_buy_info()]
        return packets

    def handle_request(self,mid,inner,*,raise_io_errors=False):
        if mid in (0x3a67,0x3a69,0x3a72,0x3a74):
            decode_empty_query(inner,mid,self.actor)
            if mid==0x3a72:return [build_consume_info(self.consume())]
            if mid==0x3a74:return [build_salegift_info()]
            return [self.money(),self.account(),self.first_buy_info()] if mid==0x3a67 else [self.limits()]
        if mid!=0x3a6b:return None
        request=decode_buy_request(inner,self.actor)
        error=0;reason=None;committed=False;gender_issue=None
        try:
            if request['entry_type']!=0 or request['coupon_id']!=0:
                raise CatalogError('unsupported_entry_or_coupon')
            if not request['rows']:raise CatalogError('empty_cart')
            request_token=self.nonce+':'+hashlib.sha256(inner).hexdigest()
            needs_gender_guard=any(
                product is not None and any(item['template_id'] in GENDER_CHANGE_PILLS for item in product['items'])
                for product in (self.catalog.products.get(row['commodity_id']) for row in request['rows']))
            gender_guard=(self.gender_change_guard() if needs_gender_guard and self.gender_change_guard is not None
                          else nullcontext())
            with gender_guard,transaction_lock(self.store),purchase_save_guard:
                # Check under the transaction locks so simultaneous identical
                # requests see the winner's receipt before rechecking conditions.
                if request_token not in self.store.state.receipts:
                    purchase_context=self.purchase_context() if callable(self.purchase_context) else self.purchase_context
                    now=self.store.wall_clock()
                    if purchase_context is not None and 'native_vip_0_valid_until_host' in purchase_context:
                        purchase_context=dict(purchase_context)
                        valid_until_host=purchase_context.pop('native_vip_0_valid_until_host')
                        if int(now)>=valid_until_host:purchase_context['native_vip_0']=False
                    from achievement_progress import completed
                    completed_achievements=completed(self.store.state)
                    bought=self.first_bought();counts=self.personal_counts(now);entries=[]
                    for row in request['rows']:
                        tid=row['commodity_id']
                        product=self.catalog.products.get(tid)
                        paint_available=False
                        if product is not None and any(item['template_id']==SHIP_SAIL_PAINT for item in product['items']):
                            from native_ship_refit import paint_purchase_available
                            paint_available=paint_purchase_available(self.store.state)
                        gender_available=False
                        if product is not None and any(item['template_id'] in GENDER_CHANGE_PILLS for item in product['items']):
                            if self.gender_change_check is not None:
                                gender_issue=self.gender_change_check()
                                gender_available=gender_issue is None
                        qinglong_available=False
                        if tid==QINGLONG_TICKET_PRODUCT and self.role is not None and self.role.get('actor_id')==self.actor:
                            from native_qinglong_milestones import current_context,period_open
                            qinglong_available=period_open(current_context(self.store.state.identity,int(now)),int(now))
                        entries.extend(self.catalog.quote(row,now=now,level=self.role['level']if self.role is not None else None,
                                                          role_model=self.role.get('model')if self.role is not None else None,
                                                          first_buy=tid not in bought,purchased_count=counts.get(tid,0),
                                                          completed_achievements=completed_achievements,
                                                          rally_available=self.rally_available,
                                                          purchase_context=purchase_context,
                                                          qinglong_available=qinglong_available,
                                                          ship_paint_available=paint_available,
                                                          gender_change_available=gender_available))
                        bought.add(tid)
                        if product['personal_limit_count']:
                            counts[tid]=counts.get(tid,0)+row['count']
                            total=counts[tid]
                            if product['combine_limit']:
                                members=COMBINED_WEEKLY_GROUPS[product['combine_limit_cfg']]
                                total=sum(counts.get(member,0) for member in members)
                            if total>product['personal_limit_count']:
                                raise PurchaseError('Purchase limit exceeded')
                    counted=set(counts)
                    counted.update(row['commodity_id'] for row in request['rows']
                                   if self.catalog.products[row['commodity_id']]['personal_limit_count'])
                    if len(counted)>800:raise CatalogError('native_limit_map_capacity')
                    from gift_nonrepeat_rules import check_purchase
                    check_purchase(self.store,entries)
                    from gift_generic_rules import check_purchase as check_generic_purchase
                    check_generic_purchase(self.store,entries)
                    committed=self.store.purchase_cart(entries,request_token,record_family_rebate=True)
                else:
                    self.store.assert_current_save()
        except CatalogError as exc:
            reason=str(exc);error=-68522 if reason=='commodity_not_found' else -68520
        except PurchaseError as exc:
            reason=str(exc)
            error={'Insufficient balance':-68530,'Bag is full':-68527,
                   'Purchase limit exceeded':-68524,'Nonrepeat purchase exceeds remaining rewards':-68524}.get(reason,-68520)
        except OSError as exc:
            if raise_io_errors:raise
            reason=str(exc);error=-68520
        if error==0:self._restore()
        self.emit('mall_purchase',actor=self.actor,rows=request['rows'],error=error,
                  reason=reason,new_commit=committed,wallets=dict(self.store.state.wallets))
        if error:
            from gift_decoded_cached_rules import (
                SPECIAL_OFFER_PURCHASE_NOTICE,SPECIAL_OFFER_UNAVAILABLE,
                ZANHUA_GIFT_PURCHASE_NOTICE,ZANHUA_GIFT_UNAVAILABLE,
            )
            from mall_sale_time import DRAW_TICKET_UNAVAILABLE, DRAW_TICKET_NOTICE
            result=[build_buy_result(request,self.consume(),error)]
            notice={
                'Nonrepeat purchase exceeds remaining rewards':'已获得的奖励和未开启礼包已占用可获得名额，请勿重复购买。',
                'actor_gender_mismatch':WOMEN_ONLY_NOTICE,
                'fashion_already_owned':WARDROBE_OWNED_NOTICE,
                'wenxin_purchase_level_too_low':WENXIN_BUY_NOTICE,
                'native_vip_0_required':'该商品的原会员资格状态尚未接通，本次未扣款。',
                'native_vip_0_not_active':'当前角色不满足该商品的原会员资格条件，本次未扣款。',
                'seal_after_10_30_required':'该商品的等级封印状态尚未接通，本次未扣款。',
                'seal_condition_not_met':'等级直升未达到封印条件',
                'actor_level_too_high':'玩家等级已达到105级，无法购买该商品。',
                'last_alliance_rank_required':'尚未取得四盟旧弈上赛季结算排名，本次未扣款。',
                'last_alliance_rank_mismatch':'四盟旧弈上赛季结算条件不符',
                'last_merit_required':'尚未取得四盟旧弈上赛季军功，本次未扣款。',
                'last_merit_too_low':'四盟旧弈上赛季军功不足',
                'sale_not_started':'该商品尚未开始售卖。',
                'sale_ended':'该商品售卖期已结束。',
                'medal_payment_channel_unavailable':'该战令需通过道聚城原购买入口，本次未扣款。',
                DRAW_TICKET_UNAVAILABLE:DRAW_TICKET_NOTICE,
                SPECIAL_OFFER_UNAVAILABLE:SPECIAL_OFFER_PURCHASE_NOTICE,
                ZANHUA_GIFT_UNAVAILABLE:ZANHUA_GIFT_PURCHASE_NOTICE,
                HOUSE_BUILD_ITEM_UNAVAILABLE:HOUSE_BUILD_ITEM_PURCHASE_NOTICE,
                SHIP_SAIL_PAINT_UNAVAILABLE:SHIP_SAIL_PAINT_PURCHASE_NOTICE,
                GENDER_CHANGE_SESSION_UNAVAILABLE:(gender_issue+'本次未扣款。' if gender_issue is not None else GENDER_CHANGE_SESSION_NOTICE),
                PAINT_DRAW_UNAVAILABLE:PAINT_DRAW_PURCHASE_NOTICE,
                YANXIN_GIFT_UNAVAILABLE:YANXIN_GIFT_PURCHASE_NOTICE,
                RALLY_UNAVAILABLE:RALLY_PURCHASE_NOTICE,
                QIZHEN_DRAW_UNAVAILABLE:QIZHEN_PURCHASE_NOTICE,
            }.get(reason)
            if notice:
                from native_system_chat import build_system_chat
                result.append(build_system_chat(notice,server_time=int(self.store.wall_clock())))
            return result
        # Native success adds personal counts locally, even on an exact retry.
        # Restore absolute counts afterwards so a lost response cannot double them.
        return [*self.snapshot_packets(),self.money(),self.account(),build_buy_result(request,self.consume()),self.limits(),self.first_buy_info()]

def attach_mall(items,session_nonce,emit,*,role=None):
    return Mall(items,session_nonce,emit,role=role)
